import importlib.util
import json
import sys
import threading
import zipfile
from http.server import ThreadingHTTPServer
from pathlib import Path
from types import SimpleNamespace

import pytest
import requests

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'windows-app'))
spec = importlib.util.spec_from_file_location('support_report', ROOT / 'windows-app/support_report.py')
support_report = importlib.util.module_from_spec(spec)
spec.loader.exec_module(support_report)


def installation(tmp_path):
    here = tmp_path / 'app/windows-app'
    (here / 'runtime/logs').mkdir(parents=True)
    (here / 'runtime/logs/app.log').write_text('started\n', encoding='utf-8')
    (here / 'runtime/logs/events.jsonl').write_text('{"action":"job_failed","status":"error"}\n', encoding='utf-8')
    workspace = tmp_path / 'records'
    jobs = workspace / 'output/jobs'
    for name, status in (('done-job', 'done'), ('failed-job', 'error')):
        (jobs / name).mkdir(parents=True)
        (jobs / name / 'job.json').write_text(json.dumps({
            'id': name, 'status': status, 'error': 'Рабочий процесс был прерван' if status == 'error' else None,
            'construction': {'provider': 'ollama', 'article_prompt': 'PRIVATE PROMPT'},
            'llm': {'model': 'qwen', 'api_key': 'SECRET-KEY'}}), encoding='utf-8')
        (jobs / name / 'run.log').write_text('progress line\n', encoding='utf-8')
        (jobs / name / 'construction.json').write_text('{"prompt": "PRIVATE PROMPT"}', encoding='utf-8')
    (jobs / 'worker.log').write_text('Traceback: boom\n', encoding='utf-8')
    (workspace / 'output/rec/transcript.json').parent.mkdir(parents=True)
    (workspace / 'output/rec/transcript.json').write_text('PRIVATE TRANSCRIPT', encoding='utf-8')
    components = tmp_path / 'components'
    components.mkdir()
    (components / 'state.json').write_text(json.dumps({'whisper': {'state': 'ready'}}), encoding='utf-8')
    (components / 'install.log').write_text('pip ok\n', encoding='utf-8')
    (components / 'hf-token.dpapi').write_bytes(b'SECRET-TOKEN')
    value = {'workspace': str(workspace), 'records_directory': str(workspace), 'ai_components_directory': str(components),
             'gemini_api_key': 'SECRET-KEY', 'speech_device': 'AUTO', 'has_key': True}
    return here, value


def read(path):
    with zipfile.ZipFile(path) as archive:
        return {name: archive.read(name) for name in archive.namelist()}


def test_bundle_collects_logs_and_jobs_without_private_content(tmp_path, monkeypatch):
    monkeypatch.delenv('VIDEO_DESCRIPTOR_EVENTS', raising=False)
    here, value = installation(tmp_path)
    broken = lambda: (_ for _ in ()).throw(RuntimeError('diagnostics down'))
    result = support_report.build(description='  Видео застряли в ошибке  ', value=value, here=here,
                                  version='0.9.5', build_number=16, destination=tmp_path / 'desktop',
                                  sources={'setup': lambda: {'hardware': ['NPU']}, 'broken': broken})
    files = read(result['path'])
    assert Path(result['path']).parent == tmp_path / 'desktop'
    assert not list((tmp_path / 'desktop').glob('*.tmp'))
    report = json.loads(files['report.json'])
    assert report['description'] == 'Видео застряли в ошибке'
    assert report['app'] == {'version': '0.9.5', 'build': 16, 'installation': str(here.parent)}
    assert report['jobs']['counts'] == {'done': 1, 'error': 1}
    assert report['jobs']['failed'][0]['id'] == 'failed-job'
    assert {'logs/app.log', 'logs/events.jsonl', 'jobs/worker.log', 'jobs/failed-job/job.json',
            'jobs/failed-job/run.log', 'ai-components/state.json', 'ai-components/install.log',
            'diagnostics/setup.json', 'config.json', 'manifest.json'} <= set(files)
    manifest = json.loads(files['manifest.json'])
    assert manifest['skipped'][0]['file'] == 'diagnostics/broken.json'
    everything = b''.join(files.values())
    for private in (b'PRIVATE PROMPT', b'SECRET-KEY', b'SECRET-TOKEN', b'PRIVATE TRANSCRIPT'):
        assert private not in everything
    assert not any(name.endswith(('construction.json', 'transcript.json', '.dpapi')) for name in files)
    assert json.loads(files['config.json'])['has_key'] is True


def test_large_logs_are_tailed_and_empty_description_rejected(tmp_path, monkeypatch):
    monkeypatch.delenv('VIDEO_DESCRIPTOR_EVENTS', raising=False)
    here, value = installation(tmp_path)
    monkeypatch.setattr(support_report, 'LOG_TAIL', 64)
    (here / 'runtime/logs/app.log').write_bytes(b'old line\n' * 100 + b'latest failure\n')
    with pytest.raises(ValueError):
        support_report.build(description='   ', value=value, here=here, version='0.9.5', build_number=16,
                             destination=tmp_path / 'desktop')
    result = support_report.build(description='x', value=value, here=here, version='0.9.5', build_number=16,
                                  destination=tmp_path / 'desktop')
    log = read(result['path'])['logs/app.log']
    assert log.startswith(b'[...first ') and log.endswith(b'latest failure\n') and len(log) < 120


def test_redact_keeps_flags_and_hides_secret_values():
    assert support_report.redact({'hf_token': 'x', 'has_hf_token': True, 'nested': [{'Authorization': 'Bearer y'}],
                                  'prompt': '', 'model': 'small'}) == {
        'hf_token': '[скрыто]', 'has_hf_token': True, 'nested': [{'Authorization': '[скрыто]'}], 'prompt': '', 'model': 'small'}


def test_endpoint_requires_instance_records_audit_and_works_without_setup_lock(tmp_path, monkeypatch):
    spec = importlib.util.spec_from_file_location('support_native_app', ROOT / 'windows-app/app.py')
    app = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(app)
    import component_manager
    import compute
    import setup_service
    import storage_service
    lock = threading.RLock()
    monkeypatch.setattr(compute, 'ComputeManager', lambda *args: SimpleNamespace(_lock=lock, snapshot=lambda: {'device': 'AUTO'}))
    monkeypatch.setattr(setup_service, 'SetupService', lambda *args: SimpleNamespace(bootstrap=lambda: None, diagnostics=lambda: {'ok': True}))
    monkeypatch.setattr(component_manager, 'ComponentManager', lambda *args, **kwargs: None)
    monkeypatch.setattr(storage_service, 'StorageService', lambda *args: SimpleNamespace(blocked=lambda: True, snapshot=dict))
    monkeypatch.setattr(app, 'doctor', lambda value: {'doctor': True})
    events = tmp_path / 'logs/events.jsonl'
    monkeypatch.setenv('VIDEO_DESCRIPTOR_EVENTS', str(events))
    import support_report as packaged
    built = []
    real_build = packaged.build
    monkeypatch.setattr(packaged, 'build', lambda **kwargs: built.append(kwargs) or real_build(**kwargs, destination=tmp_path / 'desktop'))
    monkeypatch.setattr(packaged, 'reveal', lambda path: None)
    updates = SimpleNamespace(snapshot=lambda: {'status': 'ok'})
    (tmp_path / 'records').mkdir()
    with ThreadingHTTPServer(('127.0.0.1', 0), app.make_handler(
            {'workspace': str(tmp_path / 'records'), 'npu_worker_directory': 'unused'}, 'instance', updates)) as server:
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        base = f'http://127.0.0.1:{server.server_port}/api/support/report'
        try:
            assert requests.post(base, json={'description': 'x'}, timeout=3).status_code == 403
            headers = {'X-App-Instance': 'instance'}
            assert requests.post(base, headers=headers, json={'description': ''}, timeout=3).status_code == 400
            # Another request holds the setup lock: the report must not wait for it.
            held = threading.Event()
            release = threading.Event()
            def hold():
                with lock:
                    held.set()
                    release.wait(10)
            holder = threading.Thread(target=hold)
            holder.start()
            held.wait(3)
            try:
                response = requests.post(base, headers=headers, json={'description': 'Ошибка обработки'}, timeout=5)
            finally:
                release.set()
                holder.join()
            assert response.status_code == 200, response.text
            assert Path(response.json()['path']).is_file()
            files = read(response.json()['path'])
            assert json.loads(files['diagnostics/setup.json']) == {'ok': True}
            assert json.loads(files['diagnostics/doctor.json']) == {'doctor': True}
        finally:
            server.shutdown()
            thread.join()
    logged = [json.loads(line) for line in events.read_text(encoding='utf-8').splitlines()]
    assert any(e['action'] == 'support_report' and e['status'] == 'done' for e in logged)
    assert any(e.get('route') == '/api/support/report' and e['action'] == 'operation_finished' for e in logged)
