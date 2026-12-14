"""A project as one lecture: the stored transcripts of its parts on a common timeline.

Nothing here writes. Parts keep their own transcripts, timecodes, versions and edits; the
offset of a part (the real durations of the files before it) exists only in the returned view.
A duration comes from the media file itself. When one is unknown, the offsets of all later
parts are unknown too (`offset` is None) and their replies keep the time of their own part.
`end` == -1 stays -1: an offset never turns a missing end into a time.
"""
import math
import os
import re
from pathlib import Path

from .ai_export import clock, format_for_ai
from .docx_export import filename
from .jobs import read_json, video_url
from .media import probe
from .projects import source_key
from .projects import state as projects_state
from .speech import editable_result, subtitle_result
from .subtitles import plain_transcript, subrip, webvtt

# Names given by the diarizer, not by the user: the same one in two parts is not the same person.
AUTOMATIC_NAME = re.compile(r'(?:участник|speaker)[\s_-]*\d+', re.IGNORECASE)
RESULT_FIELDS = ('folder', 'segments', 'translations', 'speaker_names', 'speaker_options', 'hidden_speakers',
                 'edit_revision', 'has_translation', 'unresolved')
STATUS = {'deleted': 'запись удалена из списка записей', 'queued': 'запись ждёт обработки в очереди',
          'running': 'запись обрабатывается', 'error': 'обработка закончилась ошибкой',
          'unprocessed': 'запись ещё не обработана'}

_durations = {}


def _number(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


def media_duration(path):
    """Length of the media file in seconds, or None when the file or its length is unavailable."""
    try:
        stat = os.stat(path)
        key = (str(path), stat.st_size, stat.st_mtime_ns)
        if key not in _durations:
            value = float(probe(Path(path))['format']['duration'])
            if not math.isfinite(value) or value <= 0:
                return None
            _durations[key] = value
        return _durations[key]
    except Exception:  # noqa: BLE001 — every decoder failure means the same: the length is unknown.
        return None


def with_offsets(parts):
    """Add `index` and `offset`; an unknown duration makes every later offset unknown."""
    result, offset = [], 0.0
    for index, part in enumerate(parts, 1):
        result.append({**part, 'index': index, 'offset': offset})
        duration = part.get('duration')
        offset = offset + duration if offset is not None and _number(duration) and duration > 0 else None
    return result


def total_duration(parts):
    """Length of the whole lecture, only when every part's length is known."""
    values = [part.get('duration') for part in parts]
    return sum(values) if values and all(_number(value) and value > 0 for value in values) else None


def shifted(segments, offset):
    """Copies of the replies on the common timeline; a missing end stays -1."""
    return [{**row, 'start': row['start'] + offset,
             'end': row['end'] + offset if _number(row.get('end')) and row['end'] >= 0 else -1}
            for row in segments]


def speaker_labels(result, index):
    """Participant id → name in the lecture. Only a name typed by the user joins parts."""
    names = result.get('speaker_names') or {}
    labels = {}
    for speaker in {row.get('speaker') for row in result['segments']} | set(names):
        if not speaker or speaker == 'unknown':
            continue
        name = ' '.join(str(names.get(speaker) or '').split())
        given = name and name != speaker and not AUTOMATIC_NAME.fullmatch(name)
        labels[speaker] = name if given else f'{name or speaker} (часть {index})'
    return labels


def _versions(root, keys):
    """Stored results of the given sources: {source: [version]}, newest first."""
    output = Path(root) / 'output'
    jobs = {}
    for path in (output / 'jobs').glob('*/job.json'):
        job = read_json(path, {})
        if isinstance(job, dict) and job.get('status') != 'deleted' and isinstance(job.get('folder'), str):
            jobs[job['folder']] = job
    found = {key: [] for key in keys}
    for path in output.glob('*/manifest.json'):
        manifest = read_json(path, {})
        key = source_key(root, manifest.get('video')) if isinstance(manifest, dict) else ''
        if key not in found:
            continue
        folder, job = path.parent, jobs.get(path.parent.name, {})
        created = job.get('created')
        found[key].append({
            'folder': folder.name, 'created': created if _number(created) else path.stat().st_mtime,
            'source': manifest.get('version_of'),
            # The same rule as recording.variants: results made for notes are not transcript versions.
            'internal': job.get('mode') == 'notes' or job.get('task') == 'notes' or (folder / 'construction-job.json').is_file(),
            'fragment': bool(manifest.get('start')) or manifest.get('duration') is not None})
    for items in found.values():
        items.sort(key=lambda item: item['created'], reverse=True)
    return found


def _ordered(versions, opened):
    """The version the recording page opens comes first, then the other transcripts, newest first."""
    visible = [item for item in versions if not item['internal']]
    current = next((item for item in versions if item['folder'] == opened), None)
    if current and current['internal']:
        current = next((item for item in visible if item['folder'] == current['source']), None) or (visible or [current])[0]
    return ([current] if current else []) + [item for item in visible if item is not current]


def _transcript(root, versions, opened):
    for version in _ordered(versions, opened):
        folder = Path(root) / 'output' / version['folder']
        try:
            stored = subtitle_result(folder)
            if stored.get('status') == 'done':
                return version, editable_result(folder, stored)
        except (ValueError, KeyError, TypeError, OSError):
            continue
    return None, None


def _part(root, item, versions):
    video = item['video']
    present = Path(video).is_file()
    duration = media_duration(video) if present else None
    version, result = _transcript(root, versions, item.get('folder', ''))
    status = item.get('status') if item['available'] else 'deleted'
    part = {'video': video, 'job': item.get('job', ''), 'name': item['name'], 'filename': item['filename'], 'url': item.get('url'),
            'video_url': video_url(Path(root), video) if present else None, 'duration': duration,
            'ready': result is not None, 'result': result}
    notes = []
    if result is None:
        notes.append('Расшифровки нет: ' + STATUS.get(status, STATUS['unprocessed']) + '.')
    else:
        if status in {'queued', 'running'}:
            notes.append('Идёт новая обработка записи; показана готовая расшифровка.')
        if version['fragment']:
            notes.append('Расшифрован только фрагмент записи.')
        if not result['segments']:
            notes.append('В расшифровке нет реплик.')
        if result['unresolved']:
            notes.append(f'Участков без таймкодов: {len(result["unresolved"])}. Их можно заполнить в самой записи.')
    if duration is None:
        notes.append('Длительность части неизвестна: ' + ('её не удалось прочитать из файла.' if present else 'файл записи не найден.'))
    return {**part, 'notes': notes}


def load(root, ident):
    """The project's parts in order with offsets, transcripts, participant labels and notes."""
    root = Path(root)
    project = next((item for item in projects_state(root)['projects'] if item['id'] == ident), None)
    if project is None:
        raise ValueError('Проект не найден')
    versions = _versions(root, {item['video'] for item in project['parts']})
    parts = with_offsets([_part(root, item, versions[item['video']]) for item in project['parts']])
    for part in parts:
        part['labels'] = speaker_labels(part['result'], part['index']) if part['ready'] else {}
        if part['offset'] is None:
            part['notes'].append('Общее время неизвестно: нет длительности одной из предыдущих частей. '
                                 'Время реплик — от начала этой части.')
    return {'id': project['id'], 'title': project['title'], 'duration': total_duration(parts), 'parts': parts}


def skipped_cues(lecture):
    """Replies that SRT/VTT cannot hold: without a real end, or without a place on the common timeline."""
    without_end = unplaced = 0
    for part in lecture['parts']:
        for row in part['result']['segments'] if part['ready'] else []:
            if not row['text'].strip():
                continue
            if not row['end'] > row['start']:
                without_end += 1
            elif part['offset'] is None:
                unplaced += 1
    return {'without_end': without_end, 'unplaced': unplaced}


def view(root, ident):
    """The lecture for the project page: replies keep their stored part time, offsets are separate."""
    lecture = load(root, ident)
    return {**lecture, 'skipped': skipped_cues(lecture),
            'parts': [{**part, 'result': {key: part['result'].get(key) for key in RESULT_FIELDS} if part['ready'] else None}
                      for part in lecture['parts']]}


def _rows(part):
    """Replies of one part for export: common time when it is known, and participants by their lecture names."""
    return [{**row, 'speaker': part['labels'].get(row.get('speaker'), 'unknown')}
            for row in shifted(part['result']['segments'], part['offset'] or 0)] if part['ready'] else []


def _heading(part, count):
    place = f' (с {clock(part["offset"])})' if part['offset'] is not None else ' (время от начала части)'
    return f'Часть {part["index"]} из {count}. {part["name"]}{place}'


def _language(root, parts):
    """Language of the lecture when every transcribed part has the same known one."""
    values = {read_json(Path(root) / 'output' / part['result']['folder'] / 'speech.json', {}).get('language')
              or (read_json(Path(root) / 'output/jobs' / part['job'] / 'job.json', {}).get('language') if part['job'] else '')
              for part in parts if part['ready']}
    return values.pop() if len(values) == 1 else ''


def _plain(lecture):
    count = len(lecture['parts'])
    blocks = [lecture['title']]
    for part in lecture['parts']:
        blocks.append('\n'.join([f'=== {_heading(part, count)} ===', *(f'[{note}]' for note in part['notes'])]))
        if part['ready'] and part['result']['segments']:
            blocks.append(plain_transcript({'segments': _rows(part)}))
    return '\n\n'.join(blocks) + '\n'


def _cues(lecture):
    """One track on the common timeline; cue ids stay unique because they carry the part number."""
    return {'segments': [{**row, 'id': f'p{part["index"]}-{row.get("id", f"s{number}")}'}
                         for part in lecture['parts'] if part['offset'] is not None
                         for number, row in enumerate(_rows(part), 1)]}


def _vtt(lecture):
    skipped = skipped_cues(lecture)
    notes = [f'Часть {part["index"]}: {part["notes"][0]}' for part in lecture['parts'] if not part['ready']]
    if skipped['without_end']:
        notes.append(f'Реплик без времени конца, не вошедших в субтитры: {skipped["without_end"]}.')
    if skipped['unplaced']:
        notes.append(f'Реплик с неизвестным общим временем, не вошедших в субтитры: {skipped["unplaced"]}.')
    body = webvtt(_cues(lecture))
    return body.replace('WEBVTT\n', 'WEBVTT\n\nNOTE\n' + '\n'.join(notes) + '\n', 1) if notes else body


def export(root, ident, kind):
    """(text, file name, MIME type) of the whole lecture as txt, srt, vtt or md (text for a large model)."""
    if kind not in {'txt', 'srt', 'vtt', 'md'}:
        raise ValueError('Выберите формат TXT, SRT, VTT или MD')
    lecture = load(root, ident)
    if kind == 'txt':
        text, mime = _plain(lecture), 'text/plain'
    elif kind == 'srt':
        text, mime = subrip(_cues(lecture)), 'application/x-subrip'
    elif kind == 'vtt':
        text, mime = _vtt(lecture), 'text/vtt'
    else:
        count = len(lecture['parts'])
        sections = [(_heading(part, count), part['notes'], _rows(part)) for part in lecture['parts']]
        text, mime = format_for_ai(title=lecture['title'], duration=lecture['duration'], sections=sections,
                                   language=_language(root, lecture['parts']) or ''), 'text/markdown'
    return text, filename(lecture['title']).removesuffix('.docx') + '.' + kind, mime
