"""Transcript text for pasting into a large language model (Claude, ChatGPT, ...).

`format_for_ai` is a pure function over replies and metadata: the single source of the
format for «Скопировать для ИИ» and «Скачать для ИИ (.md)». It knows nothing about files,
so a project (`lecture.py`) is exported by the same call with one section per part.
`recording_metadata` reads the title, duration and language of one recording folder.

Only the original text is exported; translations are never mixed in. Participant names
come from the result's `speaker_names` (renames), replies come from the edited result
(manual edits). A reply without a real end (`end` == -1) only contributes its start.
"""
import json
import math
from pathlib import Path

# A paragraph of one participant is closed when it covers this many seconds from its start
# (so a lecture or a recording without diarization still gets a timecode every minute),
# grows past this many characters, or follows a silence of at least PAUSE seconds.
# The pause is measured only when the previous reply has a real end.
MAX_PARAGRAPH_SECONDS = 60
MAX_PARAGRAPH_CHARS = 1500
PAUSE_SECONDS = 10

EXPLANATION = (
    'Это автоматическая расшифровка записи. В ней возможны ошибки распознавания и неверно '
    'определённые участники. Восстанавливай смысл по контексту, неразборчивые места помечай '
    'как [неразборчиво], не выдумывай.\n\n'
    'Формат: `[ЧЧ:ММ:СС] Участник: текст`. Таймкод стоит в начале абзаца; подряд идущие '
    'реплики одного участника объединены в один абзац.')

SECTIONS_EXPLANATION = (
    'Запись состоит из нескольких файлов, каждый — отдельная «Часть». Время общее для всей лекции, '
    'если в заголовке части не сказано другое. Участники с пометкой «(часть N)» в разных частях '
    'могут быть одним и тем же человеком.')

LANGUAGES = {'ru': 'русский', 'en': 'английский', 'de': 'немецкий', 'fr': 'французский',
             'es': 'испанский', 'it': 'итальянский', 'uk': 'украинский', 'pl': 'польский',
             'zh': 'китайский', 'ja': 'японский'}


def clock(seconds):
    seconds = max(0, int(seconds))
    return f'{seconds // 3600:02}:{seconds // 60 % 60:02}:{seconds % 60:02}'


def _duration(seconds):
    seconds = int(seconds)
    return f'{seconds // 3600}:{seconds // 60 % 60:02}:{seconds % 60:02}'


def _number(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


def _label(row, names):
    speaker = row.get('speaker') or ''
    if speaker == 'unknown':
        return ''
    return names.get(speaker) or speaker


def paragraphs(replies, speaker_names=None):
    """Join consecutive replies of one participant into [(start, label, text)]."""
    names = speaker_names or {}
    result = []
    current = None
    for row in replies:
        text = ' '.join(str(row.get('text') or '').split())
        if not text or not _number(row.get('start')):
            continue
        label, start = _label(row, names), row['start']
        end = row.get('end')
        if current and current['label'] == label:
            gap = start - current['end'] if current['end'] is not None else 0
            if (start - current['start'] < MAX_PARAGRAPH_SECONDS
                    and current['length'] + 1 + len(text) <= MAX_PARAGRAPH_CHARS
                    and gap < PAUSE_SECONDS):
                current['parts'].append(text)
                current['length'] += 1 + len(text)
                current['end'] = end if _number(end) and end >= 0 else None
                continue
        current = {'start': start, 'label': label, 'parts': [text], 'length': len(text),
                   'end': end if _number(end) and end >= 0 else None}
        result.append(current)
    return [(item['start'], item['label'], ' '.join(item['parts'])) for item in result]


def format_for_ai(replies=(), *, title='', duration=None, language='', speaker_names=None, sections=None):
    """Markdown for a model: header, explanation and compact replies.

    `sections` [(heading, notes, replies)] replaces `replies` for a recording made of several parts:
    paragraphs never cross a part, and the notes of a part (no transcript, unknown time) stay visible.
    """
    names = speaker_names or {}
    groups = [(heading, notes, paragraphs(rows, names)) for heading, notes, rows in sections or [('', (), replies)]]
    blocks = [block for _, _, items in groups for block in items]
    lines = [f'# Расшифровка: {title.strip()}' if title and title.strip() else '# Расшифровка']
    facts = []
    if _number(duration) and duration > 0:
        facts.append(f'- Длительность: {_duration(duration)}')
    if language and language != 'auto':
        facts.append(f'- Язык: {LANGUAGES.get(language, language)}')
    participants = []
    for _, label, _ in blocks:
        if label and label not in participants:
            participants.append(label)
    if participants:
        raw = {value: key for key, value in names.items() if value}
        facts.append('- Участники: ' + ', '.join(
            f'{label} ({raw[label]})' if label in raw and raw[label] != label else label
            for label in participants))
    if facts:
        lines += ['', *facts]
    lines += ['', EXPLANATION, *(['', SECTIONS_EXPLANATION] if sections else []), '', '## Реплики', '']
    for heading, notes, items in groups:
        if heading:
            lines += [f'### {heading}', '', *(f'_{note}_' for note in notes), *([''] if notes else [])]
        lines += [f'[{clock(start)}]' + (f' {label}:' if label else '') + f' {text}'
                  for start, label, text in items]
        if heading and items:
            lines.append('')
    return '\n'.join(lines).rstrip() + '\n'


def recording_metadata(folder):
    """Title, duration and language of one recording folder; unknown values stay empty."""
    from .library import lecture_info

    folder = Path(folder)
    speech = _read(folder / 'speech.json')
    title = ''
    try:
        info = lecture_info(folder)
        title = info['title'] or speech.get('title') or info['filename']
    except (OSError, ValueError, KeyError):
        title = speech.get('title') or ''
    language = speech.get('language') or ''
    if not language:
        for path in (folder.parent / 'jobs').glob('*/job.json'):
            job = _read(path)
            if job.get('folder') == folder.name and job.get('language'):
                language = job['language']
                break
    return {'title': title, 'duration': speech.get('duration'), 'language': language}


def _read(path):
    try:
        value = json.loads(Path(path).read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return {}
    return value if isinstance(value, dict) else {}
