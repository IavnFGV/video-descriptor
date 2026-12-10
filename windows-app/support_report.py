"""Problem report: one local zip with logs and job states for the developers.

The bundle uses an allow-list of diagnostic files. Media, transcripts, model
answers, prompts, credentials and config.local.json values with secret-looking
names never enter it. This module only writes the file; report_hub.py sends it
when the user presses «Отправить разработчику».
"""
from __future__ import annotations

import contextlib
import hashlib
import json
import os
import platform
import re
import sys
import time
import uuid
import zipfile
from datetime import UTC, datetime
from pathlib import Path

MAX_DESCRIPTION = 5000
EVENTS_TAIL = 8 * 1024 * 1024
LOG_TAIL = 2 * 1024 * 1024
JOB_LOG_TAIL = 1024 * 1024
MAX_JOBS = 300
MAX_COMPONENT_LOGS = 40
HUB_FORMAT = 1
HUB_APP = 'video-descriptor'
HUB_TRACEBACK = 64 * 1024
HUB_MESSAGE = 4000
BACKEND_ERRORS = 'backend-errors.jsonl'
TRACEBACK_HEADER = 'Traceback (most recent call last):'
CHAINED = ('During handling of the above exception, another exception occurred:',
           'The above exception was the direct cause of the following exception:')
EXCEPTION_LINE = re.compile(r'^([A-Za-z_][\w.]*)(?::\s?(.*))?$')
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


def installation_id(here):
    """Random UUID4 created once per installation; stored beside runtime logs, not in records."""
    path = Path(here) / 'runtime' / 'installation.json'
    try:
        stored = uuid.UUID(json.loads(path.read_text(encoding='utf-8')).get('installation_id'))
        if stored.version == 4:
            return str(stored)
    except (OSError, ValueError, AttributeError, TypeError):
        pass
    value = str(uuid.uuid4())
    temporary = path.with_name(f'{path.name}.{os.getpid()}.tmp')
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        temporary.write_text(json.dumps({'installation_id': value}) + '\n', encoding='utf-8')
        temporary.replace(path)
    except OSError:
        # When runtime is a file, Linux reports NotADirectoryError here, not FileNotFoundError.
        with contextlib.suppress(OSError):
            temporary.unlink(missing_ok=True)
        return None  # A per-call random id would inflate the hub's installation count.
    return value


def utc(timestamp):
    return datetime.fromtimestamp(timestamp, UTC).strftime('%Y-%m-%dT%H:%M:%SZ')


def last_traceback(text):
    """The last Python traceback in a log (with its chained causes), or None.

    A job retries recognition and may print several tracebacks; the last one
    is the exception that failed it. Returns {'type', 'message', 'traceback'}.
    """
    lines = text.splitlines()
    starts = [index for index, line in enumerate(lines) if line.strip() == TRACEBACK_HEADER]
    if not starts:
        return None
    position = len(starts) - 1

    def block(start):
        """Lines of one traceback up to and including its exception line."""
        end = start + 1
        while end < len(lines) and (lines[end].startswith((' ', '\t')) or not lines[end].strip()):
            end += 1
        return end  # index of the exception line (or len(lines) if cut off)

    end = block(starts[position])
    first = starts[position]
    # Include chained tracebacks printed before the final one.
    while position > 0:
        previous = block(starts[position - 1])
        between = [line.strip() for line in lines[previous + 1:first] if line.strip()]
        if previous < first and between and all(line in CHAINED for line in between):
            position -= 1
            first = starts[position]
        else:
            break
    exception = lines[end].strip() if end < len(lines) else ''
    body = '\n'.join(lines[first:end + 1]).rstrip() + '\n'
    if len(body.encode('utf-8')) > HUB_TRACEBACK:
        body = body.encode('utf-8')[-HUB_TRACEBACK:].decode('utf-8', errors='ignore')
    match = EXCEPTION_LINE.match(exception)
    result = {'traceback': body}
    if match:
        result['type'] = match.group(1)
        result['message'] = (match.group(2) or '')[:HUB_MESSAGE]
    elif exception:
        result['message'] = exception[:HUB_MESSAGE]
    return result


def job_event(folder, log_limit=JOB_LOG_TAIL):
    """Report Hub event of one job; None for cancelled, unfinished or unreadable jobs."""
    try:
        job = json.loads((Path(folder) / 'job.json').read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return None
    if not isinstance(job, dict) or job.get('cancelled'):
        return None
    status = str(job.get('status'))
    if status not in {'done', 'error', 'failed'}:
        return None
    moment = next((job[key] for key in ('finished', 'started', 'created')
                   if isinstance(job.get(key), (int, float)) and not isinstance(job.get(key), bool)), None)
    if moment is None:
        try:
            moment = (Path(folder) / 'job.json').stat().st_mtime
        except OSError:
            return None
    build = job.get('app_build')
    event = {'id': f'job:{job.get("id") or Path(folder).name}', 'time_utc': utc(moment),
             'status': 'succeeded' if status == 'done' else 'failed',
             'operation': job.get('mode'), 'build': build if type(build) is int else None}
    if event['operation'] is None:
        del event['operation']
    if status == 'done':
        return event
    user_message = str(job.get('error') or '')[:HUB_MESSAGE]
    failure = None
    try:
        failure = last_traceback(tail(Path(folder) / 'run.log', log_limit).decode('utf-8', errors='replace'))
    except OSError:
        pass
    if failure is None:
        failure = {}
    if not (failure.get('type') or failure.get('message')):
        failure['message'] = user_message or 'Задание завершилось ошибкой'
    event['error'] = failure
    if user_message:
        event['user_message'] = user_message
    plan = job['device_plan'] if isinstance(job.get('device_plan'), dict) else {}
    attributes = {'engine': job.get('engine'), 'device': plan.get('selected') or job.get('diarization_device'),
                  'mode': job.get('mode'), 'task': job.get('task')}
    attributes = {key: value for key, value in attributes.items() if isinstance(value, (str, int, float, bool))}
    if attributes:
        event['attributes'] = attributes
    return event


def backend_events(path):
    """Unhandled backend (HTTP handler) errors recorded by the app as JSON lines."""
    events = []
    try:
        lines = tail(path, EVENTS_TAIL).decode('utf-8', errors='replace').splitlines()
    except OSError:
        return events
    for line in lines:
        try:
            item = json.loads(line)
        except ValueError:
            continue
        if not isinstance(item, dict) or not isinstance(item.get('time'), (int, float)):
            continue
        trace = str(item.get('traceback') or '')[-HUB_TRACEBACK:]
        error = {key: str(item[key])[:HUB_MESSAGE] for key in ('type', 'message') if item.get(key)}
        if not error:
            continue
        if trace:
            error['traceback'] = trace
        digest = hashlib.sha256((trace or error.get('type', '') + error.get('message', '')).encode('utf-8')).hexdigest()[:16]
        build = item.get('build')
        events.append({'id': f'http:{utc(item["time"])}:{digest}', 'time_utc': utc(item['time']),
                       'status': 'failed', 'operation': 'http', 'build': build if type(build) is int else None,
                       'error': error})
    return events


def envelope(*, description, created, version, build_number, here, source):
    value = {'format': HUB_FORMAT, 'app': HUB_APP, 'version': version, 'build': build_number, 'kind': 'bug',
             'description': description, 'created_utc': created.strftime('%Y-%m-%dT%H:%M:%SZ'),
             'platform': {'os': platform.platform(), 'arch': platform.machine(),
                          'runtime': 'Python ' + sys.version.split()[0]}}
    identifier = installation_id(here)
    if identifier:
        value['installation_id'] = identifier
    if source:
        value['source'] = source
    return value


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

    def lines(self, name, rows):
        self.archive.writestr(name, ''.join(json.dumps(row, ensure_ascii=False) + '\n' for row in rows))
        self.included.append(name)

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


def build(*, description, value, here, version, build_number, sources=None, destination=None, clock=time.time,
          source=None):
    """Write the report zip and return {path, included, skipped}.

    `sources` maps a section name to a zero-argument callable returning JSON data
    (diagnostics, components, storage...). Each is isolated from the others.
    `source` is the Report Hub {repo, ref, commit} of the running code, if known.
    """
    if not isinstance(description, str) or not description.strip():
        raise ValueError('Опишите проблему, вопрос или идею')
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
            # Report Hub bundle format v1: the hub reads only this folder.
            bundle.section('report-hub/envelope.json', lambda: envelope(
                description=description, created=created, version=version, build_number=build_number,
                here=here, source=source))
            try:
                rows = [event for event in map(job_event, job_folders) if event]
                for log_folder in log_folders:
                    rows += backend_events(log_folder / BACKEND_ERRORS)
                bundle.lines('report-hub/events.jsonl', rows)
            except Exception as exc:  # noqa: BLE001 - the legacy part of the report must survive
                bundle.skipped.append({'file': 'report-hub/events.jsonl', 'reason': type(exc).__name__,
                                       'message': str(exc)[:500]})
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
