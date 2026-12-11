import json
import shutil
import threading
import time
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
    assert engine.search(tmp_path, 'нет такого слова') == {'results': [], 'truncated': False, 'pending': False}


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
    search.TranscriptSearch().warm(tmp_path)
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
                'match_start': 5, 'match_end': 7}], 'truncated': False, 'pending': False}
            assert 'id="records-search"' in requests.get(base + '/output/', timeout=5).text
            assert requests.get(base + '/studio-assets/library-search.js', timeout=5).ok
            assert requests.get(base + '/output/' + search.INDEX_FILE, timeout=5).status_code == 403
        finally:
            server.shutdown()
            thread.join()
    log = capsys.readouterr().err
    assert 'GET /api/search HTTP/' in log and '?q=' not in log and 'ЁЖ' not in log


def test_index_survives_restart_and_skips_unchanged_transcripts(tmp_path, monkeypatch):
    a = version(tmp_path, 'a', [row('первый текст')])
    version(tmp_path, 'b', [row('второй текст')])
    before = {path.name: path.read_bytes() for path in a.iterdir()}
    engine = search.TranscriptSearch()
    assert engine.warm(tmp_path) == 2
    index = tmp_path / 'output' / search.INDEX_FILE
    data = json.loads(index.read_text(encoding='utf-8'))
    assert data['version'] == search.INDEX_VERSION
    assert set(data['entries']) == {'a', 'b'}
    assert not (a / search.INDEX_FILE).exists()
    assert {path.name: path.read_bytes() for path in a.iterdir()} == before
    events = (tmp_path / 'output/application-events.jsonl').read_text(encoding='utf-8')
    assert 'search_warmup' in events and 'первый текст' not in events

    opened, original = [], search.read_json

    def count(path):
        if path.parent.name in {'a', 'b'} and path.name in search.TRANSCRIPT_FILES:
            opened.append(path)
        return original(path)

    monkeypatch.setattr(search, 'read_json', count)
    restarted = search.TranscriptSearch()
    assert restarted.warm(tmp_path) == 0
    assert not opened
    hit, = restarted.search(tmp_path, 'первый')['results']
    assert (hit['folder'], hit['start']) == ('a', 1.234)


def test_index_rereads_only_changed_recording(tmp_path, monkeypatch):
    a = version(tmp_path, 'a', [row('старый текст')])
    b = version(tmp_path, 'b', [row('другой текст')])
    search.TranscriptSearch().warm(tmp_path)
    write(a / 'transcript-edits.json', {'segments': [row('свежая правка', 7, 4.5)]})
    opened, original = [], search.read_json

    def count(path):
        if path.parent in {a, b} and path.name in search.TRANSCRIPT_FILES:
            opened.append(path)
        return original(path)

    monkeypatch.setattr(search, 'read_json', count)
    engine = search.TranscriptSearch()
    assert engine.warm(tmp_path) == 1
    assert opened and {path.parent for path in opened} == {a}
    hit, = engine.search(tmp_path, 'правка')['results']
    assert (hit['folder'], hit['reply_id'], hit['start']) == ('a', 'original-7', 4.5)
    opened.clear()
    assert search.TranscriptSearch().warm(tmp_path) == 0
    assert not opened


def test_index_drops_deleted_recording(tmp_path):
    a = version(tmp_path, 'a', [row('первый текст')])
    version(tmp_path, 'b', [row('другой текст')])
    search.TranscriptSearch().warm(tmp_path)
    shutil.rmtree(a)
    engine = search.TranscriptSearch()
    assert engine.warm(tmp_path) == 0
    index = tmp_path / 'output' / search.INDEX_FILE
    assert set(json.loads(index.read_text(encoding='utf-8'))['entries']) == {'b'}
    assert not engine.search(tmp_path, 'первый')['results']


def test_invalid_transcript_is_not_reread_after_restart(tmp_path, monkeypatch):
    version(tmp_path, 'ok', [row('целый текст')])
    bad = version(tmp_path, 'bad', [row('сломанный текст')], source='bad')
    (bad / 'speech.json').write_bytes(b'{')
    engine = search.TranscriptSearch()
    assert engine.warm(tmp_path) == 2
    opened, original = [], search.read_json

    def count(path):
        if path.parent.name in {'ok', 'bad'} and path.name in search.TRANSCRIPT_FILES:
            opened.append(path)
        return original(path)

    monkeypatch.setattr(search, 'read_json', count)
    restarted = search.TranscriptSearch()
    assert restarted.warm(tmp_path) == 0
    assert not opened
    assert not restarted.search(tmp_path, 'сломанный')['results']


def test_broken_index_is_recreated(tmp_path):
    version(tmp_path, 'lecture', [row('целый текст')])
    index = tmp_path / 'output' / search.INDEX_FILE
    index.write_bytes(b'{')
    engine = search.TranscriptSearch()
    assert engine.warm(tmp_path) == 1
    assert engine.search(tmp_path, 'целый')['results']
    assert json.loads(index.read_text(encoding='utf-8'))['entries']


def test_search_while_warmup_reports_partial_results(tmp_path, monkeypatch):
    version(tmp_path, 'ready', [row('готовый текст')])
    search.TranscriptSearch().warm(tmp_path)
    version(tmp_path, 'late', [row('поздний текст')])
    started, release = threading.Event(), threading.Event()
    original = search._transcript

    def slow(folder, names):
        if folder.name == 'late':
            started.set()
            assert release.wait(5)
        return original(folder, names)

    monkeypatch.setattr(search, '_transcript', slow)
    engine = search.TranscriptSearch()
    try:
        assert engine.start_warmup(tmp_path)
        assert started.wait(5)
        partial = engine.search(tmp_path, 'текст')
        assert partial['pending'] is True
        assert {hit['folder'] for hit in partial['results']} == {'ready'}
        assert engine.search(tmp_path, 'поздний') == {'results': [], 'truncated': False, 'pending': True}
    finally:
        release.set()
    deadline = time.monotonic() + 5
    while True:
        result = engine.search(tmp_path, 'поздний')
        if not result['pending']:
            break
        assert time.monotonic() < deadline
        time.sleep(.01)
    assert [hit['folder'] for hit in result['results']] == ['late']
