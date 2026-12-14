"""A reply without a real end (end=-1) goes through edits, the report and notes without a made-up time."""
import json

import pytest
from pydantic import ValidationError

from video_descriptor.chapters import build_chapters
from video_descriptor.construction import parsed_notes
from video_descriptor.jobs import write_json
from video_descriptor.models import Chapter, Source, VideoSection, span_end, span_label
from video_descriptor.speech import edit_utterance, editable_result, subtitle_result
from video_descriptor.translate import refresh_reports, translation_plan

ROWS = [{'id': 'a', 'start': 0, 'end': 10, 'text': 'One', 'speaker': 'one'},
        {'id': 'b', 'start': 10.12345, 'end': -1, 'text': 'Two --> <i>', 'speaker': 'two'},
        {'id': 'c', 'start': 12, 'end': 20, 'text': 'Three', 'speaker': 'two'},
        {'id': 'd', 'start': 20, 'end': -1, 'text': 'Four', 'speaker': 'one'}]


@pytest.fixture
def recording(tmp_path, monkeypatch):
    events = []
    monkeypatch.setattr('video_descriptor.speech.record', lambda event, **_: events.append(event))
    folder = tmp_path / 'output' / 'speech'
    folder.mkdir(parents=True)
    write_json(folder / 'speech.json', {'status': 'done', 'duration': 25, 'segments': ROWS})
    write_json(folder / 'transcript.json', [{k: v for k, v in row.items() if k != 'speaker'} for row in ROWS])
    write_json(folder / 'translations.json', {'a': 'Один', 'b': 'Два', 'c': '', 'd': 'Четыре'})
    write_json(folder / 'manifest.json', {'video': str(tmp_path / 'data' / 'v.mp4')})
    write_json(folder / 'notes.json', {
        'notes': [{'title': 'Note', 'explanation': 'Text', 'steps': [], 'limitations': [], 'source_ids': ['b']}],
        'sections': [{'kind': 'тема', 'title': 'Open section', 'items': [], 'source_ids': ['c', 'd']}]})
    return tmp_path, folder, events


def state(folder):
    return editable_result(folder, subtitle_result(folder))


def send(root, folder, **value):
    (folder / 'report.html').unlink(missing_ok=True)
    result = edit_utterance(root, {'folder': 'speech', 'revision': state(folder)['edit_revision'], **value})
    return result, (folder / 'report.html').read_text(encoding='utf-8')


def test_every_edit_action_rebuilds_the_report(recording):
    root, folder, events = recording
    initial = state(folder)
    ends = [row['end'] for row in ROWS]

    result, page = send(root, folder, action='edit', index=0, text='Edited first', speaker='one')
    assert 'Edited first' in page and [row['end'] for row in result['segments']] == ends
    # The text of the open-ended reply itself can be corrected, with and without explicit bounds.
    result, page = send(root, folder, action='edit', index=1, text='Edited open', speaker='two')
    assert 'Edited open' in page and result['segments'][1]['end'] == -1
    result, page = send(root, folder, action='edit', index=3, text='Last', speaker='one', start=20, end=-1)
    assert '>Last<' in page and result['segments'][3]['end'] == -1

    result, page = send(root, folder, action='replace', changes=[{'index': 1, 'text': 'Replaced open'}])
    assert 'Replaced open' in page and [row['end'] for row in result['segments']] == ends

    result, page = send(root, folder, action='merge_speakers', source='two', target='one')
    assert '· two<' not in page and page.count('· one<') == 4
    assert [row['end'] for row in result['segments']] == ends

    result, page = send(root, folder, action='restore', segments=initial['segments'],
                        translations=initial['translations'], hidden_speakers=[])
    assert 'Two --&gt; &lt;i&gt;' in page and page.count('· two<') == 2
    assert result['segments'] == initial['segments']

    result, page = send(root, folder, action='split', index=2, at=15, text='Thr', speaker='two',
                        right_text='ee', right_speaker='one')
    assert 'data-start="15.0" data-end="20.0"' in page and result['segments'][1]['end'] == -1
    assert events == []


def test_user_can_supply_the_end_but_not_an_invalid_one(recording):
    root, folder, _ = recording
    for change in [{'end': -2}, {'end': 5}, {'end': 99}, {'start': 9, 'end': -1}]:
        with pytest.raises(ValueError, match='границы'):
            send(root, folder, action='edit', index=1, text='x', speaker='two', **change)
    with pytest.raises(ValueError, match='границы'):
        send(root, folder, action='edit', index=0, text='x', speaker='one', end=-1)
    assert not (folder / 'transcript-edits.json').exists()
    result, page = send(root, folder, action='edit', index=1, text='x', speaker='two', end=11)
    assert result['segments'][1]['end'] == 11 and page.count('class="open-end"') == 1


def test_report_marks_open_replies_and_never_prints_a_time_for_them(recording):
    _, folder, _ = recording
    refresh_reports(folder)
    page = (folder / 'report.html').read_text(encoding='utf-8')
    assert page.count('<div class="utterance"') == 4 and page.count('class="open-end"') == 2
    assert 'data-end="-1' not in page and '<div class="utterance" data-start="20.0">' in page
    # The section ends with an open reply, so its own end is unknown as well.
    assert '00:00:12 – конец не определён' in page and '<li data-start="12.0">' in page
    assert '-1:' not in page
    seed = (folder / 'editor-default.md').read_text(encoding='utf-8')
    assert '### [00:00:12] Open section (тема)\n\nКонец раздела не определён.' in seed

    original = (folder / 'original.vtt').read_text(encoding='utf-8')
    assert original.count(' --> ') == 2
    assert 'NOTE 00:00:10.123 конец не определён\nTwo --&gt; &lt;i&gt;\n' in original
    assert 'NOTE 00:00:20.000 конец не определён\nFour\n' in original
    # A translation that covers the following reply ends at that reply's real end.
    translated = (folder / 'ru.vtt').read_text(encoding='utf-8')
    assert '00:00:10.123 --> 00:00:20.000\nДва' in translated


def test_failed_block_without_known_end_is_named(recording):
    _, folder, _ = recording
    write_json(folder / 'analysis-errors.json', [
        {'block': 1, 'total_blocks': 2, 'start': 0, 'end': 10, 'error': 'first'},
        {'block': 2, 'total_blocks': 2, 'start': 20, 'end': -1, 'error': 'second'}])
    refresh_reports(folder)
    page = (folder / 'report.html').read_text(encoding='utf-8')
    assert '00:00:00</button>–00:00:10 — first' in page
    assert '00:00:20</button> – конец не определён — second' in page


@pytest.mark.parametrize('end', [-2, -.5, -1.01, float('nan'), None])
def test_only_the_missing_end_sentinel_is_accepted(end):
    with pytest.raises(ValidationError):
        Source(id='s', start=0, end=end, text='x')
    with pytest.raises(ValidationError):
        Chapter(kind='t', title='t', items=[], source_ids=['s'], start=0, end=end)
    with pytest.raises(ValidationError):
        Source(id='s', start=-1, end=-1, text='x')


def source(name, start, end):
    return Source(id=name, start=start, end=end, text=name)


def test_span_end_uses_only_real_ends():
    assert span_end([source('a', 0, 10), source('b', 5, -1)]) == 10
    assert span_end([source('a', 0, 10), source('b', 10, -1)]) == -1
    assert span_end([source('a', 0, -1)]) == -1
    assert span_label(0, 10) == '0–10 сек' and 'не определён' in span_label(5, -1)
    group = [source('a', 0, 10), source('b', 12, -1)]
    assert translation_plan([group], 'm', 'ollama', 'x')['blocks'][0]['end'] == -1


def test_saved_source_shape_is_unchanged_and_model_evidence_omits_missing_end():
    row = {'id': 's', 'start': 1.0, 'end': -1.0, 'text': 'x', 'image': None}
    assert json.loads(Source(**row).model_dump_json()) == row
    assert Source(**row).evidence() == {'id': 's', 'start': 1.0, 'text': 'x'}
    assert Source(**{**row, 'end': 2}).evidence() == {'id': 's', 'start': 1.0, 'end': 2.0, 'text': 'x'}


def test_merged_sections_keep_an_unknown_end():
    def section(*ids):
        return VideoSection(kind='t', title='same', items=[], source_ids=list(ids))
    sources = [source('a', 0, 10), source('b', 9, -1), source('c', 10, -1)]
    merged = build_chapters([section('a'), section('b')], sources)
    assert [(row.start, row.end) for row in merged] == [(0, 10)]
    merged = build_chapters([section('a'), section('c')], sources)
    assert [(row.start, row.end) for row in merged] == [(0, -1)]


def test_generated_outline_keeps_the_last_end_unknown():
    text = ('## Оглавление\n### [00:00:00] A\n### [00:00:10] B\n'
            '## Конспект\n### [00:00:00] A\ntext\n### [00:00:10] B\ntext\n')
    _, chapters = parsed_notes(text, [source('a', 0, 10), source('b', 10, -1)])
    assert [(row.start, row.end) for row in chapters] == [(0, 10), (10, -1)]
