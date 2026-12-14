"""Word times for the spoken-word highlight; browser behaviour runs in verify-recording-ui.py --word-highlight-only."""
import shutil
import subprocess
import threading
from functools import partial
from http.server import ThreadingHTTPServer
from pathlib import Path

import pytest
import requests

from video_descriptor import live, word_times
from video_descriptor.jobs import write_json
from video_descriptor.serve import RangeRequestHandler

ROOT = Path(__file__).resolve().parents[1]
ASSETS = ROOT / 'video_descriptor/assets'
WORDS = [{'start': 1.0, 'end': 1.4, 'text': ' два ', 'speaker': 'x'}, {'start': 0.2, 'end': 0.6, 'text': 'раз', 'speaker': 'x'}]


def recording(root, name, *, words=WORDS, video='data/a.mp4', version_of=None, **speech):
    folder = root / 'output' / name
    folder.mkdir(parents=True)
    write_json(folder / 'manifest.json', {'video': video, **({'version_of': version_of} if version_of else {})})
    write_json(folder / 'speech.json', {'status': 'done', 'segments': [{'start': 0, 'end': 2, 'text': 'раз два', 'speaker': 'x'}], **speech})
    if words is not None:
        write_json(folder / 'words.json', words)
    return folder


@pytest.mark.parametrize(('speech', 'expected'), [
    ({'engine': 'gemini'}, True), ({'engine': 'whisper'}, True), ({'engine': 'whisper-npu', 'timing': 'word'}, True),
    ({'engine': 'whisper-local', 'timing': 'segment'}, False), ({'engine': 'whisper-local', 'timing': 'mixed'}, False),
    ({'engine': 'whisper-npu'}, False), ({}, False), ({'engine': 'whisper', 'status': 'running'}, False)])
def test_only_recognition_with_real_word_times_is_offered(tmp_path, speech, expected):
    folder = recording(tmp_path, 'a', **speech)
    assert bool(word_times.token(tmp_path, folder)) is expected
    assert word_times.words(tmp_path, 'a') == {'words': [[0.2, 0.6, 'раз'], [1.0, 1.4, 'два']] if expected else []}


def test_invalid_times_are_left_out_and_never_repaired(tmp_path):
    bad = [{'start': 2, 'end': -1, 'text': 'а'}, {'start': 3, 'end': 2, 'text': 'б'}, {'start': None, 'end': 4, 'text': 'в'},
           {'start': 4, 'end': 5, 'text': ' '}, {'start': float('nan'), 'end': 5, 'text': 'г'}]
    recording(tmp_path, 'a', words=[*bad, *WORDS], engine='gemini')
    assert [row[2] for row in word_times.words(tmp_path, 'a')['words']] == ['раз', 'два']


def test_versions_use_the_words_of_the_recognition_they_were_made_from(tmp_path):
    recording(tmp_path, 'a', engine='gemini')
    recording(tmp_path, 'b', words=None, version_of='a', engine='gemini')
    child = recording(tmp_path, 'c', words=None, version_of='b', engine='gemini')
    assert word_times.token(tmp_path, child).startswith('a:')
    assert len(word_times.words(tmp_path, 'c')['words']) == 2
    other = recording(tmp_path, 'd', words=None, version_of='a', video='data/other.mp4', engine='gemini')
    missing = recording(tmp_path, 'e', words=None, version_of='gone', engine='gemini')
    outside = recording(tmp_path, 'f', words=None, version_of='../a', engine='gemini')
    loop = recording(tmp_path, 'g', words=None, version_of='g', engine='gemini')
    assert [word_times.token(tmp_path, item) for item in (other, missing, outside, loop)] == [None] * 4


def test_snapshot_and_endpoint(tmp_path, monkeypatch):
    monkeypatch.setattr(live, 'active_video', lambda _: False)
    (tmp_path / 'data').mkdir()
    (tmp_path / 'data/a.mp4').write_bytes(b'fixture')
    folder = recording(tmp_path, 'a', engine='gemini')
    plain = recording(tmp_path, 'b', engine='whisper-local', timing='segment')
    before = (folder / 'words.json').read_bytes()
    assert live.snapshot(tmp_path, folder)['word_times'].startswith('a:')
    assert live.snapshot(tmp_path, plain)['word_times'] is None
    server = ThreadingHTTPServer(('127.0.0.1', 0), partial(RangeRequestHandler, directory=str(tmp_path)))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        base = f'http://127.0.0.1:{server.server_port}'
        assert len(requests.get(base + '/api/speech-words?folder=a', timeout=5).json()['words']) == 2
        assert requests.get(base + '/api/speech-words?folder=b', timeout=5).json() == {'words': []}
        assert requests.get(base + '/api/speech-words?folder=../a', timeout=5).status_code == 404
        assert requests.get(base + '/studio-assets/word-highlight.js', timeout=5).status_code == 200
    finally:
        server.shutdown()
        server.server_close()
    assert (folder / 'words.json').read_bytes() == before


def test_matching_in_node():
    node = shutil.which('node')
    assert node, 'Node.js is required for the word matching check.'
    subprocess.run([node, 'tests/word_highlight.cjs'], cwd=ROOT, check=True, timeout=30)


def test_module_is_loaded_last_and_does_not_touch_markup_or_storage():
    html = (ASSETS / 'create.html').read_text(encoding='utf-8')
    assert html.index('/studio-assets/find-replace.js') < html.index('/studio-assets/word-highlight.js')
    assert 'word-highlight.js' not in (ROOT / 'video_descriptor/report.py').read_text(encoding='utf-8')
    js = (ASSETS / 'word-highlight.js').read_text(encoding='utf-8')
    for forbidden in ['innerHTML', 'createElement', 'replaceChildren', 'classList', 'localStorage', 'console.', 'scrollTop']:
        assert forbidden not in js
    css = (ROOT / 'design-system/workspace.css').read_text(encoding='utf-8')
    assert '::highlight(vd-word){background-color:var(--vd-word)' in css
