import json
from pathlib import Path

from video_descriptor.serve import list_jobs


def write(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value), encoding='utf-8')


def test_jobs_listing_adds_manifest_duration_and_skips_deleted(tmp_path):
    write(tmp_path / 'output/jobs/a/job.json', {'id': 'a', 'folder': 'rec-a', 'status': 'done'})
    write(tmp_path / 'output/rec-a/manifest.json', {'processed_duration': 1968.5})
    write(tmp_path / 'output/jobs/b/job.json', {'id': 'b', 'folder': 'missing', 'status': 'queued'})
    write(tmp_path / 'output/jobs/c/job.json', {'id': 'c', 'folder': 'rec-c', 'status': 'deleted'})
    write(tmp_path / 'output/jobs/d/job.json', {'id': 'd', 'folder': '../escape', 'status': 'done'})
    jobs = {job['id']: job for job in list_jobs(tmp_path)}
    assert set(jobs) == {'a', 'b', 'd'}
    assert jobs['a']['duration'] == 1968.5
    assert 'duration' not in jobs['b'] and 'duration' not in jobs['d']
    # The stored job file is not rewritten by listing.
    assert 'duration' not in json.loads((tmp_path / 'output/jobs/a/job.json').read_text(encoding='utf-8'))


def test_jobs_listing_ignores_invalid_manifest_duration(tmp_path):
    for ident, value in [('x', 0), ('y', True), ('z', 'long')]:
        write(tmp_path / f'output/jobs/{ident}/job.json', {'id': ident, 'folder': 'rec-' + ident, 'status': 'done'})
        write(tmp_path / f'output/rec-{ident}/manifest.json', {'processed_duration': value})
    write(tmp_path / 'output/jobs/w/job.json', {'id': 'w', 'folder': 'rec-w', 'status': 'done'})
    write(tmp_path / 'output/rec-w/manifest.json', [1, 2])
    assert all('duration' not in job for job in list_jobs(tmp_path))


def test_thumbnail_is_cached_and_failure_is_remembered(tmp_path, monkeypatch):
    import os

    import pytest

    from video_descriptor import media, thumbnails
    video = tmp_path / 'meeting.mp4'
    video.write_bytes(b'video')
    ident = 'a' * 32
    write(tmp_path / f'output/jobs/{ident}/job.json', {'id': ident, 'video': str(video), 'status': 'done'})
    calls = []

    def fake_run(command):
        calls.append(command)
        if command[command.index('-ss') + 1] != '0.0':
            raise RuntimeError('seek past end')
        Path(command[-1]).write_bytes(b'jpeg')
        return ''
    monkeypatch.setattr(media, 'run', fake_run)
    image = thumbnails.thumbnail(tmp_path, ident)
    assert image.read_bytes() == b'jpeg' and len(calls) == 2
    assert thumbnails.thumbnail(tmp_path, ident) == image and len(calls) == 2
    assert not list(image.parent.glob('thumbnail.*.jpg'))

    # A changed source rebuilds; a failing one leaves a marker and is not retried.
    os.utime(video, (image.stat().st_mtime + 10,) * 2)
    monkeypatch.setattr(media, 'run', lambda command: calls.append(command) or (_ for _ in ()).throw(RuntimeError('bad')))
    assert thumbnails.thumbnail(tmp_path, ident) is None
    count = len(calls)
    assert thumbnails.thumbnail(tmp_path, ident) is None and len(calls) == count

    sound = tmp_path / 'voice.m4a'
    sound.write_bytes(b'audio')
    write(tmp_path / f'output/jobs/{"b" * 32}/job.json', {'id': 'b' * 32, 'video': str(sound), 'mode': 'audio'})
    assert thumbnails.thumbnail(tmp_path, 'b' * 32) is None and len(calls) == count
    with pytest.raises(ValueError):
        thumbnails.thumbnail(tmp_path, '../job')
