import json

from video_descriptor.ai_export import (
    EXPLANATION,
    MAX_PARAGRAPH_CHARS,
    MAX_PARAGRAPH_SECONDS,
    format_for_ai,
    paragraphs,
    recording_metadata,
)
from video_descriptor.subtitles import plain_transcript


def row(start, end, speaker, text):
    return {'start': start, 'end': end, 'speaker': speaker, 'text': text}


NAMES = {'SPEAKER_00': 'Анна', 'SPEAKER_01': 'Борис'}
DIALOGUE = [row(i * 4, i * 4 + 3.5, f'SPEAKER_0{(i // 3) % 2}', f'Реплика номер {i} с обычным текстом.')
            for i in range(40)]


def body(text):
    return text.split('## Реплики\n\n', 1)[1].splitlines()


def test_header_participants_and_explanation():
    text = format_for_ai(DIALOGUE, title='Лекция', duration=3725, language='ru', speaker_names=NAMES)
    assert text.startswith('# Расшифровка: Лекция\n')
    assert '- Длительность: 1:02:05' in text
    assert '- Язык: русский' in text
    assert '- Участники: Анна (SPEAKER_00), Борис (SPEAKER_01)' in text
    assert EXPLANATION in text and 'не выдумывай' in text
    assert body(text)[0].startswith('[00:00:00] Анна: ')


def test_unknown_duration_language_and_title_are_omitted():
    text = format_for_ai([row(1, 2, 'unknown', 'Текст')], duration=None, language='auto')
    assert text.startswith('# Расшифровка\n')
    assert 'Длительность' not in text and 'Язык' not in text and 'Участники' not in text
    assert body(text) == ['[00:00:01] Текст']


def test_consecutive_replies_of_one_speaker_make_one_paragraph_with_first_timecode():
    rows = [row(10, 12, 'A', 'Один.'), row(12, 14, 'A', 'Два.'), row(15, 16, 'B', 'Ответ.'), row(17, 18, 'A', 'Снова.')]
    assert paragraphs(rows) == [(10, 'A', 'Один. Два.'), (15, 'B', 'Ответ.'), (17, 'A', 'Снова.')]


def test_renamed_participant_and_manual_edit_text_are_used():
    rows = [row(0, 1, 'SPEAKER_00', '  Исправленный\n текст  ')]
    text = format_for_ai(rows, speaker_names={'SPEAKER_00': 'Анна Петрова'})
    assert body(text) == ['[00:00:00] Анна Петрова: Исправленный текст']
    assert 'Анна Петрова (SPEAKER_00)' in text


def test_end_minus_one_gets_no_invented_time_and_never_blocks_merging():
    rows = [row(5, -1, 'A', 'Без конца.'), row(8, -1, 'A', 'Тоже.'), row(30, 31, 'A', 'После.')]
    text = format_for_ai(rows)
    assert '-1' not in text
    assert body(text) == ['[00:00:05] A: Без конца. Тоже. После.']


def test_empty_replies_are_skipped():
    assert paragraphs([row(0, 1, 'A', '   '), {'start': 'x', 'text': 'a'}, row(2, 3, 'A', 'Есть.')]) == [(2, 'A', 'Есть.')]


def test_single_speaker_and_no_diarization_split_by_time():
    rows = [row(i * 5, i * 5 + 4, 'unknown', f'Фраза {i}.') for i in range(40)]
    blocks = paragraphs(rows)
    assert len(blocks) == 200 // MAX_PARAGRAPH_SECONDS + 1
    assert all(label == '' for _, label, _ in blocks)
    assert [start for start, _, _ in blocks][:3] == [0, 60, 120]
    assert body(format_for_ai(rows))[1].startswith('[00:01:00] Фраза 12.')


def test_long_text_and_pause_close_a_paragraph():
    long = 'слово ' * 150
    assert len(paragraphs([row(0, 1, 'A', long), row(2, 3, 'A', long)])) == 2
    assert len(long) < MAX_PARAGRAPH_CHARS
    assert len(paragraphs([row(0, 1, 'A', 'Раз.'), row(20, 21, 'A', 'Два.')])) == 2
    assert len(paragraphs([row(0, -1, 'A', 'Раз.'), row(20, 21, 'A', 'Два.')])) == 1


def test_more_compact_than_txt_for_a_typical_dialogue():
    result = {'speaker_names': NAMES, 'segments': DIALOGUE}
    assert len(format_for_ai(DIALOGUE, speaker_names=NAMES, title='Диалог', duration=160, language='ru')) \
        < len(plain_transcript(result)) + len(EXPLANATION) + 200
    ai_body = '\n'.join(body(format_for_ai(DIALOGUE, speaker_names=NAMES)))
    assert len(ai_body) < len(plain_transcript(result)) * 0.85


def test_recording_metadata_reads_title_duration_and_job_language(tmp_path):
    output = tmp_path / 'output'
    folder = output / 'rec'
    (output / 'jobs' / 'j1').mkdir(parents=True)
    folder.mkdir()
    (folder / 'manifest.json').write_text(json.dumps({'video': 'data/talk.mp4'}))
    (folder / 'speech.json').write_text(json.dumps({'duration': 90.5}))
    (output / 'lecture-titles.json').write_text(json.dumps({'data/talk.mp4': 'Моя лекция'}), encoding='utf-8')
    (output / 'jobs' / 'j1' / 'job.json').write_text(json.dumps({'folder': 'rec', 'language': 'en'}))
    assert recording_metadata(folder) == {'title': 'Моя лекция', 'duration': 90.5, 'language': 'en'}
    assert recording_metadata(output / 'missing')['duration'] is None
