"""A looping model answer: detection, targeted retry, and short paths at any recovery depth."""
import json
from unittest.mock import Mock

import test_speech_recovery as base

from video_descriptor import speech
from video_descriptor.speech_recovery import repeated_ranges, repeated_rows

LOOP = 'и вот это вот так ' * 6


def rows(*texts):
    return [{'text': text} for text in texts]


def answer(engine, seconds, segments):
    return Mock(ok=True, json=lambda: {
        'engine': engine, 'audio_seconds': seconds,
        'segments': [{'start': start, 'end': end, 'text': text} for start, end, text in segments]})


def recognize(tmp_path, monkeypatch, reply, seconds=120):
    """Run a recording through a scripted worker; returns rows, request lengths and unresolved ranges."""
    audio, plan = base.fixture(tmp_path, monkeypatch, seconds=seconds)
    sent, unresolved = [], []

    def post(url, **kwargs):
        length = base.payload_seconds(kwargs['data'])
        sent.append(length)
        return reply(plan['engine'], length)

    transport = Mock()
    transport.post.side_effect = post
    base.install(monkeypatch, transport)
    items, _ = base.run(audio, tmp_path, plan, transport, unresolved)
    return items, sent, unresolved


def looping_window(engine, length):
    return answer(engine, length, [(0, 40, 'Начало лекции'), (40, 50, LOOP), (50, 60, LOOP), (60, 120, 'Конец лекции')])


def test_loop_is_found_inside_one_reply_and_across_replies():
    assert repeated_ranges(rows('обычный текст', LOOP, 'дальше')) == ((1, 1),)
    assert repeated_ranges(rows('начало', *['Спасибо за просмотр!'] * 5, 'конец')) == ((1, 5),)
    assert repeated_rows(rows('начало', *['Продолжение следует...'] * 6)) == [1, 2, 3, 4, 5, 6]


def test_natural_repetition_is_not_a_loop():
    assert repeated_ranges(rows('да, да, да, да, конечно', 'нет-нет-нет, не так')) == ()
    assert repeated_ranges(rows('Okay. ' + 'Mm-hmm, ' * 7 + 'all right.')) == ()
    assert repeated_ranges(rows('да, ' * 12)) == ((0, 0),)
    assert repeated_ranges(rows(*['Запишите: Солнце в первом доме говорит о характере.'] * 3)) == ()
    assert repeated_ranges([]) == ()


def test_only_the_looping_stretch_is_recognized_again(tmp_path, monkeypatch):
    def reply(engine, length):
        if length == 120:
            return looping_window(engine, length)
        return answer(engine, length, [(0, 19, 'Настоящий текст')])

    items, sent, unresolved = recognize(tmp_path, monkeypatch, reply)

    assert sent == [120, 20]
    assert [(row['start'], row['end'], row['text']) for row in items] == [
        (0, 40, 'Начало лекции'), (40, 59, 'Настоящий текст'), (60, 120, 'Конец лекции')]
    assert unresolved == []


def test_halves_are_tried_when_the_stretch_still_loops(tmp_path, monkeypatch):
    def reply(engine, length):
        if length == 120:
            return looping_window(engine, length)
        return answer(engine, length, [(0, 9, LOOP if length == 20 else 'Половина')])

    items, sent, _ = recognize(tmp_path, monkeypatch, reply)

    assert sent == [120, 20, 10, 10]
    assert [(row['start'], row['text']) for row in items[1:3]] == [(40, 'Половина'), (50, 'Половина')]


def test_persistent_loop_keeps_the_model_text_and_its_times(tmp_path, monkeypatch):
    monkeypatch.setenv('VIDEO_DESCRIPTOR_EVENTS', str(tmp_path / 'events.jsonl'))

    def reply(engine, length):
        return looping_window(engine, length) if length == 120 else answer(engine, length, [(0, 9, LOOP)])

    items, _, unresolved = recognize(tmp_path, monkeypatch, reply)

    assert [(row['start'], row['end']) for row in items] == [(0, 40), (40, 50), (50, 60), (60, 120)]
    assert items[1]['text'] == LOOP.strip()
    assert repeated_rows(items) == [1, 2]
    assert unresolved == []
    journal = (tmp_path / 'events.jsonl').read_text(encoding='utf-8')
    assert 'speech_loop_kept' in journal and 'вот' not in journal


def test_unusable_retry_timestamps_do_not_lose_the_original_text(tmp_path, monkeypatch):
    def reply(engine, length):
        return looping_window(engine, length) if length == 120 else base.rejects_timestamps()

    items, _, unresolved = recognize(tmp_path, monkeypatch, reply)

    assert len(items) == 4 and unresolved == []


def test_restart_does_not_repeat_the_retry(tmp_path, monkeypatch):
    def reply(engine, length):
        return looping_window(engine, length) if length == 120 else answer(engine, length, [(0, 9, LOOP)])

    first, sent, _ = recognize(tmp_path, monkeypatch, reply)
    again, resent, _ = recognize(tmp_path, monkeypatch, reply)

    assert sent and resent == [] and again == first


def test_recovery_depth_does_not_lengthen_paths(tmp_path, monkeypatch):
    """Issue #42: every part lies directly in the folder of its speech region."""
    audio, plan = base.fixture(tmp_path, monkeypatch, seconds=300, loud=[151])
    transport = Mock()
    transport.post.side_effect = base.fake_worker(plan, loud=True)
    base.install(monkeypatch, transport)
    unresolved = []
    base.run(audio, tmp_path, plan, transport, unresolved)

    parts = [path for path in tmp_path.rglob('w*') if path.is_dir()]
    assert len(unresolved) == 1 and len(parts) > 6
    assert {path.parent.name for path in parts} == {'speech-0000'}


def test_finished_answers_of_the_nested_layout_are_reused(tmp_path, monkeypatch):
    audio, plan = base.fixture(tmp_path, monkeypatch, seconds=120, loud=[17])
    transport = Mock()
    transport.post.side_effect = base.fake_worker(plan, loud=True)
    base.install(monkeypatch, transport)
    first, _ = base.run(audio, tmp_path, plan, transport, [])
    # Rebuild the layout of earlier versions: every part inside its parent interval.
    region = next(tmp_path.glob('local-context-*/speech-0000'))

    def bounds(path):
        return tuple(int(value) for value in path.name[1:].split('-'))

    parts = sorted(region.glob('w*'), key=lambda path: bounds(path)[1] - bounds(path)[0])
    for part in parts:
        start, end = bounds(part)
        parents = [p for p in parts if p != part and bounds(p)[0] <= start and end <= bounds(p)[1]]
        if parents:
            part.rename(parents[0] / part.name)
    assert any(path.parent.name.startswith('w') for path in region.rglob('w*'))

    transport.post.side_effect = AssertionError('Finished answers must not be requested again')
    again, _ = base.run(audio, tmp_path, plan, transport, [])
    assert again == first


def test_editor_marks_a_loop_until_the_text_is_corrected(tmp_path):
    folder = tmp_path / 'speech-x'
    folder.mkdir()
    result = {'segments': [{'id': 's1', 'start': 0, 'end': 5, 'text': LOOP, 'speaker': 'A'},
                           {'id': 's2', 'start': 5, 'end': 9, 'text': 'Дальше', 'speaker': 'A'}]}
    assert speech.editable_result(folder, result)['repeated'] == [0]
    fixed = [{**result['segments'][0], 'text': 'Исправлено'}, result['segments'][1]]
    (folder / 'transcript-edits.json').write_text(json.dumps({'segments': fixed}), encoding='utf-8')
    assert speech.editable_result(folder, result)['repeated'] == []
