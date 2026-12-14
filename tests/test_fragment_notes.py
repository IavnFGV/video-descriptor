"""The user's notes to transcript fragments: storage, revisions, stale quotes and privacy.

Browser behaviour runs in verify-recording-ui.py --fragment-notes-only."""
import json
import threading
from functools import partial
from http.server import ThreadingHTTPServer
from pathlib import Path

import pytest
import requests

from video_descriptor import fragment_notes
from video_descriptor.editor import EditConflict
from video_descriptor.fragment_notes import FILE, change, state
from video_descriptor.jobs import read_json, write_json
from video_descriptor.library import save_title
from video_descriptor.live import snapshot
from video_descriptor.serve import RangeRequestHandler
from video_descriptor.speech import edit_utterance
from video_descriptor.speech import state as speech_state
from video_descriptor.versions import delete_version

ASSETS = Path(__file__).resolve().parents[1] / 'video_descriptor/assets'
ROWS = [(0, 10, 'Первая мысль лекции.'), (10, -1, 'Да, это важно для экзамена.'),
        (20, 30, 'Да, повторим ещё раз.'), (30, 40, 'Итоги занятия.')]


def version(root, name, rows=ROWS, **manifest):
    folder = root / 'output' / name
    folder.mkdir(parents=True)
    segments = [{'start': start, 'end': end, 'text': text, 'speaker': 'a'} for start, end, text in rows]
    write_json(folder / 'manifest.json', {'video': str(root / 'data/lecture.mp4'), **manifest})
    write_json(folder / 'speech.json', {'folder': name, 'status': 'done', 'duration': 60, 'segments': segments})
    return folder


@pytest.fixture
def root(tmp_path, monkeypatch):
    monkeypatch.setenv('VIDEO_DESCRIPTOR_EVENTS', str(tmp_path / 'logs/events.jsonl'))
    root = tmp_path.resolve() / 'ws'
    (root / 'data').mkdir(parents=True)
    (root / 'data/lecture.mp4').write_bytes(b'video')
    version(root, 'first')
    return root


def add(root, *parts, folder='first', text=''):
    return change(root, {'action': 'create', 'folder': folder, 'revision': state(root, folder)['revision'],
                         'replies': [{'id': ident, 'quote': quote} for ident, quote in parts], 'text': text})


def only(root, folder='first'):
    notes = state(root, folder)['notes']
    assert len(notes) == 1
    return notes[0]


def edit(root, **value):
    result = speech_state(root, {'folder': ['first']})['result']
    return edit_utterance(root, {'folder': 'first', 'revision': result['edit_revision'], 'speaker': 'a', **value})


def test_note_keeps_source_reply_real_time_and_leaves_other_files_alone(root):
    folder = root / 'output/first'
    (folder / 'notes.user.md').write_text('Правки конспекта', encoding='utf-8')
    before = {path.name: path.read_bytes() for path in folder.iterdir()}
    result = add(root, ('s2', '  это важно '), text=' Спросить на экзамене ')
    note = only(root)
    assert result['notes'] == [note]
    assert (note['time'], note['quote'], note['text'], note['outdated']) == (10, 'это важно', 'Спросить на экзамене', False)
    # The start is the reply start and the missing end stays missing.
    assert note['replies'] == [{'id': 's2', 'start': 10, 'end': -1}] and note['transcript'] == 'first'
    after = {path.name: path.read_bytes() for path in folder.iterdir()}
    assert {name: after[name] for name in before} == before
    assert set(after) - set(before) <= {FILE, 'application-events.jsonl', 'application-events.lock'}
    # Computed fields are not written into the file.
    assert 'outdated' not in read_json(folder / FILE)['notes'][0]


def test_interface_reply_ids_match_the_ids_of_the_notes(root):
    shown = snapshot(root, root / 'output/first')['speech']
    assert [row['id'] for row in fragment_notes._transcript(root / 'output/first')] == [row['id'] for row in shown]


def test_bookmark_edit_delete_and_revision_conflict(root):
    first = add(root, ('s1', 'мысль'))
    note = first['notes'][0]
    assert note['text'] == ''
    edited = change(root, {'action': 'edit', 'folder': 'first', 'revision': first['revision'], 'id': note['id'], 'text': 'Текст'})
    assert edited['revision'] != first['revision'] and edited['notes'][0]['created'] == note['created']
    saved = (root / 'output/first' / FILE).read_bytes()
    for action in ({'action': 'edit', 'id': note['id'], 'text': 'Чужое'}, {'action': 'delete', 'id': note['id']},
                   {'action': 'create', 'replies': [{'id': 's1', 'quote': 'мысль'}]}):
        with pytest.raises(EditConflict):
            change(root, {'folder': 'first', 'revision': first['revision'], **action})
    assert (root / 'output/first' / FILE).read_bytes() == saved
    assert change(root, {'action': 'delete', 'folder': 'first', 'revision': edited['revision'], 'id': note['id']})['notes'] == []


def test_quote_over_several_replies_and_rejected_requests(root):
    note = add(root, ('s1', 'лекции.'), ('s2', 'Да, это'))['notes'][0]
    assert note['quote'] == 'лекции.\nДа, это' and note['time'] == 0 and note['outdated'] is False
    for parts in ([], [('s1', 'нет такого текста')], [('s1', ' ')], [('zz', 'мысль')], [('s1', 'лекции.'), ('s3', 'Да')]):
        with pytest.raises(ValueError):
            add(root, *parts)
    for text in (None, 5, 'x' * 20_001):
        with pytest.raises(ValueError):
            add(root, ('s1', 'мысль'), text=text)
    for folder in ('', '..', '../first', 'jobs', None):
        with pytest.raises(ValueError):
            state(root, folder)
    assert len(state(root, 'first')['notes']) == 1


def test_edited_reply_marks_the_note_and_restoring_the_text_clears_it(root):
    add(root, ('s2', 'Да'), text='Моё')
    stored = (root / 'output/first' / FILE).read_bytes()
    edit(root, action='edit', index=1, text='Это важно для экзамена.', start=10, end=20)
    note = only(root)
    # «Да» opens the next reply too: the note must not move there.
    assert note['outdated'] is True and note['time'] == 10 and note['text'] == 'Моё' and note['quote'] == 'Да'
    edit(root, action='edit', index=1, text='Да, это важно.', start=10, end=20)
    assert only(root)['outdated'] is False
    assert (root / 'output/first' / FILE).read_bytes() == stored


@pytest.mark.parametrize('stable_ids', [True, False])
def test_split_reply_keeps_its_note_and_the_following_ones(root, stable_ids):
    if stable_ids:
        write_json(root / 'output/first/transcript.json', [{'id': f's{index}', 'start': start, 'end': max(end, start + 1), 'text': text}
                                                           for index, (start, end, text) in enumerate(ROWS, 1)])
    add(root, ('s1', 'мысль лекции'))
    add(root, ('s4', 'Итоги'))
    edit(root, action='split', index=0, at=5, text='Первая мысль', right_text='лекции.', right_speaker='a')
    # Without transcript.json the ids are positions: «s4» is another reply now.
    assert [note['outdated'] for note in state(root, 'first')['notes']] == [False, False]


def test_another_version_is_matched_by_real_time_only(root):
    add(root, ('s1', 'мысль лекции'), text='первая')
    add(root, ('s3', 'Да, повторим'), text='третья')
    # Other boundaries and ids: the same ids now belong to other moments.
    version(root, 'second', [(0, 4, 'Первая мысль'), (4, 10, 'лекции. Дальше'), (19, 31, 'Повторим ещё раз.'),
                             (45, 50, 'Да, повторим')])
    notes = {note['text']: note for note in state(root, 'second')['notes']}
    assert notes['первая']['outdated'] is False
    assert notes['третья']['outdated'] is True and notes['третья']['time'] == 20 and notes['третья']['reply'] == 's3'
    assert state(root, 'second')['revision'] == state(root, 'first')['revision']
    # Editing from the other version writes to the file where the note lives.
    change(root, {'action': 'edit', 'folder': 'second', 'revision': state(root, 'second')['revision'],
                  'id': notes['третья']['id'], 'text': 'новое'})
    assert not (root / 'output/second' / FILE).exists()
    assert {note['text'] for note in state(root, 'first')['notes']} == {'первая', 'новое'}


def test_rename_and_foreign_recordings_do_not_affect_notes(root):
    add(root, ('s1', 'мысль'), text='Моё')
    save_title(root / 'output/first', 'Новое название')
    assert only(root)['text'] == 'Моё' and only(root)['outdated'] is False
    version(root, 'foreign', video=str(root / 'data/other.mp4'))
    assert state(root, 'foreign')['notes'] == []


def test_deleting_a_version_hands_its_notes_to_another_one(root):
    add(root, ('s1', 'мысль'), text='Моё')
    version(root, 'snapshot')
    write_json(root / 'output/snapshot/construction-job.json', {'id': 'x'})
    version(root, 'second')
    add(root, ('s4', 'Итоги'), folder='second', text='Вторая')
    delete_version(root, 'first')
    notes = state(root, 'second')['notes']
    assert [note['text'] for note in notes] == ['Моё', 'Вторая'] and notes[0]['transcript'] == 'first'
    assert not (root / 'output/snapshot' / FILE).exists()
    delete_version(root, 'second')
    assert len(state(root, 'snapshot')['notes']) == 2
    delete_version(root, 'snapshot')
    assert not (root / 'output/snapshot').exists()


@pytest.mark.parametrize('content', [b'{"version": 1, "notes": [', b'[]', b'\xff\xfe', b'{"version": 2, "notes": []}',
                                     b'{"version": 1, "notes": [{"id": "x"}]}'])
def test_damaged_file_is_reported_and_never_overwritten(root, content):
    version(root, 'second')
    add(root, ('s1', 'мысль'), folder='second', text='целая')
    path = root / 'output/first' / FILE
    path.write_bytes(content)
    result = state(root, 'first')
    assert result['damaged'] == ['first'] and [note['text'] for note in result['notes']] == ['целая']
    with pytest.raises(ValueError, match='повреждён'):
        add(root, ('s1', 'мысль'))
    assert path.read_bytes() == content
    delete_version(root, 'first')
    assert (root / 'output/second/fragment-notes.damaged-first.json').read_bytes() == content
    assert [note['text'] for note in state(root, 'second')['notes']] == ['целая']


def test_failed_write_keeps_the_previous_file(root, monkeypatch):
    add(root, ('s1', 'мысль'), text='Моё')
    before = (root / 'output/first' / FILE).read_bytes()

    def refuse(*_args):
        raise OSError('disk full')
    monkeypatch.setattr(fragment_notes, 'write_json', refuse)
    with pytest.raises(OSError):
        add(root, ('s2', 'важно'))
    assert (root / 'output/first' / FILE).read_bytes() == before


def test_api_conflict_origin_audit_and_log_privacy(root, tmp_path, capfd):
    http = ThreadingHTTPServer(('127.0.0.1', 0), partial(RangeRequestHandler, directory=str(root)))
    thread = threading.Thread(target=http.serve_forever, daemon=True)
    thread.start()
    url = f'http://127.0.0.1:{http.server_port}/api/fragment-notes'
    try:
        revision = requests.get(url, params={'folder': 'first'}, timeout=5).json()['revision']
        body = {'action': 'create', 'folder': 'first', 'revision': revision, 'text': 'СЕКРЕТНАЯ пометка',
                'replies': [{'id': 's1', 'quote': 'мысль лекции'}]}
        assert requests.post(url, json=body, headers={'Origin': 'https://other.example'}, timeout=5).status_code == 403
        created = requests.post(url, json=body, timeout=5)
        assert created.status_code == 200 and created.json()['notes'][0]['text'] == 'СЕКРЕТНАЯ пометка'
        assert requests.post(url, json=body, timeout=5).status_code == 409
        assert requests.post(url, json={**body, 'action': 'x'}, timeout=5).status_code == 400
        assert requests.post(url, json=[1], timeout=5).status_code == 400
        assert requests.get(url, params={'folder': 'zz'}, timeout=5).status_code == 404
        assert requests.get(url.replace('/api/', '/studio-assets/') + '.js', timeout=5).status_code == 200
    finally:
        http.shutdown()
        http.server_close()
        thread.join()
    general = (tmp_path / 'logs/events.jsonl').read_text(encoding='utf-8')
    local = (root / 'output/first/application-events.jsonl').read_text(encoding='utf-8')
    assert 'fragment_note_created' in general and '"route": "/api/fragment-notes"' in general
    captured = capfd.readouterr()
    for log in (general, local, captured.out, captured.err):
        # Escaped forms too: an ASCII-only writer must not hide a leak from this check.
        for secret in ('СЕКРЕТНАЯ', 'мысль лекции'):
            assert secret not in log and json.dumps(secret)[1:-1] not in log


def test_browser_module_is_loaded_and_keeps_text_out_of_storage():
    html = (ASSETS / 'create.html').read_text(encoding='utf-8')
    order = [html.index(f'/studio-assets/{name}') for name in ['speech-edit.js', 'recording.js', 'fragment-notes.js']]
    assert order == sorted(order)
    js = (ASSETS / 'fragment-notes.js').read_text(encoding='utf-8')
    for forbidden in ['console.', 'localStorage', 'sessionStorage', 'innerHTML']:
        assert forbidden not in js
    assert 'window.fragmentNotes?.dirty()' in (ASSETS / 'create.js').read_text(encoding='utf-8')
    shell = (ASSETS / 'desktop-shell.js').read_text(encoding='utf-8')
    assert 'window.fragmentNotes.mayLeave()' in shell and "['F9'," in shell
