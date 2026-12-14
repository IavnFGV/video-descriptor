import threading
from functools import partial
from http.server import ThreadingHTTPServer
from unittest.mock import Mock

import pytest
import requests

from video_descriptor.serve import RangeRequestHandler


def test_http_health_is_independent_of_optional_models(server):
    base = server.removesuffix('/video.mp4')
    response = requests.get(base + '/health', timeout=5)
    assert response.status_code == 200
    assert response.json() == {'status': 'ok'}


def test_delete_version_requires_same_origin_and_updates_inventory(server, tmp_path):
    from video_descriptor.jobs import write_json

    folder = tmp_path / 'output' / 'test-version'
    folder.mkdir(parents=True)
    write_json(folder / 'manifest.json', {'video': str(tmp_path / 'video.mp4')})
    base = server.removesuffix('/video.mp4')
    response = requests.post(base + '/api/delete-version', json={'folder': 'test-version'},
                             headers={'Origin': 'https://other.example'}, timeout=5)
    assert response.status_code == 403
    assert folder.exists()
    response = requests.post(base + '/api/delete-version', json={'folder': 'test-version'}, timeout=5)
    assert response.status_code == 200
    assert response.json() == {'deleted': 'test-version'}
    assert not folder.exists()
    assert (tmp_path / 'video.mp4').read_bytes() == b'0123456789'
    assert requests.get(base + '/api/runs', timeout=5).json() == []


@pytest.fixture
def server(tmp_path):
    (tmp_path / "video.mp4").write_bytes(b"0123456789")
    handler = partial(RangeRequestHandler, directory=str(tmp_path))
    http = ThreadingHTTPServer(("127.0.0.1", 0), handler)
    thread = threading.Thread(target=http.serve_forever, daemon=True)
    thread.start()
    yield f"http://127.0.0.1:{http.server_port}/video.mp4"
    http.shutdown()
    http.server_close()
    thread.join()


@pytest.mark.parametrize("header,body,content_range", [
    ("bytes=2-5", b"2345", "bytes 2-5/10"),
    ("bytes=7-", b"789", "bytes 7-9/10"),
    ("bytes=-3", b"789", "bytes 7-9/10"),
    ("bytes=8-100", b"89", "bytes 8-9/10"),
])
def test_video_ranges(server, header, body, content_range):
    response = requests.get(server, headers={"Range": header}, timeout=5)
    assert response.status_code == 206
    assert response.content == body
    assert response.headers["Content-Range"] == content_range
    assert int(response.headers["Content-Length"]) == len(body)
    assert response.headers["Accept-Ranges"] == "bytes"


@pytest.mark.parametrize("path,location", [
    ("/speech?folder=speech-example", "/create?folder=speech-example"),
    ("/speech?job=abc", "/create?job=abc"),
    ("/studio-assets/speech.html", "/create"),
])
def test_speech_links_open_unified_workspace(server, path, location):
    base = server.removesuffix("/video.mp4")
    response = requests.get(base + path, allow_redirects=False, timeout=5)
    assert response.status_code == 302
    assert response.headers["Location"] == location
    workspace = requests.get(base + path, timeout=5)
    assert workspace.status_code == 200
    assert 'id="speech-feed"' in workspace.text
    assert 'id="speaker-names-form"' in workspace.text
    assert 'src="/studio-assets/create.js"' in workspace.text


def test_editable_prompt_api_persists_and_checks_origin(server, tmp_path):
    base = server.removesuffix('/video.mp4')
    response = requests.get(base + '/api/prompts', timeout=5)
    assert response.status_code == 200
    assert 'summarize' in response.json()['prompts']
    response = requests.post(base + '/api/prompts', json={'task': 'summarize', 'text': 'Мой промпт'}, timeout=5)
    assert response.status_code == 200
    assert requests.get(base + '/api/prompts', timeout=5).json()['prompts']['summarize'] == 'Мой промпт'
    assert requests.post(base + '/api/prompts', json={'task': 'summarize', 'text': 'Другой'},
                         headers={'Origin': 'https://other.example'}, timeout=5).status_code == 403
    assert requests.get(base + '/.devcontainer/model-prompts.json', timeout=5).status_code == 403


def test_english_subtitle_editor_and_both_downloads(server, tmp_path):
    import json
    folder = tmp_path / 'output' / 'english'
    folder.mkdir(parents=True)
    (folder / 'transcript.json').write_text(json.dumps([
        {'id': 's1', 'start': 1, 'end': 3, 'text': 'Hello'}]))
    (folder / 'translations.json').write_text(json.dumps({'s1': 'Привет'}))
    base = server.removesuffix('/video.mp4')
    result = requests.get(base + '/api/speech?folder=english', timeout=5).json()['result']
    response = requests.post(base + '/api/speech-edit', json={
        'folder': 'english', 'revision': result['edit_revision'], 'index': 0,
        'action': 'edit', 'text': 'Goodbye', 'speaker': 'unknown', 'translation': 'Пока'}, timeout=5)
    assert response.status_code == 200
    for language, expected in [('original', 'Goodbye'), ('ru', 'Пока')]:
        response = requests.get(base + f'/api/subtitles?folder=english&language={language}', timeout=5)
        assert response.status_code == 200
        assert 'attachment' in response.headers['Content-Disposition']
        assert response.headers['Content-Type'] == 'text/vtt; charset=utf-8'
        assert '00:00:01.000 --> 00:00:03.000' in response.text
        assert expected in response.text
    assert requests.get(base + '/api/subtitles?folder=..', timeout=5).status_code == 404


def test_find_replace_is_one_speech_edit_without_text_in_events(server, tmp_path, monkeypatch):
    import json
    events = tmp_path / 'events.jsonl'
    monkeypatch.setenv('VIDEO_DESCRIPTOR_EVENTS', str(events))
    folder = tmp_path / 'output' / 'names'
    folder.mkdir(parents=True)
    rows = [{'id': 's1', 'start': 1, 'end': 3, 'text': 'Иванов пришёл'}, {'id': 's2', 'start': 3, 'end': 5, 'text': 'Где Иванов?'}]
    (folder / 'transcript.json').write_text(json.dumps(rows, ensure_ascii=False), encoding='utf-8')
    base = server.removesuffix('/video.mp4')
    result = requests.get(base + '/api/speech?folder=names', timeout=5).json()['result']
    response = requests.post(base + '/api/speech-edit', json={
        'folder': 'names', 'revision': result['edit_revision'], 'action': 'replace',
        'changes': [{'index': 0, 'text': 'Сидорчук пришёл'}, {'index': 1, 'text': 'Где Сидорчук?'}]}, timeout=5)
    assert response.status_code == 200
    assert [row['text'] for row in response.json()['segments']] == ['Сидорчук пришёл', 'Где Сидорчук?']
    assert [(row['start'], row['end']) for row in response.json()['segments']] == [(1, 3), (3, 5)]
    stale = requests.post(base + '/api/speech-edit', json={
        'folder': 'names', 'revision': result['edit_revision'], 'action': 'replace',
        'changes': [{'index': 0, 'text': 'Петров пришёл'}]}, timeout=5)
    assert stale.status_code == 400 and 'изменились' in stale.json()['error']
    logged = events.read_text(encoding='utf-8')
    assert 'transcript_edited' in logged and 'Сидорчук' not in logged and 'Иванов' not in logged


def test_unsatisfiable_range_and_full_file(server):
    response = requests.get(server, headers={"Range": "bytes=20-"}, timeout=5)
    assert response.status_code == 416
    assert response.headers["Content-Range"] == "bytes */10"
    response = requests.get(server, timeout=5)
    assert response.status_code == 200
    assert response.content == b"0123456789"
    assert response.headers["Accept-Ranges"] == "bytes"


def test_settings_api_does_not_return_or_serve_secret(server, tmp_path):
    base = server.removesuffix("/video.mp4")
    response = requests.post(base + "/api/translation-settings",
                             json={"provider": "gemini", "api_key": "private-test-secret"},
                             timeout=5)
    assert response.status_code == 200
    assert response.json()["has_key"]
    assert "private-test-secret" not in response.text
    response = requests.get(base + "/api/translation-settings", timeout=5)
    assert "private-test-secret" not in response.text
    assert "api_key" not in response.json()
    for path in ("/.devcontainer/translation-settings.json", "/%2edevcontainer/translation-settings.json"):
        response = requests.get(base + path, timeout=5)
        assert response.status_code == 403
        assert "private-test-secret" not in response.text
    response = requests.post(base + "/api/translation-settings",
                             json={"api_key": "another-key"},
                             headers={"Origin": "https://another-site.example"}, timeout=5)
    assert response.status_code == 403


def test_head_range_has_no_body(server):
    response = requests.head(server, headers={"Range": "bytes=2-5"}, timeout=5)
    assert response.status_code == 206
    assert response.content == b""
    assert response.headers["Content-Length"] == "4"


def test_source_title_can_be_saved_before_notes_exist(server, tmp_path):
    import json
    folder = tmp_path / 'output' / 'source-only'
    folder.mkdir(parents=True)
    (folder / 'manifest.json').write_text(json.dumps({'video': 'recording.mp4'}))
    base = server.removesuffix('/video.mp4')
    response = requests.post(base + '/output/source-only/title.json', json={'title': 'New name'}, timeout=5)
    assert response.status_code == 200
    assert response.json()['title'] == 'New name'
    assert not (folder / 'report.html').exists()


def test_invalid_speech_only_flag_does_not_create_a_job(server, tmp_path, monkeypatch):
    start = Mock()
    monkeypatch.setattr('video_descriptor.serve.start_worker', start)
    data = tmp_path / 'data'
    data.mkdir()
    (data / 'recording.mp4').write_bytes(b'video')
    base = server.removesuffix('/video.mp4')
    response = requests.post(base + '/api/speech-run', json={
        'video': 'data/recording.mp4', 'engine': 'whisper', 'speech_only': 'true'}, timeout=5)
    assert response.status_code == 400
    assert not list(tmp_path.glob('output/jobs/*/job.json'))
    start.assert_not_called()


@pytest.mark.parametrize('action', ['models', 'verify'])
def test_local_model_actions_use_draft_endpoint_without_saving(server, tmp_path, monkeypatch, action):
    from video_descriptor import lmstudio, translation_settings

    events = tmp_path / 'events.jsonl'
    monkeypatch.setenv('VIDEO_DESCRIPTOR_EVENTS', str(events))
    translation_settings.save(tmp_path, {'provider': 'ollama', 'ollama_model': 'ollama-kept',
                                         'lmstudio_model': 'saved-lm'})
    inventories, generations = [], []

    def models(settings):
        inventories.append(dict(settings))
        return [{'id': 'draft-lm', 'title': 'draft-lm'}]

    monkeypatch.setattr(lmstudio, 'models', models)
    monkeypatch.setattr(lmstudio, 'generate', lambda *args, **kwargs: generations.append(args))
    base = server.removesuffix('/video.mp4')
    response = requests.post(base + '/api/translation-settings', json={
        'action': action, 'lmstudio_url': 'http://127.0.0.1:4321/v1',
        'lmstudio_model': 'draft-lm', 'lmstudio_api_key': 'private-draft-token'}, timeout=5)
    assert response.status_code == 200
    assert response.json() == [{'id': 'draft-lm', 'title': 'draft-lm'}]
    assert inventories[0]['lmstudio_url'] == 'http://127.0.0.1:4321/v1'
    assert inventories[0]['lmstudio_api_key'] == 'private-draft-token'
    assert len(generations) == (1 if action == 'verify' else 0)
    prefs = translation_settings.load(tmp_path)
    assert prefs['provider'] == 'ollama' and prefs['ollama_model'] == 'ollama-kept'
    assert prefs['lmstudio_model'] == 'saved-lm'
    assert prefs['lmstudio_url'] == lmstudio.DEFAULT_URL
    import json
    audit = [json.loads(line) for line in events.read_text(encoding='utf-8').splitlines()]
    stage = 'verification' if action == 'verify' else 'inventory'
    operation = [event for event in audit if event.get('stage') == stage]
    assert [event['status'] for event in operation] == ['running', 'done']
    assert operation[0]['operation_id'] == operation[1]['operation_id']
    assert 'private-draft-token' not in events.read_text(encoding='utf-8')


@pytest.mark.parametrize('failure', ['missing', 'unavailable', 'invalid', 'generation'])
def test_local_model_verification_rejects_missing_and_failed_models(server, tmp_path, monkeypatch, failure):
    import json

    from video_descriptor import lmstudio

    events = tmp_path / 'events.jsonl'
    monkeypatch.setenv('VIDEO_DESCRIPTOR_EVENTS', str(events))
    generation = Mock(side_effect=ValueError('Generation failed') if failure == 'generation' else None)
    monkeypatch.setattr(lmstudio, 'generate', generation)

    def call(*args, **kwargs):
        if failure == 'unavailable':
            raise ValueError('Server unavailable')
        return {'data': {}} if failure == 'invalid' else {'data': [{'id': 'available'}]}

    monkeypatch.setattr(lmstudio, 'call', call)
    response = requests.post(server.removesuffix('/video.mp4') + '/api/translation-settings', json={
        'action': 'verify', 'lmstudio_model': 'available' if failure == 'generation' else 'missing'}, timeout=5)
    assert response.status_code == 400
    assert 'error' in response.json()
    assert generation.call_count == (1 if failure == 'generation' else 0)
    audit = [json.loads(line) for line in events.read_text(encoding='utf-8').splitlines()]
    operation = [event for event in audit if event.get('stage') == 'verification']
    assert [event['status'] for event in operation] == ['running', 'error']
    assert operation[0]['operation_id'] == operation[1]['operation_id']


def _row(start, end, speaker, text):
    return {'start': start, 'end': end, 'speaker': speaker, 'text': text}


def test_endpoint_returns_selected_version_with_edits_and_names_without_translation(server, tmp_path, monkeypatch):
    import json
    events = tmp_path / 'events.jsonl'
    monkeypatch.setenv('VIDEO_DESCRIPTOR_EVENTS', str(events))
    folder = tmp_path / 'output' / 'ai'
    folder.mkdir(parents=True)
    (folder / 'speech.json').write_text(json.dumps({
        'status': 'done', 'duration': 20, 'speaker_names': {'S0': 'Анна'},
        'segments': [_row(0, -1, 'S0', 'Первая.'), _row(4, 6, 'S0', 'Вторая.'), _row(8, 9, 'S1', 'Ответ.')]}), encoding='utf-8')
    (folder / 'translations.json').write_text(json.dumps({'s1': 'Перевод'}))
    base = server.removesuffix('/video.mp4')
    reply = requests.get(base + '/api/transcript-ai?folder=ai', timeout=5)
    assert reply.status_code == 200
    assert reply.headers['Content-Type'] == 'text/markdown; charset=utf-8'
    assert 'Content-Disposition' not in reply.headers
    assert [line for line in reply.text.split("## Реплики\n\n", 1)[1].splitlines()] == ['[00:00:00] Анна: Первая. Вторая.', '[00:00:08] S1: Ответ.']
    assert 'Перевод' not in reply.text
    download = requests.get(base + '/api/transcript-ai?folder=ai&download=1', timeout=5)
    assert download.text == reply.text and 'attachment' in download.headers['Content-Disposition']
    assert requests.get(base + '/api/transcript-ai?folder=..', timeout=5).status_code == 404
    assert 'Первая' not in events.read_text(encoding='utf-8')
