"""Problem report: one local zip with logs and job states for the developers.

The bundle uses an allow-list of diagnostic files. Media, transcripts, model
answers, prompts, credentials and config.local.json values with secret-looking
names never enter it. Nothing is uploaded: the user forwards the file.
"""
from __future__ import annotations

import json
import os
import platform
import re
import sys
import time
import zipfile
from datetime import UTC, datetime
from pathlib import Path

MAX_DESCRIPTION = 5000
EVENTS_TAIL = 8 * 1024 * 1024
LOG_TAIL = 2 * 1024 * 1024
JOB_LOG_TAIL = 1024 * 1024
MAX_JOBS = 300
MAX_COMPONENT_LOGS = 40
SECRET = re.compile(r'prompt|token|secret|password|passwd|api[_-]?key|authorization|cookie|instruction|^key$', re.IGNORECASE)


def redact(value):
    """Hide values of secret-looking keys; keep booleans/numbers (e.g. has_key)."""
    if isinstance(value, dict):
        return {key: ('[скрыто]' if SECRET.search(str(key)) and value[key] not in (None, '', [], {})
                      and not isinstance(value[key], (bool, int, float)) else redact(value[key]))
                for key in value}
    if isinstance(value, list):
        return [redact(item) for item in value]
    return value


def tail(path, limit):
    with Path(path).open('rb') as source:
        source.seek(0, 2)
        size = source.tell()
        source.seek(max(0, size - limit))
        data = source.read()
    if size > limit:
        # Drop the partial first line and state the truncation explicitly.
        data = b'[...first %d bytes omitted...]\n' % (size - limit) + data.split(b'\n', 1)[-1]
    return data


def desktop_folder():
    """Real (possibly OneDrive-redirected) Desktop; home folder as a fallback."""
    if os.name == 'nt':
        try:
            import ctypes
            from uuid import UUID
            guid = (ctypes.c_byte * 16).from_buffer_copy(UUID('{B4BFCC3A-DB2C-424C-B029-7FE99A87C641}').bytes_le)
            pointer = ctypes.c_wchar_p()
            if ctypes.windll.shell32.SHGetKnownFolderPath(ctypes.byref(guid), 0, None, ctypes.byref(pointer)) == 0:
                try:
                    folder = Path(pointer.value) if pointer.value else None
                finally:
                    ctypes.windll.ole32.CoTaskMemFree(pointer)
                if folder is not None and folder.is_dir():
                    return folder
        except (OSError, AttributeError, ValueError):
            pass
    folder = Path.home() / 'Desktop'
    return folder if folder.is_dir() else Path.home()


class Bundle:
    def __init__(self, archive):
        self.archive, self.included, self.skipped = archive, [], []

    def json(self, name, value):
        self.archive.writestr(name, json.dumps(value, ensure_ascii=False, indent=2, default=str))
        self.included.append(name)

    def file(self, name, path, limit):
        try:
            self.archive.writestr(name, tail(path, limit))
            self.included.append(name)
        except OSError as exc:
            self.skipped.append({'file': name, 'reason': type(exc).__name__})

    def section(self, name, produce):
        """A failing diagnostic source is recorded, never aborts the report."""
        try:
            self.json(name, produce())
        except Exception as exc:  # noqa: BLE001 - the report must survive any broken subsystem
            self.skipped.append({'file': name, 'reason': type(exc).__name__, 'message': str(exc)[:500]})


def jobs(workspace):
    folder = Path(workspace) / 'output' / 'jobs'
    rows = []
    for path in folder.glob('*/job.json'):
        try:
            rows.append((path.stat().st_mtime, path.parent))
        except OSError:
            continue
    rows.sort(reverse=True)
    return folder, [item for _, item in rows[:MAX_JOBS]]


def summary(job_folders):
    counts, failed = {}, []
    for folder in job_folders:
        try:
            job = json.loads((folder / 'job.json').read_text(encoding='utf-8'))
        except (OSError, ValueError):
            counts['unreadable'] = counts.get('unreadable', 0) + 1
            continue
        status = str(job.get('status'))
        counts[status] = counts.get(status, 0) + 1
        if status == 'error':
            failed.append({'id': folder.name, 'mode': job.get('mode'), 'task': job.get('task'),
                           'engine': job.get('engine'), 'error': str(job.get('error') or '')[:1000],
                           'cancelled': bool(job.get('cancelled')), 'created': job.get('created'),
                           'finished': job.get('finished')})
    return {'counts': counts, 'failed': failed}


def build(*, description, value, here, version, build_number, sources=None, destination=None, clock=time.time):
    """Write the report zip and return {path, included, skipped}.

    `sources` maps a section name to a zero-argument callable returning JSON data
    (diagnostics, components, storage...). Each is isolated from the others.
    """
    if not isinstance(description, str) or not description.strip():
        raise ValueError('Опишите, что произошло или что нужно доработать')
    description = description.strip()[:MAX_DESCRIPTION]
    here = Path(here)
    created = datetime.fromtimestamp(clock(), UTC)
    folder = Path(destination) if destination else desktop_folder()
    folder.mkdir(parents=True, exist_ok=True)
    target = folder / f'VideoDescriptor-report-{created:%Y%m%d-%H%M%S}.zip'
    temporary = target.with_suffix('.zip.tmp')
    workspace = Path(value['workspace'])
    events = Path(os.getenv('VIDEO_DESCRIPTOR_EVENTS') or Path(value.get('application_log_directory') or here / 'runtime/logs') / 'events.jsonl')
    log_folders = list(dict.fromkeys([here / 'runtime' / 'logs', events.parent]))
    components = Path(value.get('ai_components_directory') or Path(os.environ.get('LOCALAPPDATA', Path.home())) / 'VideoDescriptor/ai-components')
    try:
        with zipfile.ZipFile(temporary, 'w', zipfile.ZIP_DEFLATED) as archive:
            bundle = Bundle(archive)
            jobs_folder, job_folders = jobs(workspace)
            bundle.json('report.json', {
                'format': 1, 'created_utc': created.isoformat(), 'description': description,
                'app': {'version': version, 'build': build_number, 'installation': str(here.parent)},
                'system': {'platform': platform.platform(), 'machine': platform.machine(),
                           'python': sys.version.split()[0], 'processors': os.cpu_count()},
                'workspace': str(workspace), 'records_directory_configured': bool(value.get('records_directory')),
                'jobs': summary(job_folders)})
            bundle.json('config.json', redact({key: item for key, item in value.items()}))
            for name, produce in (sources or {}).items():
                bundle.section(f'diagnostics/{name}.json', produce)
            for log_folder in log_folders:
                prefix = 'logs/' if log_folder == here / 'runtime' / 'logs' else 'logs-custom/'
                for path in sorted(log_folder.glob('*.log')) + sorted(log_folder.glob('*.jsonl')):
                    bundle.file(prefix + path.name, path, EVENTS_TAIL if path.suffix == '.jsonl' else LOG_TAIL)
            if (jobs_folder / 'worker.log').is_file():
                bundle.file('jobs/worker.log', jobs_folder / 'worker.log', LOG_TAIL)
            for job_folder in job_folders:
                bundle.section(f'jobs/{job_folder.name}/job.json',
                               lambda job_folder=job_folder: redact(json.loads((job_folder / 'job.json').read_text(encoding='utf-8'))))
                if (job_folder / 'run.log').is_file():
                    bundle.file(f'jobs/{job_folder.name}/run.log', job_folder / 'run.log', JOB_LOG_TAIL)
            for name in ('state.json', 'preparation.json'):
                if (components / name).is_file():
                    bundle.section(f'ai-components/{name}', lambda name=name: redact(json.loads((components / name).read_text(encoding='utf-8'))))
            component_logs = sorted(components.glob('*.log')) + sorted(components.glob('*/*.log'))
            for path in component_logs[:MAX_COMPONENT_LOGS]:
                bundle.file('ai-components/' + path.relative_to(components).as_posix(), path, LOG_TAIL)
            bundle.json('manifest.json', {'included': bundle.included, 'skipped': bundle.skipped,
                                          'excluded_by_design': ['видео и аудио', 'расшифровки, переводы, конспекты',
                                                                 'запросы и ответы моделей', 'ключи, токены и пароли']})
        temporary.replace(target)
    except BaseException:
        temporary.unlink(missing_ok=True)
        raise
    return {'path': str(target), 'folder': str(folder), 'included': len(bundle.included), 'skipped': bundle.skipped}


def reveal(path):
    """Select the report in Explorer; harmless no-op elsewhere."""
    if os.name == 'nt':
        import subprocess
        subprocess.Popen(['explorer.exe', '/select,', str(path)])
