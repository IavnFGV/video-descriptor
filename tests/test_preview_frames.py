import json
import threading
import time
from functools import partial
from http.server import ThreadingHTTPServer

import pytest
import requests

from video_descriptor import preview_frames
from video_descriptor.media import run
from video_descriptor.serve import RangeRequestHandler


@pytest.fixture(autouse=True)
def clean_state():
    preview_frames._RUNNING.clear()
    preview_frames._FAILED.clear()
    yield
    for thread in list(preview_frames._RUNNING.values()):
        thread.join(30)


@pytest.fixture
def server(tmp_path):
    http = ThreadingHTTPServer(("127.0.0.1", 0), partial(RangeRequestHandler, directory=str(tmp_path)))
    thread = threading.Thread(target=http.serve_forever, daemon=True)
    thread.start()
    yield f"http://127.0.0.1:{http.server_port}"
    http.shutdown()
    http.server_close()
    thread.join()


def synthetic(path, seconds=7, video=True):
    if video:
        run(['ffmpeg', '-y', '-v', 'error', '-f', 'lavfi', '-i', f'testsrc2=size=320x180:rate=5:duration={seconds}',
             '-f', 'lavfi', '-i', f'sine=duration={seconds}', '-pix_fmt', 'yuv420p', '-shortest', str(path)])
    else:
        run(['ffmpeg', '-y', '-v', 'error', '-f', 'lavfi', '-i', f'sine=duration={seconds}', str(path)])


def recording(root, name, video):
    folder = root / 'output' / name
    folder.mkdir(parents=True, exist_ok=True)
    (folder / 'manifest.json').write_text(json.dumps({'video': str(video)}), encoding='utf-8')


def wait(root, name, states=('ready', 'failed', 'none')):
    for _ in range(300):
        value = preview_frames.status(root, name)
        if value['state'] in states:
            return value
        time.sleep(0.1)
    raise AssertionError('preview did not finish')


def test_step_is_bounded():
    assert preview_frames.step_for(30) == 2
    assert preview_frames.step_for(3600) == 15
    assert preview_frames.step_for(7200) == 30
    assert -(-7200 // preview_frames.step_for(7200)) <= preview_frames.MAX_FRAMES


def test_sprite_is_generated_once_and_cached(tmp_path, monkeypatch):
    video = tmp_path / 'm.mp4'
    synthetic(video)
    recording(tmp_path, 'rec', video)
    calls = []
    original = preview_frames._run
    monkeypatch.setattr(preview_frames, '_run', lambda args: (calls.append(args), original(args))[1])
    assert preview_frames.status(tmp_path, 'rec')['state'] == 'pending'
    assert preview_frames.status(tmp_path, 'rec')['state'] in {'pending', 'ready'}  # still one run
    value = wait(tmp_path, 'rec')
    assert value['state'] == 'ready' and value['step'] == 2 and value['count'] == 4
    assert (value['width'], value['height'], value['columns'], value['rows']) == (160, 90, 16, 1)
    done = len(calls)
    assert done == value['count'] + 1  # one process per frame plus the tile join
    image = preview_frames.sprite(tmp_path, 'rec')
    assert image.read_bytes()[:2] == b'\xff\xd8'
    assert preview_frames.status(tmp_path, 'rec')['state'] == 'ready' and len(calls) == done
    assert not list(image.parent.glob('work-*'))
    # Nothing is written into the recording folder.
    assert sorted(p.name for p in (tmp_path / 'output/rec').iterdir()) == ['manifest.json']


def test_changed_source_regenerates(tmp_path):
    video = tmp_path / 'm.mp4'
    synthetic(video, 4)
    recording(tmp_path, 'rec', video)
    first = wait(tmp_path, 'rec')
    assert first['count'] == 2
    synthetic(video, 9)
    assert preview_frames.sprite(tmp_path, 'rec') is None
    second = wait(tmp_path, 'rec')
    assert second['count'] == 5 and second['version'] != first['version']


def test_audio_missing_and_unreadable_sources_show_no_frames(tmp_path):
    audio = tmp_path / 'a.wav'
    synthetic(audio, 3, video=False)
    recording(tmp_path, 'audio', audio)
    recording(tmp_path, 'gone', tmp_path / 'nothing.mp4')
    disguised = tmp_path / 'sound.mp4'
    synthetic(disguised, 3, video=False)
    recording(tmp_path, 'noimage', disguised)
    broken = tmp_path / 'broken.mp4'
    broken.write_bytes(b'not a video')
    recording(tmp_path, 'broken', broken)
    assert preview_frames.status(tmp_path, 'audio') == {'state': 'none'}
    assert preview_frames.status(tmp_path, 'gone') == {'state': 'none'}
    assert preview_frames.status(tmp_path, 'nothing-here') == {'state': 'none'}
    assert wait(tmp_path, 'noimage', ('failed',))['state'] == 'failed'
    assert wait(tmp_path, 'broken', ('failed',))['state'] == 'failed'
    assert preview_frames.sprite(tmp_path, 'broken') is None
    assert not list((tmp_path / 'output/jobs/previews').glob('*/work-*'))
    assert not list((tmp_path / 'output/jobs/previews').glob('*/sprite.jpg'))


def test_failed_run_is_not_repeated_until_retry_window(tmp_path, monkeypatch):
    broken = tmp_path / 'broken.mp4'
    broken.write_bytes(b'x')
    recording(tmp_path, 'rec', broken)
    assert wait(tmp_path, 'rec', ('failed',))['state'] == 'failed'
    started = []
    monkeypatch.setattr(preview_frames, '_build', lambda *args: started.append(args))
    assert preview_frames.status(tmp_path, 'rec')['state'] == 'failed' and not started
    monkeypatch.setattr(preview_frames, 'RETRY_AFTER', 0)
    assert preview_frames.status(tmp_path, 'rec')['state'] == 'pending'


def test_interrupted_run_leaves_no_ready_state_and_work_is_cleaned(tmp_path, monkeypatch):
    video = tmp_path / 'm.mp4'
    synthetic(video)
    recording(tmp_path, 'rec', video)
    original = preview_frames._run
    state = {'n': 0}

    def flaky(args):
        state['n'] += 1
        if state['n'] == 3:
            raise RuntimeError('killed')
        return original(args)
    monkeypatch.setattr(preview_frames, '_run', flaky)
    assert wait(tmp_path, 'rec', ('failed',))['state'] == 'failed'
    target = preview_frames.cache_dir(tmp_path, video)
    assert not (target / 'preview.json').exists() and not (target / 'sprite.jpg').exists()
    assert not list(target.glob('work-*'))
    (target / 'work-stale').mkdir()
    (target / 'work-stale' / 'x').write_bytes(b'1')
    monkeypatch.setattr(preview_frames, '_run', original)
    preview_frames._FAILED.clear()
    assert wait(tmp_path, 'rec')['state'] == 'ready' and not list(target.glob('work-*'))


def test_ffmpeg_timeout_kills_the_process(monkeypatch):
    import subprocess
    killed = []

    class Hung:
        returncode = None

        def communicate(self, timeout=None):
            if not killed:
                raise subprocess.TimeoutExpired('ffmpeg', timeout)
            return b'', b''

        def kill(self):
            killed.append(True)
    monkeypatch.setattr(subprocess, 'Popen', lambda *a, **k: Hung())
    with pytest.raises(subprocess.TimeoutExpired):
        preview_frames._run(['-i', 'x'])
    assert killed


def test_generation_runs_one_at_a_time_and_is_recorded(tmp_path, monkeypatch):
    events = []
    monkeypatch.setattr(preview_frames, 'record', lambda action, **fields: events.append((action, fields)))
    running, peak, lock = [0], [0], threading.Lock()

    def slow(target, video, source):
        with lock:
            running[0] += 1
            peak[0] = max(peak[0], running[0])
        time.sleep(0.2)
        with lock:
            running[0] -= 1
        return 1234
    monkeypatch.setattr(preview_frames, '_build', slow)
    for name in ('a', 'b'):
        video = tmp_path / f'{name}.mp4'
        video.write_bytes(b'x')
        recording(tmp_path, name, video)
        preview_frames.status(tmp_path, name)
    for thread in list(preview_frames._RUNNING.values()):
        thread.join(10)
    assert peak[0] == 1
    assert [e[1]['status'] for e in events] == ['started', 'done', 'started', 'done']
    assert all(e[0] == 'preview_frames' and set(e[1]) <= {'stage', 'status', 'size_bytes', 'reason'} for e in events)


def test_endpoint_validates_folder_and_serves_sprite(server, tmp_path):
    base = server
    video = tmp_path / 'm.mp4'
    synthetic(video)
    recording(tmp_path, 'rec', video)
    assert requests.get(base + '/api/preview-frames?folder=..', timeout=5).status_code == 404
    assert requests.get(base + '/api/preview-frames?folder=a/b', timeout=5).status_code == 404
    assert requests.get(base + '/api/preview-frames', timeout=5).status_code == 404
    assert requests.get(base + '/api/preview-frames?folder=rec&sprite=1', timeout=5).status_code == 404
    assert not (tmp_path / 'output/jobs/previews').exists()  # the sprite request never starts a run
    assert requests.get(base + '/api/preview-frames?folder=rec', timeout=5).json()['state'] == 'pending'
    value = wait(tmp_path, 'rec')
    answer = requests.get(base + '/api/preview-frames?folder=rec', timeout=5).json()
    assert answer['state'] == 'ready' and answer['count'] == value['count']
    image = requests.get(base + '/api/preview-frames?folder=rec&sprite=1', timeout=5)
    assert image.status_code == 200 and image.headers['Content-Type'] == 'image/jpeg' and image.content[:2] == b'\xff\xd8'
    assert requests.get(base + '/api/preview-frames?folder=missing', timeout=5).json() == {'state': 'none'}
