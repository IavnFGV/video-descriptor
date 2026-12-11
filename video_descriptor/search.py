"""Read-only search of the latest usable transcript for each source recording."""

import os
import threading
from pathlib import Path
from stat import FILE_ATTRIBUTE_REPARSE_POINT

from .jobs import read_json
from .projects import _plain_title, source_key

MAX_QUERY = 200
PER_RECORDING = 3
MAX_RESULTS = 50
CONTEXT = 55
TRANSCRIPT_FILES = ('speech.json', 'transcript.json', 'transcript-edits.json')
VERSION_FILES = {*TRANSCRIPT_FILES, 'manifest.json', 'construction-job.json'}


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


class TranscriptSearch:
    """Cache parsed metadata and folded text by file signature, scoped to one workspace."""

    def __init__(self):
        self._lock = threading.Lock()
        self._cache = {}

    def search(self, root, query):
        query = query.strip()
        if not query or len(query) > MAX_QUERY:
            return {'results': [], 'truncated': False}
        root = Path(root).resolve()
        output, data_root = root / 'output', (root / 'data').resolve()
        needle = _fold(query)
        with self._lock:
            current, resolved = {}, {}

            def cached(path, signature, load):
                previous = self._cache.get(path)
                item = previous if previous is not None and previous[0] == signature else (signature, load())
                current[path] = item
                return item[1]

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

            results, seen, truncated = [], set(), False
            for _, directory, names, key, video in sorted(candidates, key=lambda row: (-row[0], row[1].name)):
                if key in seen:
                    continue
                signature = tuple(names.get(name) for name in TRANSCRIPT_FILES)
                replies = cached(directory / 'transcript.json', signature,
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
        return {'results': results, 'truncated': truncated}


_search = TranscriptSearch()
transcript_search = _search.search
