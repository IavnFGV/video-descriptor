"""Genuine per-word times of a recording, read from words.json without changing any artifact."""
import math
from pathlib import Path

from .jobs import read_json

# These engines always store words; they predate, or do not write, speech.json `timing`.
WORD_ENGINES = {'gemini', 'gemini-diarization-xpu', 'whisper', 'whisper-diarization', 'whisper-diarization-xpu'}


def has_word_times(result):
    """words.json also holds whole replies for segment timing, so the file alone proves nothing."""
    if result.get('status') != 'done':
        return False
    timing = result.get('timing')
    return timing == 'word' if timing is not None else result.get('engine') in WORD_ENGINES


def source(root, folder):
    """The words.json behind a transcript, or None.

    Versions with participants, translation or notes keep the replies but not words.json;
    `version_of` leads to the recognition of the same video they were made from.
    """
    output = (Path(root) / 'output').resolve()
    folder = Path(folder).resolve()
    video = read_json(folder / 'manifest.json', {}).get('video')
    seen = set()
    while folder.parent == output and folder not in seen:
        seen.add(folder)
        path = folder / 'words.json'
        if path.is_file():
            return path if has_word_times(read_json(folder / 'speech.json', {})) else None
        manifest = read_json(folder / 'manifest.json', {})
        name = manifest.get('version_of')
        if not video or manifest.get('video') != video or not isinstance(name, str) or Path(name).name != name:
            return None
        folder = (output / name).resolve()
        if read_json(folder / 'manifest.json', {}).get('video') != video:
            return None
    return None


def token(root, folder):
    """Identity of the available word times for the page snapshot; None keeps the feature off."""
    path = source(root, folder)
    if path is None:
        return None
    stat = path.stat()
    return f'{path.parent.name}:{stat.st_mtime_ns}:{stat.st_size}'


def words(root, name):
    """`[start, end, text]` rows ordered by start; a word without a valid time is left out, never repaired."""
    if not name or Path(name).name != name:
        raise ValueError('Неизвестная папка')
    path = source(root, Path(root) / 'output' / name)
    rows = []
    for item in read_json(path, []) if path else []:
        start, end, text = item.get('start'), item.get('end'), item.get('text')
        if (type(start) in (int, float) and type(end) in (int, float) and math.isfinite(start)
                and math.isfinite(end) and 0 <= start <= end and isinstance(text, str) and text.strip()):
            rows.append([start, end, text.strip()])
    rows.sort(key=lambda row: row[0])
    return {'words': rows}
