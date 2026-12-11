import importlib.util
import json
import sys
import threading
from http.server import ThreadingHTTPServer
from pathlib import Path
from types import SimpleNamespace

import requests

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'windows-app'))


def native_server(tmp_path, monkeypatch):
    spec = importlib.util.spec_from_file_location('upload_failure_native_app', ROOT / 'windows-app/app.py')
    app = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(app)
    import component_manager
    import compute
    import setup_service
    import storage_service
    lock = threading.RLock()
    monkeypatch.setattr(compute, 'ComputeManager', lambda *args: SimpleNamespace(_lock=lock, snapshot=lambda: {'device': 'AUTO'}))
    monkeypatch.setattr(setup_service, 'SetupService', lambda *args: SimpleNamespace(bootstrap=lambda: None, diagnostics=dict))
    monkeypatch.setattr(component_manager, 'ComponentManager', lambda *args, **kwargs: None)
    monkeypatch.setattr(storage_service, 'StorageService', lambda *args: SimpleNamespace(blocked=lambda: False, snapshot=dict))
    (tmp_path / 'records').mkdir()
    handler = app.make_handler({'workspace': str(tmp_path / 'records'), 'npu_worker_directory': 'unused'},
                               'instance', SimpleNamespace(snapshot=dict))
    return ThreadingHTTPServer(('127.0.0.1', 0), handler), lock


def test_upload_failure_is_recorded_without_file_name_and_needs_instance(tmp_path, monkeypatch):
    events = tmp_path / 'logs/events.jsonl'
    monkeypatch.setenv('VIDEO_DESCRIPTOR_EVENTS', str(events))
    server, lock = native_server(tmp_path, monkeypatch)
    with server:
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        url = f'http://127.0.0.1:{server.server_port}/api/native/upload-failed'
        headers = {'X-App-Instance': 'instance'}
        try:
            body = {'reason': 'file_changed', 'percent': 0, 'size': 1024}
            assert requests.post(url, json=body, timeout=3).status_code == 403
            assert requests.post(url, json=body, headers={**headers, 'Origin': 'http://evil.test'}, timeout=3).status_code == 403
            for bad in ({'reason': 'other', 'percent': 0, 'size': 1}, {'reason': 'connection_lost', 'percent': 101, 'size': 1},
                        {'reason': 'connection_lost', 'percent': True, 'size': 1}, {'reason': 'file_changed', 'percent': 0, 'size': -1},
                        ['file_changed']):
                assert requests.post(url, json=bad, headers=headers, timeout=3).status_code == 400, bad
            # A running job or setup holds the device lock: recording the failure must not wait for it.
            with lock:
                response = requests.post(url, json={**body, 'filename': 'D:/Users/me/secret.mp4'}, headers=headers, timeout=3)
            assert response.status_code == 200, response.text
            assert requests.post(url, json={'reason': 'connection_lost', 'percent': 42, 'size': 2048},
                                 headers=headers, timeout=3).status_code == 200
        finally:
            server.shutdown()
            thread.join()
    text = events.read_text(encoding='utf-8')
    assert 'secret.mp4' not in text
    failed = [e for e in map(json.loads, text.splitlines()) if e['action'] == 'upload_failed']
    assert [(e['reason'], e['percent'], e['size_bytes'], e['status'], e['stage']) for e in failed] == [
        ('file_changed', 0, 1024, 'error', 'upload'), ('connection_lost', 42, 2048, 'error', 'upload')]
    from video_descriptor.action_history import describe
    assert describe(failed[0]).startswith('Копирование файла прервано')


def test_native_pdf_audit_records_only_correlated_status(tmp_path, monkeypatch):
    events = tmp_path / 'events.jsonl'
    monkeypatch.setenv('VIDEO_DESCRIPTOR_EVENTS', str(events))
    server, _ = native_server(tmp_path, monkeypatch)
    operation = 'a' * 32
    with server:
        thread = threading.Thread(target=server.serve_forever)
        thread.start()
        base = f'http://127.0.0.1:{server.server_port}'
        url = base + '/api/native/notes-pdf'
        try:
            data = {'operation': operation, 'outcome': 'running'}
            assert requests.post(url, json=data, timeout=3).status_code == 403
            headers = {'X-App-Instance': 'instance'}
            assert requests.post(url, json=data, headers={**headers, 'Origin': base}, timeout=3).status_code == 403
            assert requests.post(url, json={**data, 'outcome': 'invalid'}, headers=headers, timeout=3).status_code == 400
            for outcome in ('running', 'cancelled'):
                assert requests.post(url, json={**data, 'outcome': outcome, 'path': 'PRIVATE.pdf'},
                                     headers=headers, timeout=3).status_code == 200
        finally:
            server.shutdown()
            thread.join()
    log = events.read_text(encoding='utf-8')
    assert 'PRIVATE.pdf' not in log
    pdf = [e for e in map(json.loads, log.splitlines()) if e['action'] == 'notes_pdf_export']
    assert [(e['operation_id'], e['stage'], e['status']) for e in pdf] == [
        (operation, 'export', 'running'), (operation, 'export', 'cancelled')]


def test_upload_ui_explains_changed_file_and_diagnostics_shows_progress():
    script = (ROOT / 'windows-app/ui/app.js').read_text(encoding='utf-8')
    page = (ROOT / 'windows-app/ui/index.html').read_text(encoding='utf-8')
    assert 'Проверьте диагностику и повторите загрузку' not in script
    assert 'file.slice(0,1).arrayBuffer()' in script and 'Файл изменился после выбора' in script
    assert "'/api/native/upload-failed'" in script and "'X-App-Instance':instance" in script
    assert '<p id="diagnostics-status" class="vd-help" role="status" aria-live="polite"></p>' in page
    assert "event.detail.command==='diagnostics')refreshDiagnostics(false)" in script
    assert "location.hash==='#diagnostics')refreshDiagnostics(false)" in script
    assert "$('diagnostics-refresh').onclick=()=>refreshDiagnostics(true)" in script
