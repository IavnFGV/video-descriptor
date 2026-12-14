import pytest

from video_descriptor.jobs import write_json
from video_descriptor.speech import edit_utterance, editable_result, subtitle_result


@pytest.fixture
def merge(tmp_path):
    folder = tmp_path / 'output' / 'speech'
    folder.mkdir(parents=True)
    rows = [{'id': 'a', 'start': 0, 'end': 10, 'text': 'One', 'speaker': 'one'},
            {'id': 'b', 'start': 10, 'end': -1, 'text': 'Two', 'speaker': 'two'},
            {'id': 'c', 'start': 12, 'end': 20, 'text': 'Three', 'speaker': 'two'},
            {'id': 'd', 'start': 20, 'end': 25, 'text': 'Four', 'speaker': 'three'}]
    write_json(folder / 'speech.json', {'status': 'done', 'duration': 25, 'segments': rows,
                                       'speaker_names': {'two': 'Bob'}})
    write_json(folder / 'transcript.json', rows)
    return tmp_path, folder, editable_result(folder, subtitle_result(folder))


def do_merge(root, state, source='two', target='one'):
    return edit_utterance(root, {'folder': 'speech', 'revision': state['edit_revision'],
                                 'action': 'merge_speakers', 'source': source, 'target': target})


def test_merge_moves_replies_and_keeps_times_text_ids(merge):
    root, folder, initial = merge
    merged = do_merge(root, initial)
    assert [row['speaker'] for row in merged['segments']] == ['one', 'one', 'one', 'three']
    for old, new in zip(initial['segments'], merged['segments']):
        assert {k: v for k, v in old.items() if k != 'speaker'} == {k: v for k, v in new.items() if k != 'speaker'}
    assert merged['segments'][1]['end'] == -1
    assert 'two' not in merged['speaker_options'] and merged['hidden_speakers'] == ['two']
    assert editable_result(folder, subtitle_result(folder))['speaker_options'] == merged['speaker_options']


def test_merge_survives_other_edits_and_undo_restores_everything(merge):
    root, _folder, initial = merge
    merged = do_merge(root, initial)
    edited = edit_utterance(root, {'folder': 'speech', 'revision': merged['edit_revision'], 'index': 0,
                                   'action': 'edit', 'text': 'One!', 'speaker': 'one'})
    assert edited['hidden_speakers'] == ['two']
    undone = edit_utterance(root, {'folder': 'speech', 'revision': edited['edit_revision'], 'action': 'restore',
                                   'segments': initial['segments'], 'translations': initial['translations'],
                                   'hidden_speakers': initial['hidden_speakers']})
    assert undone['segments'] == initial['segments'] and undone['edit_revision'] == initial['edit_revision']
    assert 'two' in undone['speaker_options'] and undone['hidden_speakers'] == []
    redone = edit_utterance(root, {'folder': 'speech', 'revision': undone['edit_revision'], 'action': 'restore',
                                   'segments': merged['segments'], 'translations': merged['translations'],
                                   'hidden_speakers': merged['hidden_speakers']})
    assert redone['segments'] == merged['segments'] and 'two' not in redone['speaker_options']


@pytest.mark.parametrize('source,target', [('two', 'two'), ('two', 'ghost'), ('ghost', 'one'), ('unknown', 'one'), (1, 'one')])
def test_invalid_merge_changes_nothing(merge, source, target):
    root, folder, initial = merge
    with pytest.raises(ValueError):
        do_merge(root, initial, source, target)
    assert not (folder / 'transcript-edits.json').exists()


def test_merge_rejects_stale_revision(merge):
    root, folder, initial = merge
    with pytest.raises(ValueError, match='изменились'):
        do_merge(root, {**initial, 'edit_revision': 'old'})
    assert not (folder / 'transcript-edits.json').exists()


def test_merging_back_into_hidden_speaker_unhides_it(merge):
    root, _, initial = merge
    merged = do_merge(root, initial)
    again = do_merge(root, merged, 'one', 'two')
    assert again['hidden_speakers'] == ['one'] and 'two' in again['speaker_options']


def test_merge_with_unknown_end_survives_report_refresh(merge):
    root, folder, initial = merge
    write_json(folder / 'manifest.json', {'video': str(root / 'data' / 'v.mp4')})
    write_json(folder / 'notes.json', {'notes': [], 'sections': []})
    # The saved overlay carries the genuine end=-1 row into the report.
    write_json(folder / 'transcript-edits.json', {'segments': initial['segments'], 'translations': {}})
    state = editable_result(folder, subtitle_result(folder))
    merged = do_merge(root, state)
    assert merged['segments'][1]['end'] == -1 and merged['hidden_speakers'] == ['two']
    assert 'конец не определён' in (folder / 'report.html').read_text(encoding='utf-8')
