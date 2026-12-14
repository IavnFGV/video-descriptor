import json
import wave

import pytest

from video_descriptor import lecture
from video_descriptor.projects import change
from video_descriptor.speech import edit_utterance


def write(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False), encoding='utf-8')


def media(path, seconds):
    """A real audio file, so the duration is read from media and not from stored numbers."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(path), 'wb') as stream:
        stream.setnchannels(1)
        stream.setsampwidth(1)
        stream.setframerate(8000)
        stream.writeframes(b'\x80' * int(8000 * seconds))


def row(start, end, text, speaker='SPEAKER_00'):
    return {'start': start, 'end': end, 'text': text, 'speaker': speaker}


def recording(root, ident, seconds, rows=None, names=None, *, created=1, status='done', **speech):
    ident = ident * 32
    video = root / 'data/uploads' / ident / 'part.wav'
    if seconds:
        media(video, seconds)
    folder = f'rec-{ident}' if rows is not None else None
    write(root / 'output/jobs' / ident / 'job.json',
          {'id': ident, 'video': str(video), 'filename': video.name, 'title': f'Запись {ident[0]}',
           'status': status, 'created': created, 'folder': folder})
    if folder:
        # A stored number must never replace the real length of the file.
        write(root / 'output' / folder / 'manifest.json', {'video': str(video), 'start': 0, 'duration': None, 'processed_duration': 999})
        write(root / 'output' / folder / 'speech.json',
              {'folder': folder, 'status': 'done', 'segments': rows, 'speaker_names': names or {}, 'language': 'ru',
               'duration': seconds or 999, **speech})
    return str(video)


def project(root, *videos):
    return change(root, {'action': 'create', 'revision': 0, 'title': 'Лекция', 'videos': list(videos)})['project']


@pytest.fixture
def root(tmp_path):
    return tmp_path.resolve()


def stored(root):
    return {path: path.read_bytes() for path in (root / 'output').rglob('*') if path.is_file()}


def test_offsets_come_from_real_files_and_nothing_stored_changes(root):
    ident = project(root, recording(root, 'a', 2.5, [row(0, 1, 'Раз'), row(1, -1, 'Без конца')]),
                    recording(root, 'b', 1.5, [row(.5, 1, 'Два')]), recording(root, 'c', 1, [row(0, 1, 'Три')]))
    before = stored(root)
    value = lecture.view(root, ident)
    assert [part['offset'] for part in value['parts']] == [0, 2.5, 4]
    assert value['duration'] == 5
    # The view keeps part times: they are what an edit sends back.
    assert value['parts'][1]['result']['segments'][0]['start'] == .5
    assert value['parts'][0]['result']['segments'][1]['end'] == -1
    assert stored(root) == before


def test_missing_end_never_becomes_a_time():
    rows = [row(3, -1, 'Без конца'), row(4, 5, 'С концом')]
    assert [(item['start'], item['end']) for item in lecture.shifted(rows, 100)] == [(103, -1), (104, 105)]
    assert rows[0] == row(3, -1, 'Без конца')


@pytest.mark.parametrize('unknown', [None, 0, -1, float('nan')])
def test_unknown_duration_makes_every_later_offset_unknown(unknown):
    parts = lecture.with_offsets([{'duration': 10}, {'duration': unknown}, {'duration': 5}, {'duration': 5}])
    assert [part['offset'] for part in parts] == [0, 10, None, None]
    assert lecture.total_duration(parts) is None


def test_missing_file_keeps_its_transcript_and_explains_unknown_time(root):
    ident = project(root, recording(root, 'a', None, [row(0, 1, 'Раз')]), recording(root, 'b', 1, [row(0, 1, 'Два')]))
    first, second = lecture.view(root, ident)['parts']
    assert first['ready'] and first['offset'] == 0 and first['duration'] is None and first['video_url'] is None
    assert any('файл записи не найден' in note for note in first['notes'])
    assert second['offset'] is None and any('Общее время неизвестно' in note for note in second['notes'])


def test_unreadable_file_has_no_guessed_duration(root):
    video = root / 'data/broken.mp4'
    video.parent.mkdir(parents=True)
    video.write_bytes(b'not media')
    assert lecture.media_duration(video) is None


def test_unprocessed_and_deleted_parts_stay_visible_and_keep_the_timeline(root):
    videos = [recording(root, 'a', 2, None, status='queued'), recording(root, 'b', 3, [row(0, 1, 'Два')]),
              recording(root, 'c', 1, [row(0, 1, 'Три')])]
    ident = project(root, *videos)
    job = root / 'output/jobs' / ('b' * 32) / 'job.json'
    write(job, {**json.loads(job.read_text(encoding='utf-8')), 'status': 'deleted'})
    for path in (root / 'output' / ('rec-' + 'b' * 32)).iterdir():
        path.unlink()
    parts = lecture.view(root, ident)['parts']
    assert [part['ready'] for part in parts] == [False, False, True]
    assert 'в очереди' in parts[0]['notes'][0] and 'удалена' in parts[1]['notes'][0]
    # Their files still exist, so the third part has a real place on the timeline.
    assert [part['offset'] for part in parts] == [0, 2, 5]


def test_participants_join_only_by_a_name_typed_by_the_user(root):
    names = {'SPEAKER_00': 'Анна', 'SPEAKER_01': 'Участник 2', 'SPEAKER_02': ''}
    rows = [row(i, i + 1, 'Текст', speaker) for i, speaker in enumerate([*names, 'unknown'])]
    ident = project(root, recording(root, 'a', 5, rows, names), recording(root, 'b', 5, rows, {**names, 'SPEAKER_00': ' Анна '}))
    first, second = (part['labels'] for part in lecture.view(root, ident)['parts'])
    assert first['SPEAKER_00'] == second['SPEAKER_00'] == 'Анна'
    assert first['SPEAKER_01'] == 'Участник 2 (часть 1)' and second['SPEAKER_01'] == 'Участник 2 (часть 2)'
    assert first['SPEAKER_02'] == 'SPEAKER_02 (часть 1)' and 'unknown' not in first


def test_transcript_is_the_one_the_recording_page_opens(root):
    video = recording(root, 'a', 2, [row(0, 1, 'Расшифровка')])
    ident = project(root, video)
    source = 'rec-' + 'a' * 32
    # A newer notes run keeps its own copy of the transcript; edits belong to the source version.
    write(root / 'output/jobs' / ('d' * 32) / 'job.json', {'id': 'd' * 32, 'video': video, 'status': 'done', 'created': 5,
                                                         'folder': 'notes-copy', 'mode': 'postprocess', 'task': 'notes'})
    write(root / 'output/notes-copy/manifest.json', {'video': video, 'version_of': source})
    write(root / 'output/notes-copy/speech.json', {'status': 'done', 'segments': [row(0, 1, 'Копия')]})
    assert lecture.view(root, ident)['parts'][0]['result']['folder'] == source
    # A new recognition in progress does not hide the finished transcript.
    write(root / 'output/jobs' / ('e' * 32) / 'job.json', {'id': 'e' * 32, 'video': video, 'status': 'running', 'created': 9, 'folder': 'new'})
    write(root / 'output/new/manifest.json', {'video': video})
    write(root / 'output/new/speech.json', {'status': 'running', 'segments': []})
    part = lecture.view(root, ident)['parts'][0]
    assert part['result']['folder'] == source and 'новая обработка' in part['notes'][0]


def test_edit_goes_to_its_part_with_that_parts_revision(root):
    ident = project(root, recording(root, 'a', 2, [row(0, 1, 'Раз')]), recording(root, 'b', 2, [row(0, -1, 'Два')]))
    first, second = (part['result'] for part in lecture.view(root, ident)['parts'])
    edit = {'folder': second['folder'], 'index': 0, 'action': 'edit', 'text': 'Два!', 'speaker': 'SPEAKER_00'}
    with pytest.raises(ValueError, match='изменились'):
        edit_utterance(root, {**edit, 'revision': first['edit_revision']})
    edit_utterance(root, {**edit, 'revision': second['edit_revision']})
    after = [part['result'] for part in lecture.view(root, ident)['parts']]
    assert after[0]['edit_revision'] == first['edit_revision']
    assert not (root / 'output' / first['folder'] / 'transcript-edits.json').exists()
    assert after[1]['segments'][0]['text'] == 'Два!'
    assert (after[1]['segments'][0]['start'], after[1]['segments'][0]['end']) == (0, -1)


def test_replies_that_subtitles_cannot_hold_are_counted(root):
    ident = project(root, recording(root, 'a', None, [row(0, -1, 'Раз'), row(1, 2, 'Два')]),
                    recording(root, 'b', 2, [row(0, 1, 'Три'), row(1, -1, 'Четыре')]))
    assert lecture.view(root, ident)['skipped'] == {'without_end': 2, 'unplaced': 1}


def test_unknown_project(root):
    with pytest.raises(ValueError, match='не найден'):
        lecture.view(root, 'x')
