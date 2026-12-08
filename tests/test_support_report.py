import importlib.util
import json
import platform
import sys
import threading
import uuid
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


TRACEBACK_OLD = '''Traceback (most recent call last):
  File "D:\\\\app\\\\video_descriptor\\\\speech_devices.py", line 143, in recognize
    return self.recover(directory)
TimeoutError: worker timed out
'''
TRACEBACK_LAST = '''Traceback (most recent call last):
  File "D:\\\\app\\\\video_descriptor\\\\jobs.py", line 20, in write_json
    raise OSError(path)
OSError: first

During handling of the above exception, another exception occurred:

Traceback (most recent call last):
  File "D:\\\\app\\\\video_descriptor\\\\atomic_file.py", line 116, in write_text
    with tempfile.NamedTemporaryFile(dir=path.parent):
FileNotFoundError: [Errno 2] No such file or directory: 'D:\\\\x\\\\.vad.json.tmp'
'''


def hub_jobs(workspace):
    jobs = workspace / 'output/jobs'
    rows = {
        'ok-job': {'status': 'done', 'mode': 'postprocess', 'task': 'notes', 'app_version': '0.9.6', 'app_build': 18,
                   'created': 1796734000.0, 'finished': 1796734100.5},
        'crashed-job': {'status': 'error', 'mode': 'audio', 'engine': 'whisper-local', 'cancelled': False,
                        'device_plan': {'selected': 'GPU', 'backends': [{'command': ['python.exe']}]},
                        'error': 'Распознавание прервано', 'created': 1796734689.7, 'finished': 1796734847.6},
        'plain-error': {'status': 'error', 'mode': 'postprocess', 'task': 'notes', 'app_version': '0.9.6',
                        'app_build': 18, 'error': 'LM Studio: модель не загружена', 'finished': 1796734900.0},
        'stopped-job': {'status': 'error', 'mode': 'audio', 'cancelled': True, 'error': 'Остановлено по вашей команде.',
                        'finished': 1796734950.0},
        'queued-job': {'status': 'queued', 'mode': 'audio', 'created': 1796734960.0},
    }
    for name, job in rows.items():
        (jobs / name).mkdir(parents=True, exist_ok=True)
        (jobs / name / 'job.json').write_text(json.dumps({'id': name, **job}), encoding='utf-8')
    (jobs / 'crashed-job/run.log').write_text(
        '15:01:30 Извлечение аудио\n' + TRACEBACK_OLD + '15:03:22 Повтор\n' + TRACEBACK_LAST + '15:04:00 конец\n', encoding='utf-8')
    (jobs / 'plain-error/run.log').write_text('15:00 Конспект\n', encoding='utf-8')


def hub_build(tmp_path, here, value, clock=lambda: 1796740000.0, description='Распознавание падает на GPU'):
    return support_report.build(description=description, value=value, here=here, version='0.9.6', build_number=18,
                                destination=tmp_path / 'desktop', clock=clock,
                                source={'repo': 'IavnFGV/video-descriptor', 'ref': 'v0.9.6-build.0018',
                                        'commit': 'a' * 40})


def hub_files(path):
    files = read(path)
    events = [json.loads(line) for line in files['report-hub/events.jsonl'].decode('utf-8').splitlines()]
    return files, json.loads(files['report-hub/envelope.json']), {event['id']: event for event in events}


def test_report_hub_envelope_follows_format_v1(tmp_path, monkeypatch):
    monkeypatch.delenv('VIDEO_DESCRIPTOR_EVENTS', raising=False)
    here, value = installation(tmp_path)
    files, envelope, _ = hub_files(hub_build(tmp_path, here, value)['path'])
    assert {'format', 'app', 'version', 'kind', 'created_utc'} <= set(envelope)
    assert envelope['format'] == 1 and envelope['app'] == 'video-descriptor' and envelope['kind'] == 'bug'
    assert envelope['version'] == '0.9.6' and envelope['build'] == 18
    assert envelope['created_utc'] == '2026-12-08T14:26:40Z'
    assert envelope['description'] == 'Распознавание падает на GPU'
    assert envelope['source'] == {'repo': 'IavnFGV/video-descriptor', 'ref': 'v0.9.6-build.0018', 'commit': 'a' * 40}
    assert str(uuid.UUID(envelope['installation_id'])) == envelope['installation_id']
    assert uuid.UUID(envelope['installation_id']).version == 4
    assert set(envelope['platform']) == {'os', 'arch', 'runtime'}
    assert envelope['platform']['runtime'].startswith('Python 3.')
    assert platform.node() not in json.dumps(envelope['platform'])
    # The pre-existing archive layout is unchanged.
    assert {'report.json', 'config.json', 'manifest.json', 'jobs/failed-job/job.json'} <= set(files)
    assert 'report-hub/envelope.json' in json.loads(files['manifest.json'])['included']


def test_report_hub_events_for_failed_succeeded_and_cancelled_jobs(tmp_path, monkeypatch):
    monkeypatch.delenv('VIDEO_DESCRIPTOR_EVENTS', raising=False)
    here, value = installation(tmp_path)
    hub_jobs(Path(value['workspace']))
    _, _, events = hub_files(hub_build(tmp_path, here, value)['path'])
    assert 'job:stopped-job' not in events and 'job:queued-job' not in events
    assert events['job:ok-job'] == {'id': 'job:ok-job', 'time_utc': '2026-12-08T12:48:20Z', 'status': 'succeeded',
                                    'operation': 'postprocess', 'build': 18}
    crashed = events['job:crashed-job']
    assert crashed['status'] == 'failed' and crashed['operation'] == 'audio'
    assert crashed['build'] is None  # Jobs created before this change carry no build.
    assert crashed['time_utc'] == '2026-12-08T13:00:47Z'
    assert crashed['user_message'] == 'Распознавание прервано'
    assert crashed['attributes'] == {'engine': 'whisper-local', 'device': 'GPU', 'mode': 'audio'}
    # The last traceback (with its chained cause) failed the job, not the earlier retry.
    assert crashed['error']['type'] == 'FileNotFoundError'
    assert crashed['error']['message'].startswith('[Errno 2] No such file or directory')
    assert crashed['error']['traceback'].startswith('Traceback (most recent call last):')
    assert 'During handling of the above exception' in crashed['error']['traceback']
    assert 'TimeoutError' not in crashed['error']['traceback']
    assert crashed['error']['traceback'].rstrip().endswith(".vad.json.tmp'")
    plain = events['job:plain-error']
    assert plain['error'] == {'message': 'LM Studio: модель не загружена'} and plain['build'] == 18
    # Existing fixture jobs: one done, one interrupted without a traceback.
    assert events['job:done-job']['status'] == 'succeeded'
    assert events['job:failed-job']['error'] == {'message': 'Рабочий процесс был прерван'}


def test_report_hub_ids_stable_description_private_and_installation_kept(tmp_path, monkeypatch):
    monkeypatch.delenv('VIDEO_DESCRIPTOR_EVENTS', raising=False)
    here, value = installation(tmp_path)
    hub_jobs(Path(value['workspace']))
    first = hub_files(hub_build(tmp_path, here, value, description='ОПИСАНИЕ-ПОЛЬЗОВАТЕЛЯ')['path'])
    second = hub_files(hub_build(tmp_path, here, value, clock=lambda: 1796743600.0,
                                 description='ОПИСАНИЕ-ПОЛЬЗОВАТЕЛЯ')['path'])
    assert first[2] == second[2]
    assert first[1]['installation_id'] == second[1]['installation_id'] == support_report.installation_id(here)
    assert (here / 'runtime/installation.json').is_file()
    assert not list(Path(value['workspace']).rglob('installation.json'))
    hub = first[0]['report-hub/events.jsonl']
    assert 'ОПИСАНИЕ-ПОЛЬЗОВАТЕЛЯ'.encode() not in hub
    assert 'ОПИСАНИЕ-ПОЛЬЗОВАТЕЛЯ'.encode() in first[0]['report-hub/envelope.json']
    for private in (b'PRIVATE PROMPT', b'SECRET-KEY', b'SECRET-TOKEN', b'PRIVATE TRANSCRIPT'):
        assert private not in b''.join(first[0].values())
    assert b'python.exe' not in hub  # device plan commands stay out of attributes


def test_installation_id_unavailable_state_is_omitted(tmp_path, monkeypatch):
    here = tmp_path / 'windows-app'
    here.mkdir()
    (here / 'runtime').write_text('not a folder', encoding='utf-8')
    assert support_report.installation_id(here) is None
    envelope = support_report.envelope(description='x', created=support_report.datetime.now(support_report.UTC),
                                       version='0.9.6', build_number=None, here=here, source=None)
    assert 'installation_id' not in envelope and 'source' not in envelope and envelope['build'] is None


def test_last_traceback_handles_missing_and_cut_tracebacks():
    assert support_report.last_traceback('only progress\n') is None
    cut = support_report.last_traceback('Traceback (most recent call last):\n  File "x.py", line 1, in f\n')
    assert 'type' not in cut and 'message' not in cut
    bare = support_report.last_traceback('Traceback (most recent call last):\n  File "x.py", line 1\nKeyboardInterrupt\n')
    assert bare['type'] == 'KeyboardInterrupt' and bare['message'] == ''


def test_backend_errors_become_http_events_without_disconnect_noise(tmp_path, monkeypatch):
    monkeypatch.delenv('VIDEO_DESCRIPTOR_EVENTS', raising=False)
    spec = importlib.util.spec_from_file_location('support_backend_app', ROOT / 'windows-app/app.py')
    app = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(app)
    here, value = installation(tmp_path)
    target = here / 'runtime/logs/backend-errors.jsonl'
    try:
        raise KeyError('speech')
    except KeyError as exc:
        app.record_backend_error(exc, path=target, clock=lambda: 1796734000.0)
    assert app.client_disconnected(ConnectionAbortedError(10053, 'aborted'))
    assert app.client_disconnected(BrokenPipeError())
    assert not app.client_disconnected(KeyError('x'))
    recorded = []
    monkeypatch.setattr(app, 'record_backend_error', lambda error: recorded.append(error))
    server = app.NativeHTTPServer.__new__(app.NativeHTTPServer)
    for error in (ConnectionResetError(10054, 'reset'), ValueError('bad state')):
        try:
            raise error
        except (ConnectionResetError, ValueError):
            monkeypatch.setattr(ThreadingHTTPServer, 'handle_error', lambda *args: None)
            server.handle_error(None, ('127.0.0.1', 1))
    assert [type(e) for e in recorded] == [ValueError]
    first = hub_files(hub_build(tmp_path, here, value)['path'])[2]
    second = hub_files(hub_build(tmp_path, here, value, clock=lambda: 1796743600.0)['path'])[2]
    http = [event for event in first.values() if event.get('operation') == 'http']
    assert len(http) == 1 and http[0]['id'].startswith('http:2026-12-08T12:46:40Z:')
    assert http[0]['error']['type'] == 'KeyError' and 'raise KeyError' in http[0]['error']['traceback']
    assert http[0]['status'] == 'failed' and http[0]['build'] == app.BUILD
    assert http[0]['id'] in second
