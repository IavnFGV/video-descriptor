"""Find and replace in a transcript: one batch write through /api/speech-edit action=replace."""
import pytest

from video_descriptor.jobs import write_json
from video_descriptor.speech import edit_utterance, editable_result, subtitle_result


@pytest.fixture
def transcript(tmp_path):
    folder = tmp_path / 'output' / 'speech'
    folder.mkdir(parents=True)
    rows = [{'id': 'a', 'start': 0, 'end': 10, 'text': 'Иванов сказал', 'speaker': 'one'},
            {'id': 'b', 'start': 10, 'end': -1, 'text': 'Нет', 'speaker': 'unknown'},
            {'id': 'c', 'start': 12, 'end': 20, 'text': 'И снова Иванов', 'speaker': 'one'}]
    write_json(folder / 'speech.json', {'status': 'done', 'duration': 20, 'segments': rows})
    write_json(folder / 'transcript.json', rows)
    write_json(folder / 'translations.json', {'a': 'Ivanov said'})
    return tmp_path, folder, editable_result(folder, subtitle_result(folder))


def replace(root, revision, changes):
    return edit_utterance(root, {'folder': 'speech', 'revision': revision, 'action': 'replace', 'changes': changes})


def test_replace_changes_only_text_of_listed_replies(transcript):
    root, _, initial = transcript
    saved = replace(root, initial['edit_revision'], [{'index': 0, 'text': 'Петров сказал'},
                                                     {'index': 2, 'text': 'И снова Петров'}])
    assert [row['text'] for row in saved['segments']] == ['Петров сказал', 'Нет', 'И снова Петров']
    for before, after in zip(initial['segments'], saved['segments']):
        assert {k: v for k, v in before.items() if k != 'text'} == {k: v for k, v in after.items() if k != 'text'}
    assert saved['segments'][1]['end'] == -1
    assert saved['translations'] == initial['translations']
    assert saved['edit_revision'] != initial['edit_revision']


def test_replace_is_one_undoable_step(transcript):
    root, _, initial = transcript
    saved = replace(root, initial['edit_revision'], [{'index': 0, 'text': 'Петров сказал'},
                                                     {'index': 2, 'text': 'И снова Петров'}])
    undone = edit_utterance(root, {'folder': 'speech', 'revision': saved['edit_revision'], 'action': 'restore',
                                   'segments': initial['segments'], 'translations': initial['translations']})
    assert undone['segments'] == initial['segments']
    assert undone['edit_revision'] == initial['edit_revision']


def test_replace_with_stale_revision_writes_nothing(transcript):
    root, folder, initial = transcript
    edit_utterance(root, {'folder': 'speech', 'revision': initial['edit_revision'], 'index': 2,
                          'action': 'edit', 'text': 'Другая вкладка', 'speaker': 'one'})
    before = (folder / 'transcript-edits.json').read_bytes()
    with pytest.raises(ValueError, match='изменились'):
        replace(root, initial['edit_revision'], [{'index': 0, 'text': 'Петров сказал'}])
    assert (folder / 'transcript-edits.json').read_bytes() == before


@pytest.mark.parametrize('changes', [
    [], None, [{'index': 3, 'text': 'x'}], [{'index': '0', 'text': 'x'}], [{'index': 0, 'text': '  '}],
    [{'index': 0, 'text': 'x'}, {'index': 0, 'text': 'y'}], [{'index': 0, 'text': 'x' * 100_001}], ['text']])
def test_invalid_replace_is_rejected_atomically(transcript, changes):
    root, folder, initial = transcript
    with pytest.raises(ValueError):
        replace(root, initial['edit_revision'], changes)
    assert not (folder / 'transcript-edits.json').exists()
