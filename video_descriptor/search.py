"""Read-only search of the latest usable transcript for each source recording."""

import json
import logging
import os
import tempfile
import threading
from pathlib import Path
from stat import FILE_ATTRIBUTE_REPARSE_POINT

from .action_history import record
from .jobs import read_json
from .projects import _plain_title, source_key

MAX_QUERY = 200
PER_RECORDING = 3
MAX_RESULTS = 50
CONTEXT = 55
TRANSCRIPT_FILES = ('speech.json', 'transcript.json', 'transcript-edits.json')
VERSION_FILES = {*TRANSCRIPT_FILES, 'manifest.json', 'construction-job.json'}
INDEX_FILE = '.search-index.json'
INDEX_VERSION = 1
WARMUP_START_DELAY = 1.0
WARMUP_STEP_DELAY = 0.02


def _entries(path, *, directories=False, names=None):
    """Use directory metadata (no extra file opens on Windows); ignore links."""
    try:
        with os.scandir(path) as entries:
            for entry in entries:
                try:
                    if names is not None and entry.name not in names:
                        continue
                    check = entry.is_dir if directories else entry.is_file
                    if not check(follow_symlinks=False):
                        continue
                    stat = entry.stat(follow_symlinks=False)
                    if getattr(stat, 'st_file_attributes', 0) & FILE_ATTRIBUTE_REPARSE_POINT:
                        continue
                    yield Path(entry.path), (stat.st_mtime_ns, stat.st_size, stat.st_ctime_ns)
                except OSError:
                    continue
    except OSError:
        return


def _number(value):
    return type(value) in (int, float) and -1e15 < value < 1e15


def _text(value):
    if not isinstance(value, str):
        return ''
    try:
        value.encode('utf-8')
    except UnicodeError:
        return ''
    return value


def _fold(text):
    return text.casefold().replace('ё', 'е')


def _read(path):
    try:
        return read_json(path)
    except RecursionError:
        return None


def _snippet(text, folded, offset, length):
    end = offset + length
    if len(text) != len(folded):
        # Case folding can expand a character (e.g. ß → ss). Map only hits.
        positions = [index for index, char in enumerate(text) for _ in char.casefold()]
        offset, end = positions[offset], positions[end - 1] + 1
    left, right = max(0, offset - CONTEXT), min(len(text), end + CONTEXT)
    prefix = '…' if left else ''
    return {'snippet': prefix + text[left:right] + ('…' if right < len(text) else ''),
            'match_start': offset - left + len(prefix), 'match_end': end - left + len(prefix)}


def _replies(rows):
    replies = []
    for index, row in enumerate(rows, 1):
        if not isinstance(row, dict):
            return None
        text, start, end = _text(row.get('text')), row.get('start'), row.get('end')
        reply_id = _text(row.get('id', f's{index}'))
        if not reply_id or not isinstance(row.get('text'), str) or not (_number(start) and _number(end)):
            return None
        if start >= 0 and text.strip():
            replies.append((reply_id, start, text, _fold(text)))
    return replies


def _transcript(folder, names):
    speech = _read(folder / 'speech.json') if 'speech.json' in names else None
    if 'speech.json' in names and (not isinstance(speech, dict) or speech.get('status') != 'done'):
        return None
    if 'transcript.json' in names:
        rows = _read(folder / 'transcript.json')
    else:
        rows = (speech or {}).get('segments')
    if not isinstance(rows, list):
        return None
    if 'transcript-edits.json' in names:
        edits = _read(folder / 'transcript-edits.json')
        if not isinstance(edits, dict) or not isinstance(edits.get('segments'), list):
            return None
        rows = edits['segments']
    return _replies(rows)


def _stamp(value):
    if not isinstance(value, (list, tuple)) or len(value) != 3:
        return None
    if not all(type(part) is int for part in value):
        return None
    return tuple(value)


def _signature(value):
    if not isinstance(value, (list, tuple)) or len(value) != len(TRANSCRIPT_FILES):
        return None
    result = []
    for part in value:
        if part is None:
            result.append(None)
            continue
        stamp = _stamp(part)
        if stamp is None:
            return None
        result.append(stamp)
    return tuple(result)


def _index_replies(rows):
    replies = []
    for row in rows:
        if not isinstance(row, (list, tuple)) or len(row) != 3:
            return None
        reply_id, start, text = _text(row[0]), row[1], _text(row[2])
        if not reply_id or not _number(start) or start < 0 or not text.strip():
            return None
        replies.append((reply_id, start, text, _fold(text)))
    return replies


def _read_index(root):
    """Load a previous pass; unknown or damaged content is ignored and rebuilt."""
    value = _read(root / 'output' / INDEX_FILE)
    if (not isinstance(value, dict) or value.get('version') != INDEX_VERSION
            or not isinstance(value.get('entries'), dict)):
        return {}, False
    output = root / 'output'
    entries = {}
    for name, item in value['entries'].items():
        if (not isinstance(name, str) or not name or Path(name).name != name
                or name.startswith('.') or not isinstance(item, (list, tuple)) or len(item) != 2):
            continue
        signature = _signature(item[0])
        if signature is None:
            continue
        if item[1] is None:
            entries[output / name / 'transcript.json'] = (signature, None)
            continue
        replies = _index_replies(item[1]) if isinstance(item[1], list) else None
        if replies is None:
            continue
        entries[output / name / 'transcript.json'] = (signature, replies)
    return entries, True


def _index_payload(candidates, cache):
    entries = {}
    for _, directory, names, _, _ in candidates:
        path = directory / 'transcript.json'
        item = cache.get(path)
        signature = tuple(names.get(name) for name in TRANSCRIPT_FILES)
        if item is None or item[0] != signature:
            continue
        entries[directory.name] = [
            [list(stamp) if stamp is not None else None for stamp in item[0]],
            None if item[1] is None else
            [[reply_id, start, text] for reply_id, start, text, _ in item[1]],
        ]
    return entries


def _write_index(output, entries):
    temporary = None
    try:
        with tempfile.NamedTemporaryFile('w', encoding='utf-8', dir=output,
                                         prefix='.search-index-', suffix='.tmp',
                                         delete=False) as stream:
            temporary = Path(stream.name)
            json.dump({'version': INDEX_VERSION, 'entries': entries}, stream,
                      ensure_ascii=False, separators=(',', ':'))
        temporary.replace(output / INDEX_FILE)
    except BaseException:
        if temporary is not None:
            temporary.unlink(missing_ok=True)
        raise


def _event_path(output):
    return os.getenv('VIDEO_DESCRIPTOR_EVENTS') or output / 'application-events.jsonl'


class TranscriptSearch:
    """Cache parsed metadata and folded text by file signature, scoped to one workspace."""

    def __init__(self):
        self._lock = threading.Lock()
        self._cache = {}
        self._warmups = {}

    def _warming(self, root):
        state = self._warmups.get(str(root))
        return bool(state and state['active'])

    def _collect(self, root, cached):
        """Group versions by source and keep only complete full-recording transcripts."""
        output, data_root = root / 'output', (root / 'data').resolve()
        resolved = {}

        def metadata(path, signature):
            def load():
                value = _read(path)
                return value if isinstance(value, dict) else {}
            return cached(path, signature, load)

        def source(path, signature, video):
            def load():
                try:
                    if video not in resolved:
                        resolved[video] = source_key(root, video)
                    key = resolved[video]
                    return key if key and Path(key).is_relative_to(data_root) else ''
                except (OSError, ValueError, RuntimeError):
                    return ''
            return cached(path, signature, load) if (video := _text(video)) else ''

        titles = next((metadata(path, stamp) for path, stamp in _entries(output, names={'lecture-titles.json'})), {})
        jobs, latest_jobs = {}, {}
        for directory, _ in _entries(output / 'jobs', directories=True):
            for path, stamp in _entries(directory, names={'job.json'}):
                job = metadata(path, stamp)
                folder, created = job.get('folder'), job.get('created')
                created = created if _number(created) else 0
                if isinstance(folder, str) and (folder not in jobs or created > jobs[folder][0]):
                    jobs[folder] = (created, job)
                if job.get('status') != 'deleted':
                    key = source(directory, stamp, job.get('video'))
                    if key and (key not in latest_jobs or created > latest_jobs[key][0]):
                        latest_jobs[key] = (created, job)

        candidates = []
        for directory, _ in _entries(output, directories=True):
            if directory.name == 'jobs' or directory.name.startswith('.'):
                continue
            names = {path.name: stamp for path, stamp in _entries(directory, names=VERSION_FILES)}
            if ('manifest.json' not in names or 'construction-job.json' in names
                    or not {'speech.json', 'transcript.json'}.intersection(names)):
                continue
            created, job = jobs.get(directory.name, (0, {}))
            if (job.get('status') in ('deleted', 'queued', 'running') or job.get('cancelled')
                    or job.get('mode') == 'notes' or job.get('task') == 'notes'):
                continue
            stamp = names['manifest.json']
            manifest = metadata(directory / 'manifest.json', stamp)
            if manifest.get('start', 0) != 0 or manifest.get('duration') is not None:
                continue
            key = source(directory, stamp, manifest.get('video'))
            if key:
                candidates.append((created or stamp[0] / 1e9, directory, names, key, manifest['video']))
        return candidates, latest_jobs, titles

    def search(self, root, query):
        query = query.strip()
        if not query or len(query) > MAX_QUERY:
            return {'results': [], 'truncated': False, 'pending': False}
        root = Path(root).resolve()
        needle = _fold(query)
        with self._lock:
            current = {}

            def cached(path, signature, load):
                previous = self._cache.get(path)
                item = previous if previous is not None and previous[0] == signature else (signature, load())
                current[path] = item
                return item[1]

            candidates, latest_jobs, titles = self._collect(root, cached)
            warming = self._warming(root)
            results, seen, truncated, pending = [], set(), False, False
            for _, directory, names, key, video in sorted(candidates, key=lambda row: (-row[0], row[1].name)):
                if key in seen:
                    continue
                signature = tuple(names.get(name) for name in TRANSCRIPT_FILES)
                path = directory / 'transcript.json'
                previous = self._cache.get(path)
                if previous is not None and previous[0] == signature:
                    replies = previous[1]
                    current[path] = previous
                elif warming:
                    # The warmup owns this recording; do not block the request on it.
                    pending = True
                    seen.add(key)
                    continue
                else:
                    replies = cached(path, signature,
                                     lambda directory=directory, names=names: _transcript(directory, names))
                if replies is None:
                    continue
                seen.add(key)
                job = latest_jobs.get(key, (0, {}))[1]
                title = (_text(titles.get(video)) or _text(titles.get(job.get('video', '')))
                         or _plain_title(_text(job.get('title'))) or Path(key).stem)
                count = 0
                for reply_id, start, text, folded in replies:
                    offset = folded.find(needle)
                    if offset < 0:
                        continue
                    if count == PER_RECORDING or len(results) == MAX_RESULTS:
                        truncated = True
                        break
                    results.append({'folder': directory.name, 'title': title, 'reply_id': reply_id,
                                    'start': start, **_snippet(text, folded, offset, len(needle))})
                    count += 1
                if len(results) == MAX_RESULTS and truncated:
                    break
            # Keep still-present transcript entries even when the result limit ended the scan early.
            for _, directory, names, _, _ in candidates:
                path = directory / 'transcript.json'
                previous = self._cache.get(path)
                if path not in current and previous and previous[0] == tuple(names.get(name) for name in TRANSCRIPT_FILES):
                    current[path] = previous
            self._cache = current
        return {'results': results, 'truncated': truncated, 'pending': pending}

    def start_warmup(self, root):
        """Prepare the index in a daemon thread after the backend starts."""
        root = Path(root).resolve()
        key = str(root)
        with self._lock:
            state = self._warmups.get(key)
            if state is not None and (state['active'] or state['done']):
                return False
            state = {'active': True, 'done': False, 'stop': threading.Event()}
            self._warmups[key] = state
            thread = threading.Thread(target=self._warm, args=(root, state, True),
                                      name='transcript-search-warmup', daemon=True)
        thread.start()
        return True

    def stop_warmup(self, root):
        with self._lock:
            state = self._warmups.get(str(Path(root).resolve()))
        if state is not None:
            state['stop'].set()

    def warm(self, root):
        """Fill the cache once; returns the number of recordings re-read."""
        root = Path(root).resolve()
        key = str(root)
        with self._lock:
            state = self._warmups.get(key)
            if state is not None and state['active']:
                return 0
            state = {'active': True, 'done': False, 'stop': threading.Event()}
            self._warmups[key] = state
        return self._warm(root, state, False)

    def _warm(self, root, state, delay=True):
        output = root / 'output'
        read = 0
        try:
            if not output.is_dir():
                return 0
            record('search_warmup', path=_event_path(output), stage='search', status='running')
            entries, valid = _read_index(root)
            with self._lock:
                self._cache.update(entries)
            current = {}

            def cached(path, signature, load):
                previous = self._cache.get(path)
                item = previous if previous is not None and previous[0] == signature else (signature, load())
                current[path] = item
                return item[1]

            with self._lock:
                candidates, _, _ = self._collect(root, cached)
                self._cache.update(current)
            missing = []
            for candidate in candidates:
                _, directory, names, _, _ = candidate
                signature = tuple(names.get(name) for name in TRANSCRIPT_FILES)
                with self._lock:
                    item = self._cache.get(directory / 'transcript.json')
                if item is None or item[0] != signature:
                    missing.append((candidate, signature))
            if missing and delay and state['stop'].wait(WARMUP_START_DELAY):
                return 0
            for candidate, signature in missing:
                _, directory, names, _, _ = candidate
                path = directory / 'transcript.json'
                if state['stop'].is_set():
                    break
                with self._lock:
                    item = self._cache.get(path)
                if item is not None and item[0] == signature:
                    continue
                replies = _transcript(directory, names)
                with self._lock:
                    self._cache[path] = (signature, replies)
                read += 1
                if state['stop'].wait(WARMUP_STEP_DELAY):
                    break
            with self._lock:
                payload = _index_payload(candidates, self._cache)
            loaded = {path.parent.name for path in entries}
            if valid and not read and loaded == set(payload):
                record('search_warmup', path=_event_path(output), stage='search', status='done')
                return read
            _write_index(output, payload)
            record('search_warmup', path=_event_path(output), stage='search', status='done')
        except Exception as exc:  # noqa: BLE001 — a background pass must not stop search.
            logging.getLogger(__name__).warning('Search warmup failed: %s', type(exc).__name__)
            try:
                record('search_warmup', path=_event_path(output), stage='search',
                       status='error', reason=type(exc).__name__)
            except OSError:
                pass
        finally:
            with self._lock:
                state['active'] = False
                state['done'] = True
        return read


_search = TranscriptSearch()
transcript_search = _search.search
start_warmup = _search.start_warmup
stop_warmup = _search.stop_warmup
