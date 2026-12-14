"""The user's own notes and bookmarks attached to fragments of a transcript.

Each transcript version folder keeps the notes made in it in ``fragment-notes.json``,
apart from the transcript, the model response and the generated notes. Reading joins the
files of every version of the same source, so a note stays visible after a new version
appears. A note keeps the source replies, their real times and the quote; whether the
quote is still in the shown transcript is computed on reading and never written back.
"""

import hashlib
import json
import math
import shutil
import threading
import time
import uuid
from pathlib import Path

from .action_history import record
from .atomic_file import read_text
from .editor import EditConflict
from .jobs import read_json, write_json
from .projects import source_key

FILE = 'fragment-notes.json'
LOCK = threading.RLock()
MAX_TEXT = 20_000
MAX_QUOTE = 20_000
MAX_REPLIES = 200
MAX_NOTES = 5_000
EVENTS = {'create': 'fragment_note_created', 'edit': 'fragment_note_changed', 'delete': 'fragment_note_deleted'}


class DamagedNotes(ValueError):
    pass


def _number(value):
    return type(value) in (int, float) and math.isfinite(value)


def _valid(note):
    if not isinstance(note, dict) or not all(isinstance(note.get(key), str) for key in ('id', 'transcript', 'quote', 'text')):
        return False
    replies = note.get('replies')
    return (bool(note['id']) and _number(note.get('time')) and note['time'] >= 0
            and _number(note.get('created')) and isinstance(replies, list) and bool(replies)
            and all(isinstance(row, dict) and isinstance(row.get('id'), str)
                    and _number(row.get('start')) and _number(row.get('end')) for row in replies))


def _load(folder):
    """Notes of one version; a file that cannot be understood is reported, never replaced."""
    path = folder / FILE
    if path.is_symlink():
        raise DamagedNotes('Файл заметок должен быть обычным файлом')
    try:
        value = json.loads(read_text(path))
    except FileNotFoundError:
        return []
    except ValueError:
        value = None
    if (not isinstance(value, dict) or value.get('version') != 1 or not isinstance(value.get('notes'), list)
            or not all(_valid(note) for note in value['notes'])):
        raise DamagedNotes('Файл заметок этой версии повреждён. Он сохранён без изменений; '
                           'новые заметки в этой версии недоступны.')
    return value['notes']


def _save(folder, notes):
    write_json(folder / FILE, {'version': 1, 'notes': notes})


def _version(root, name):
    output = (Path(root) / 'output').resolve()
    if not isinstance(name, str) or not name or name.startswith('.') or Path(name).name != name:
        raise ValueError('Неизвестная папка')
    folder = output / name
    if folder.is_symlink() or folder.resolve().parent != output:
        raise ValueError('Неизвестная папка')
    manifest = read_json(folder / 'manifest.json', {})
    if not isinstance(manifest, dict) or not source_key(root, manifest.get('video')):
        raise ValueError('Запись не найдена')
    return folder, source_key(root, manifest['video'])


def _siblings(root, folder, key, pattern):
    """Other versions of the same source which contain `pattern`."""
    found = []
    for path in sorted(folder.parent.glob('*/' + pattern)):
        other = path.parent
        if other == folder or other.is_symlink():
            continue
        manifest = read_json(other / 'manifest.json', {})
        if isinstance(manifest, dict) and source_key(root, manifest.get('video')) == key:
            found.append(other)
    return found


def _collect(root, folder, key):
    """Notes by the folder that stores them, and folders whose file is damaged."""
    stored, damaged, seen = {}, [], set()
    for item in [folder, *_siblings(root, folder, key, FILE)]:
        try:
            notes = _load(item)
        except DamagedNotes:
            damaged.append(item.name)
            continue
        # A hand-over interrupted between its two writes leaves the same note twice.
        stored[item] = [note for note in notes if note['id'] not in seen]
        seen.update(note['id'] for note in notes)
    return stored, damaged


def _revision(stored):
    rows = sorted((note for notes in stored.values() for note in notes), key=lambda note: note['id'])
    return hashlib.sha256(json.dumps(rows, ensure_ascii=False, sort_keys=True).encode()).hexdigest()


def _transcript(folder):
    """Replies shown for this version with the ids the interface uses; None until recognition is complete."""
    from .speech import editable_result, subtitle_result
    try:
        original = subtitle_result(folder)
    except ValueError:
        return None
    if original.get('status') != 'done':
        return None
    rows = editable_result(folder, original)['segments']
    return [{**row, 'id': row.get('id', f's{index}')} for index, row in enumerate(rows, 1)]


def _plain(text):
    return ' '.join(text.split())


def _at_time(rows, value):
    """The reply which started last at or before this moment."""
    started = [row for row in rows if 0 <= row['start'] <= value]
    return max(started, key=lambda row: row['start']) if started else None


def locate(note, rows, shown):
    """Where the note points in the shown transcript, without changing the note.

    The quote is looked for only in its own place: the reply at the note's time, the
    replies inside the real time span of the sources, and the parts split from them.
    The same words elsewhere in the recording do not count. Ids alone prove nothing:
    without transcript.json they are positions and shift after a split. An unknown
    end (-1) adds no span.
    """
    quote, last = _plain(note['quote']), note['replies'][-1]
    first = _at_time(rows, note['time'])
    split = tuple(row['id'] + '-split-' for row in note['replies']) if note['transcript'] == shown else ()
    window = [row for row in rows if row is first or note['time'] <= row['start'] <= last['start']
              or note['time'] <= row['start'] < last['end'] or row['id'].startswith(split)]
    found = bool(quote) and quote in _plain(' '.join(row['text'] for row in window))
    return {'outdated': not found, 'reply': first['id'] if first else None}


def _view(root, folder, key):
    stored, damaged = _collect(root, folder, key)
    rows = _transcript(folder)
    notes = [{**note, **(locate(note, rows, folder.name) if rows is not None
                         else {'outdated': False, 'reply': None})}
             for items in stored.values() for note in items]
    return {'folder': folder.name, 'revision': _revision(stored), 'ready': rows is not None,
            'damaged': damaged, 'notes': sorted(notes, key=lambda note: (note['time'], note['created']))}


def state(root, name):
    folder, key = _version(root, name)
    return _view(root, folder, key)


def _text(value):
    if not isinstance(value, str) or len(value) > MAX_TEXT:
        raise ValueError(f'Текст заметки — до {MAX_TEXT} символов')
    return value.strip()


def _new(folder, value):
    """Build a note from the stored transcript: the request only names replies and the selected text."""
    rows, parts = _transcript(folder), value.get('replies')
    if rows is None:
        raise ValueError('Заметки доступны после завершения распознавания')
    if (not isinstance(parts, list) or not 0 < len(parts) <= MAX_REPLIES
            or not all(isinstance(part, dict) and isinstance(part.get('id'), str)
                       and isinstance(part.get('quote'), str) and part['quote'].strip() for part in parts)):
        raise ValueError('Выделите текст расшифровки')
    positions = {row['id']: index for index, row in enumerate(rows)}
    first = positions.get(parts[0]['id'])
    chosen = rows[first:first + len(parts)] if first is not None else []
    if ([row['id'] for row in chosen] != [part['id'] for part in parts]
            or any(_plain(part['quote']) not in _plain(row['text']) for part, row in zip(parts, chosen))):
        raise ValueError('Реплика изменилась. Закройте окно и выделите текст ещё раз.')
    quote = '\n'.join(part['quote'].strip() for part in parts)
    if len(quote) > MAX_QUOTE:
        raise ValueError(f'Выделите фрагмент короче — до {MAX_QUOTE} символов')
    now = time.time()
    return {'id': uuid.uuid4().hex, 'transcript': folder.name,
            'replies': [{key: row[key] for key in ('id', 'start', 'end')} for row in chosen],
            'time': chosen[0]['start'], 'quote': quote, 'text': _text(value.get('text', '')),
            'created': now, 'updated': now}


def change(root, value):
    """Apply one action under the revision of all notes of the recording; returns the new state."""
    if not isinstance(value, dict):
        raise TypeError('Ожидается действие с заметкой')
    action = value.get('action')
    if not isinstance(action, str) or action not in EVENTS:
        raise ValueError('Неизвестное действие с заметкой')
    with LOCK:
        folder, key = _version(root, value.get('folder'))
        stored, _ = _collect(root, folder, key)
        if value.get('revision') != _revision(stored):
            raise EditConflict('Заметки изменились в другом окне.')
        if action == 'create':
            target = folder
            notes = _load(folder)
            if sum(len(items) for items in stored.values()) >= MAX_NOTES:
                raise ValueError(f'В записи — до {MAX_NOTES} заметок')
            notes = [*notes, _new(folder, value)]
        else:
            target = next((item for item, rows in stored.items()
                           if any(note['id'] == value.get('id') for note in rows)), None)
            if target is None:
                raise ValueError('Заметка не найдена')
            notes = _load(target)
            if action == 'edit':
                text = _text(value.get('text'))
                notes = [{**note, 'text': text, 'updated': time.time()} if note['id'] == value['id'] else note
                         for note in notes]
            else:
                notes = [note for note in notes if note['id'] != value['id']]
        _save(target, notes)
        record(EVENTS[action], folder=target, stage='fragment-notes', status='done')
        return _view(root, folder, key)


def hand_over(root, folder):
    """Before a version is deleted, move its notes to another version of the same recording.

    Returns the receiving folder name, or None when there is nothing to move or no other
    version is left. The notes keep the name of the transcript they were made in.
    """
    with LOCK:
        folder, key = _version(root, folder.name)
        path = folder / FILE
        if not path.is_file():
            return None
        others = [item for item in _siblings(root, folder, key, 'manifest.json')
                  if (item / 'speech.json').is_file() or (item / 'transcript.json').is_file()]
        if not others:
            return None
        # A transcript outlives the internal snapshots made for a generated material.
        others.sort(key=lambda item: ((item / 'construction-job.json').is_file(), item.name))
        try:
            notes = _load(folder)
        except DamagedNotes:
            # Unreadable for us is still the user's file: keep its bytes beside the remaining version.
            shutil.copy2(path, others[0] / f'fragment-notes.damaged-{folder.name}.json')
            return others[0].name
        for target in others:
            try:
                present = _load(target)
            except DamagedNotes:
                continue
            known = {note['id'] for note in present}
            _save(target, [*present, *(note for note in notes if note['id'] not in known)])
            path.unlink()
            record('fragment_notes_moved', folder=target, stage='fragment-notes', status='done')
            return target.name
        raise ValueError('Заметки этой версии некуда перенести: файлы заметок других версий повреждены')
