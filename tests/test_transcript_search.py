import json
import threading
from functools import partial
from http.server import ThreadingHTTPServer

import pytest
import requests

from video_descriptor import search, serve


def write(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False), encoding='utf-8')


def row(text, index=1, start=1.234):
    return {'id': f'original-{index}', 'start': start, 'end': -1, 'text': text, 'speaker': 'unknown'}


def version(root, name, rows, *, source=None, created=2, status='done', manifest=None, job=None):
    folder = root / 'output' / name
    folder.mkdir(parents=True)
    video = f'data/{source or name}.wav'
    write(folder / 'manifest.json', {'video': video, **(manifest or {})})
    write(folder / 'speech.json', {'status': status, 'segments': rows})
    if job is not None:
        directory = root / 'output/jobs' / job
        directory.mkdir(parents=True)
        write(directory / 'job.json', {'id': job, 'folder': name, 'video': video, 'title': 'Лекция',
                                       'created': created, 'status': status})
    return folder


def test_search_fold_snippet_keeps_source_id_and_start(tmp_path):
    text = 'длинное начало ' * 10 + '💡 <b>ЁЖ Straße</b>' + ' конец' * 20
    version(tmp_path, 'lecture', [row(text)])
    engine = search.TranscriptSearch()
    for query, original in [(' еЖ ', 'ЁЖ'), ('STRASSE', 'Straße')]:
        hit, = engine.search(tmp_path, query)['results']
        assert hit['snippet'][hit['match_start']:hit['match_end']] == original
        assert hit['snippet'].startswith('…') and hit['snippet'].endswith('…')
        assert (hit['reply_id'], hit['start']) == ('original-1', 1.234)
    assert not engine.search(tmp_path, '  ')['results']
    assert not engine.search(tmp_path, 'e' * 201)['results']


def test_search_latest_complete_version_and_saved_edits(tmp_path):
    def add(name, text, n, **kwargs):
        return version(tmp_path, name, [row(text)], source='same', created=n, job=f'{n:032x}', **kwargs)

    add('old', 'старый текст', 1)
    latest = add('latest', 'новый текст', 2)
    write(latest / 'transcript.json', [row('новый текст', 10)])
    write(latest / 'transcript-edits.json', {'segments': [row('ручная правка', 11, 6.125)]})
    add('running', 'временно', 3, status='running')
    add('fragment', 'кусок', 4, manifest={'start': 10, 'duration': 20})
    (add('snapshot', 'снимок', 5) / 'construction-job.json').touch()
    (add('broken', 'сломано', 6) / 'speech.json').write_bytes(b'{')
    (add('invalid-shape', 'неверно', 7) / 'transcript.json').write_bytes(b'{"segments":[]}')
    checkpoint = add('checkpoint', 'черновик', 8)
    (checkpoint / 'speech.json').rename(checkpoint / 'transcript.partial.json')
    add('deleted', 'удалено', 9, status='deleted')
    write(tmp_path / 'output/lecture-titles.json', {'data/same.wav': 'Название после правки'})
    engine = search.TranscriptSearch()
    assert not engine.search(tmp_path, 'текст')['results']
    for query in ('временно', 'кусок', 'снимок', 'сломано', 'неверно', 'черновик', 'удалено'):
        assert not engine.search(tmp_path, query)['results']
    hit, = engine.search(tmp_path, 'правка')['results']
    assert (hit['folder'], hit['title'], hit['reply_id'], hit['start']) == (
        'latest', 'Название после правки', 'original-11', 6.125)


def test_search_limits_results_per_recording_and_overall(tmp_path):
    for i in range(20):
        version(tmp_path, f'lecture-{i}', [row('слово', j) for j in range(5)])
    engine = search.TranscriptSearch()
    result = engine.search(tmp_path, 'слово')
    assert result['truncated'] and len(result['results']) == search.MAX_RESULTS
    for folder in {item['folder'] for item in result['results']}:
        assert sum(item['folder'] == folder for item in result['results']) <= search.PER_RECORDING
    assert engine.search(tmp_path, 'нет такого слова') == {'results': [], 'truncated': False}


def test_cache_rereads_only_changed_files_and_drops_deleted_versions(tmp_path, monkeypatch):
    a = version(tmp_path, 'a', [row('первый')])
    b = version(tmp_path, 'b', [row('другой')])
    read, opened = search.read_json, []

    def count(path):
        opened.append(path)
        return read(path)

    monkeypatch.setattr(search, 'read_json', count)
    engine = search.TranscriptSearch()
    assert engine.search(tmp_path, 'перв')['results'] and opened
    opened.clear()
    assert engine.search(tmp_path, 'друг')['results'] and not opened
    (a / 'speech.json').unlink()
    write(b / 'transcript-edits.json', {'segments': [row('исправленный текст')]})
    assert not engine.search(tmp_path, 'перв')['results']
    assert opened and all(path.parent == b for path in opened)
    opened.clear()
    assert engine.search(tmp_path, 'текст')['results'] and not opened
    (b / 'transcript-edits.json').unlink()
    assert not engine.search(tmp_path, 'текст')['results']
    assert engine.search(tmp_path, 'друг')['results']


def test_http_search_response_has_plain_text_and_no_audit(tmp_path, monkeypatch, capsys):
    version(tmp_path, 'lecture', [row('💡 <b>ЁЖ</b>')])
    monkeypatch.setattr(serve, 'record', lambda *_args, **_kwargs: pytest.fail('Search is not audited'))
    handler = partial(serve.RangeRequestHandler, directory=str(tmp_path))
    with ThreadingHTTPServer(('127.0.0.1', 0), handler) as server:
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        base = f'http://127.0.0.1:{server.server_port}'
        try:
            response = requests.get(base + '/api/search', params={'q': 'еЖ'}, timeout=5)
            assert response.headers['Content-Type'] == 'application/json; charset=utf-8'
            assert response.headers['Cache-Control'] == 'no-store'
            assert response.json() == {'results': [{'folder': 'lecture', 'title': 'lecture',
                'reply_id': 'original-1', 'start': 1.234, 'snippet': '💡 <b>ЁЖ</b>',
                'match_start': 5, 'match_end': 7}], 'truncated': False}
            assert 'id="records-search"' in requests.get(base + '/output/', timeout=5).text
            assert requests.get(base + '/studio-assets/library-search.js', timeout=5).ok
        finally:
            server.shutdown()
            thread.join()
    log = capsys.readouterr().err
    assert 'GET /api/search HTTP/' in log and '?q=' not in log and 'ЁЖ' not in log
