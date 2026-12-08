"""«Отправить разработчику»: upload client, endpoint, packaging and release workflow."""
import importlib.util
import json
import sys
import threading
import time
import zipfile
from email.parser import BytesParser
from email.policy import HTTP
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from types import SimpleNamespace

import pytest
import requests
import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'windows-app'))
TOKEN = 'TEST-UPLOAD-TOKEN-4f9c2b'


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


report_hub = load('report_hub_under_test', ROOT / 'windows-app/report_hub.py')


class FakeHub:
    """Local stand-in for Report Hub; `reply` decides each response."""

    def __init__(self):
        self.requests, self.reply = [], ('json', 201, {'id': 'r-1', 'duplicate': False}, {})
        hub = self

        class Handler(BaseHTTPRequestHandler):
            protocol_version = 'HTTP/1.1'

            def log_message(self, *args):
                pass

            def do_POST(self):
                length = self.headers.get('Content-Length')
                body = self.rfile.read(int(length)) if length else b''
                hub.requests.append({'headers': dict(self.headers), 'body': body, 'path': self.path})
                kind, status, payload, headers = hub.reply
                if kind == 'drop':
                    self.close_connection = True
                    self.connection.shutdown(2)
                    return
                if kind == 'sleep':
                    time.sleep(status)
                    return
                data = payload if isinstance(payload, bytes) else json.dumps(payload).encode()
                self.send_response(status)
                for key, value in headers.items():
                    self.send_header(key, value)
                self.send_header('Content-Type', 'application/json')
                self.send_header('Content-Length', str(len(data)))
                self.end_headers()
                self.wfile.write(data)

        self.server = ThreadingHTTPServer(('127.0.0.1', 0), Handler)
        self.url = f'http://127.0.0.1:{self.server.server_port}/v1/reports'
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)

    def __enter__(self):
        self.thread.start()
        return self

    def __exit__(self, *args):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join()


@pytest.fixture
def hub():
    with FakeHub() as server:
        yield server


@pytest.fixture
def archive(tmp_path):
    path = tmp_path / 'VideoDescriptor-report-20261208-120000.zip'
    with zipfile.ZipFile(path, 'w') as target:
        target.writestr('report-hub/envelope.json', json.dumps({'format': 1, 'app': 'video-descriptor'}))
        target.writestr('report.json', '{"description": "Описание"}')
    return path


def attachment(request):
    headers = request['headers']
    message = BytesParser(policy=HTTP).parsebytes(
        b'Content-Type: ' + headers['Content-Type'].encode() + b'\r\n\r\n' + request['body'])
    parts = list(message.iter_parts())
    assert [part.get_param('name', header='content-disposition') for part in parts] == ['attachment']
    return parts[0].get_payload(decode=True)


def test_accepted_request_has_bearer_length_and_exact_zip(hub, archive):
    result = report_hub.upload(archive, {'url': hub.url, 'token': TOKEN})
    assert result == {'id': 'r-1', 'duplicate': False}
    request, = hub.requests
    assert request['headers']['Authorization'] == 'Bearer ' + TOKEN
    assert int(request['headers']['Content-Length']) == len(request['body'])
    assert 'Transfer-Encoding' not in request['headers']
    assert request['headers']['Content-Type'].startswith('multipart/form-data; boundary=')
    assert attachment(request) == archive.read_bytes()


def test_duplicate_is_success(hub, archive):
    hub.reply = ('json', 200, {'id': 'r-1', 'duplicate': True}, {})
    assert report_hub.upload(archive, {'url': hub.url, 'token': TOKEN}) == {'id': 'r-1', 'duplicate': True}


@pytest.mark.parametrize(('status', 'headers', 'kind', 'text'), [
    (401, {}, 'unauthorized', 'ключ'),
    (403, {}, 'unauthorized', 'ключ'),
    (413, {}, 'too_large', '20 МБ'),
    (422, {}, 'rejected', 'код 422'),
    (429, {'Retry-After': '120'}, 'rate_limited', 'через 2 мин'),
    (429, {}, 'rate_limited', 'Слишком часто, попробуйте позже'),
    (500, {}, 'unavailable', 'код 500'),
    (503, {'Retry-After': '30'}, 'unavailable', 'временно недоступен'),
    (302, {'Location': 'https://example.invalid/steal'}, 'bad_response', 'непонятно'),
    (201, {}, 'bad_response', 'непонятно'),
])
def test_server_errors_are_classified_without_secrets(hub, archive, status, headers, kind, text):
    hub.reply = ('json', status, b'not json' if status == 201 else {'error': 'x'}, headers)
    with pytest.raises(report_hub.UploadError) as caught:
        report_hub.upload(archive, {'url': hub.url, 'token': TOKEN})
    assert caught.value.kind == kind and caught.value.status == status
    assert text in str(caught.value) and TOKEN not in str(caught.value)
    assert len(hub.requests) == 1  # a redirect is never followed with the token


def test_retry_after_accepts_http_date():
    assert report_hub.retry_seconds('Wed, 09 Dec 2026 00:10:00 GMT', clock=lambda: 1796774400) == 600
    assert report_hub.retry_seconds('garbage') is None and report_hub.retry_seconds(None) is None


def test_dropped_connection_timeout_and_refused(hub, archive, tmp_path):
    hub.reply = ('drop', 0, b'', {})
    with pytest.raises(report_hub.UploadError) as caught:
        report_hub.upload(archive, {'url': hub.url, 'token': TOKEN})
    assert caught.value.kind == 'network'
    hub.reply = ('sleep', 2, b'', {})
    with pytest.raises(report_hub.UploadError) as caught:
        report_hub.upload(archive, {'url': hub.url, 'token': TOKEN}, connect_timeout=0.5)
    assert caught.value.kind == 'timeout'
    closed = ThreadingHTTPServer(('127.0.0.1', 0), BaseHTTPRequestHandler)
    port = closed.server_port
    closed.server_close()
    with pytest.raises(report_hub.UploadError) as caught:
        report_hub.upload(archive, {'url': f'http://127.0.0.1:{port}/v1/reports', 'token': TOKEN}, connect_timeout=2)
    # Windows retries SYN to a closed port until the connect timeout.
    assert caught.value.kind in {'unavailable', 'timeout'}


def test_total_deadline_stops_a_slow_upload(hub, archive):
    ticks = iter([0, 0, 500])
    with pytest.raises(report_hub.UploadError) as caught:
        report_hub.upload(archive, {'url': hub.url, 'token': TOKEN}, clock=lambda: next(ticks, 500))
    assert caught.value.kind == 'timeout'


def test_oversized_archive_is_not_sent(hub, archive, monkeypatch):
    monkeypatch.setattr(report_hub, 'MAX_BODY', 10)
    with pytest.raises(report_hub.UploadError) as caught:
        report_hub.upload(archive, {'url': hub.url, 'token': TOKEN})
    assert caught.value.kind == 'too_large' and hub.requests == []


def test_settings_require_token_and_safe_url(tmp_path, monkeypatch):
    monkeypatch.delenv(report_hub.URL_OVERRIDE, raising=False)
    assert report_hub.settings(tmp_path) is None
    target = tmp_path / report_hub.SETTINGS
    for value in ({'url': 'https://hub.example/v1/reports', 'token': ''}, {'url': 'https://hub.example/v1/reports'},
                  {'url': 'http://hub.example/v1/reports', 'token': TOKEN}, ['x'],
                  {'url': 'https://hub.example/v1/reports', 'token': 'a\nb'}):
        target.write_text(json.dumps(value), encoding='utf-8')
        assert report_hub.settings(tmp_path) is None, value
    target.write_text(json.dumps({'url': 'https://hub.example/v1/reports', 'token': TOKEN}), encoding='utf-8')
    assert report_hub.settings(tmp_path) == {'url': 'https://hub.example/v1/reports', 'token': TOKEN}
    monkeypatch.setenv(report_hub.URL_OVERRIDE, 'http://127.0.0.1:9/v1/reports')
    assert report_hub.settings(tmp_path)['url'] == 'http://127.0.0.1:9/v1/reports'


def test_release_build_writes_settings_only_with_secret():
    build = load('build_release_report_hub', ROOT / 'windows-app/build_release.py')
    assert build.report_hub_settings({}) is None
    assert build.report_hub_settings({'REPORT_HUB_UPLOAD_TOKEN': '  '}) is None
    assert build.report_hub_settings({'REPORT_HUB_UPLOAD_TOKEN': TOKEN}) == {'url': build.REPORT_HUB_URL, 'token': TOKEN}
    assert build.REPORT_HUB_URL.startswith('https://')
    assert ROOT / 'windows-app/report_hub.py' in build.source_paths()
    assert ROOT / 'windows-app/report-hub.json' not in build.source_paths()
    installer = (ROOT / 'windows-app/installer.iss').read_text(encoding='utf-8')
    assert '[InstallDelete]\nType: files; Name: "{app}\\windows-app\\report-hub.json"' in installer.replace(
        "; A build without the Report Hub secret must not keep an older build's upload settings.\n", '')


def test_release_workflow_passes_optional_secret_only_to_build_steps():
    release = yaml.safe_load((ROOT / '.github/workflows/windows-release.yml').read_text(encoding='utf-8'))
    assert release['jobs']['verify']['secrets'] == {'REPORT_HUB_UPLOAD_TOKEN': '${{ secrets.REPORT_HUB_UPLOAD_TOKEN }}'}
    full = yaml.safe_load((ROOT / '.github/workflows/full-acceptance.yml').read_text(encoding='utf-8'))
    declared = full['on']['workflow_call']['secrets']['REPORT_HUB_UPLOAD_TOKEN']
    assert declared['required'] is False  # forks, manual runs and local builds still build
    users = [step['name'] for job in full['jobs'].values() for step in job.get('steps', [])
             if 'REPORT_HUB_UPLOAD_TOKEN' in json.dumps(step)]
    assert users == ['Build verified runtime, ZIP and installer', 'Verify deterministic ZIP rebuild']
    for text in ((ROOT / '.github/workflows/windows-release.yml').read_text(encoding='utf-8'),
                 (ROOT / '.github/workflows/full-acceptance.yml').read_text(encoding='utf-8')):
        assert 'echo' not in ''.join(line for line in text.splitlines() if 'REPORT_HUB' in line)


@pytest.fixture
def native(tmp_path, monkeypatch):
    app = load('report_hub_native_app', ROOT / 'windows-app/app.py')
    import component_manager
    import compute
    import setup_service
    import storage_service
    import support_report as packaged
    monkeypatch.setattr(compute, 'ComputeManager', lambda *args: SimpleNamespace(_lock=threading.RLock(), snapshot=dict))
    monkeypatch.setattr(setup_service, 'SetupService', lambda *args: SimpleNamespace(bootstrap=lambda: None, diagnostics=dict))
    monkeypatch.setattr(component_manager, 'ComponentManager', lambda *args, **kwargs: None)
    monkeypatch.setattr(storage_service, 'StorageService', lambda *args: SimpleNamespace(blocked=lambda: False, snapshot=dict))
    monkeypatch.setattr(app, 'doctor', lambda value: {})
    monkeypatch.setattr(app, 'BACKEND_ERRORS', tmp_path / 'logs/backend-errors.jsonl')
    events = tmp_path / 'logs/events.jsonl'
    monkeypatch.setenv('VIDEO_DESCRIPTOR_EVENTS', str(events))
    real_build = packaged.build
    monkeypatch.setattr(packaged, 'build', lambda **kwargs: real_build(**kwargs, destination=tmp_path / 'desktop'))
    revealed = []
    monkeypatch.setattr(packaged, 'reveal', revealed.append)
    settings = {}
    monkeypatch.setattr(app, 'report_hub_settings', lambda: dict(settings) if settings else None)
    (tmp_path / 'records').mkdir()
    server = ThreadingHTTPServer(('127.0.0.1', 0), app.make_handler(
        {'workspace': str(tmp_path / 'records'), 'npu_worker_directory': 'unused'}, 'instance',
        SimpleNamespace(snapshot=dict)))
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    base = f'http://127.0.0.1:{server.server_port}'
    yield SimpleNamespace(base=base, settings=settings, events=events, revealed=revealed, tmp=tmp_path)
    server.shutdown()
    server.server_close()
    thread.join()


HEADERS = {'X-App-Instance': 'instance'}


def everything_logged(tmp_path):
    return b''.join(path.read_bytes() for path in tmp_path.rglob('*') if path.is_file() and path.suffix in {'.jsonl', '.log'})


def test_without_settings_there_is_no_send_and_save_still_works(native):
    assert requests.get(native.base + '/health', timeout=3).json()['report_send'] is False
    response = requests.post(native.base + '/api/support/report', headers=HEADERS,
                             json={'description': 'x', 'send': True}, timeout=5)
    assert response.status_code == 400 and 'недоступна' in response.json()['error']
    response = requests.post(native.base + '/api/support/report', headers=HEADERS, json={'description': 'x'}, timeout=5)
    assert response.status_code == 200 and 'sent' not in response.json() and native.revealed


def test_send_success_failure_retry_and_no_token_leak(native, hub):
    native.settings.update({'url': hub.url, 'token': TOKEN})
    assert requests.get(native.base + '/health', timeout=3).json()['report_send'] is True
    response = requests.post(native.base + '/api/support/report', headers=HEADERS,
                             json={'description': 'Отправка', 'send': True}, timeout=10)
    result = response.json()
    assert response.status_code == 200 and result['sent'] == {'id': 'r-1', 'duplicate': False}
    saved = Path(result['path'])
    assert saved.is_file() and attachment(hub.requests[-1]) == saved.read_bytes()
    assert native.revealed == []  # sending does not open Explorer

    hub.reply = ('drop', 0, b'', {})
    failed = requests.post(native.base + '/api/support/report', headers=HEADERS,
                           json={'description': 'Нет сети', 'send': True}, timeout=10).json()
    assert failed['send_error']['kind'] == 'network' and 'sent' not in failed
    assert Path(failed['path']).is_file()  # the archive stays for manual sending

    hub.reply = ('json', 429, {'error': 'slow down'}, {'Retry-After': '60'})
    limited = requests.post(native.base + '/api/support/send', headers=HEADERS, json={'path': failed['path']}, timeout=10).json()
    assert limited['send_error'] == {'kind': 'rate_limited', 'message': 'Слишком часто, попробуйте через 1 мин.', 'retry_after': 60}

    hub.reply = ('json', 200, {'id': 'r-2', 'duplicate': True}, {})
    retried = requests.post(native.base + '/api/support/send', headers=HEADERS, json={'path': failed['path']}, timeout=10).json()
    assert retried['sent'] == {'id': 'r-2', 'duplicate': True}
    assert attachment(hub.requests[-1]) == Path(failed['path']).read_bytes()

    assert requests.post(native.base + '/api/support/reveal', headers=HEADERS, json={'path': failed['path']}, timeout=5).status_code == 200
    assert native.revealed == [failed['path']]
    foreign = native.tmp / 'other.zip'
    foreign.write_bytes(b'x')
    for route in ('/api/support/send', '/api/support/reveal'):
        assert requests.post(native.base + route, headers=HEADERS, json={'path': str(foreign)}, timeout=5).status_code == 400
        assert requests.post(native.base + route, json={'path': failed['path']}, timeout=5).status_code == 403

    events = [json.loads(line) for line in native.events.read_text(encoding='utf-8').splitlines()]
    sends = [(e['status'], e.get('reason')) for e in events if e['action'] == 'support_report_send']
    assert ('done', None) in sends and ('error', 'network') in sends and ('error', 'rate_limited') in sends
    assert TOKEN.encode() not in everything_logged(native.tmp)
    for path in (native.tmp / 'desktop').glob('*.zip'):
        with zipfile.ZipFile(path) as bundle:
            assert all(TOKEN.encode() not in bundle.read(name) for name in bundle.namelist())
