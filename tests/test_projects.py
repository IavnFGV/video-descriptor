import json
import threading
from functools import partial
from http.server import ThreadingHTTPServer

import pytest
import requests

from video_descriptor.editor import EditConflict
from video_descriptor.projects import change, state
from video_descriptor.serve import RangeRequestHandler, list_jobs


def write(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False), encoding='utf-8')


def recording(root, ident, created, duration=600):
    video = root / 'data' / 'uploads' / ident / f'{ident}.mp4'
    video.parent.mkdir(parents=True)
    video.write_bytes(b'video ' + ident.encode())
    folder = f'rec-{ident}'
    write(root / 'output/jobs' / ident / 'job.json',
          {'id': ident, 'video': str(video), 'filename': video.name, 'title': f'Часть {ident}',
           'status': 'done', 'created': created, 'folder': folder})
    write(root / 'output' / folder / 'manifest.json', {'video': str(video), 'processed_duration': duration})
    write(root / 'output' / folder / 'transcript-edits.json', {'edits': ['manual']})
    return str(video)


@pytest.fixture
def library(tmp_path):
    root = tmp_path.resolve()
    videos = [recording(root, ident, created) for ident, created in (('a' * 32, 1), ('b' * 32, 2), ('c' * 32, 3))]
    return root, videos


def test_project_keeps_parts_order_and_survives_reopening(library):
    root, (a, b, c) = library
    result = change(root, {'action': 'create', 'revision': 0, 'title': '  Лекция   AWS ', 'videos': [b, a]})
    ident = result['project']
    project = result['projects'][0]
    assert project['title'] == 'Лекция AWS'
    assert [part['video'] for part in project['parts']] == [b, a]
    assert project['duration'] == 1200
    assert [item['video'] for item in result['available']] == [c]
    result = change(root, {'action': 'add', 'revision': 1, 'id': ident, 'videos': [c]})
    result = change(root, {'action': 'order', 'revision': 2, 'id': ident, 'videos': [a, b, c]})
    reopened = state(root)
    parts = reopened['projects'][0]['parts']
    assert [part['video'] for part in parts] == [a, b, c]
    assert parts[0]['url'] == '/create?job=' + 'a' * 32 and parts[0]['name'] == 'Часть ' + 'a' * 32
    assert reopened['available'] == []
    # Paths are stored as values under "video" so a records-folder move rewrites them.
    stored = json.loads((root / 'output/projects.json').read_text(encoding='utf-8'))
    assert stored['projects'][0]['parts'] == [{'video': a}, {'video': b}, {'video': c}]


def test_excluding_a_part_or_deleting_project_keeps_recordings(library):
    root, (a, b, _) = library
    before = {path: path.read_bytes() for path in root.rglob('*') if path.is_file()}
    ident = change(root, {'action': 'create', 'revision': 0, 'title': 'Курс', 'videos': [a, b]})['project']
    result = change(root, {'action': 'remove', 'revision': 1, 'id': ident, 'video': a})
    assert [part['video'] for part in result['projects'][0]['parts']] == [b]
    assert a in [item['video'] for item in result['available']]
    result = change(root, {'action': 'delete', 'revision': 2, 'id': ident})
    assert result['projects'] == [] and result['project'] is None
    after = {path: path.read_bytes() for path in root.rglob('*') if path.is_file()}
    changed = {path for path in after if before.get(path) != after[path]}
    assert {path.name for path in changed} <= {'projects.json', 'application-events.jsonl', 'application-events.lock'}
    assert all(path in after for path in before)


def test_recording_belongs_to_one_project_and_revisions_guard_changes(library):
    root, (a, b, _) = library
    first = change(root, {'action': 'create', 'revision': 0, 'title': 'Один', 'videos': [a]})['project']
    with pytest.raises(ValueError, match='другой проект'):
        change(root, {'action': 'create', 'revision': 1, 'title': 'Два', 'videos': [a]})
    with pytest.raises(ValueError, match='уже входит'):
        change(root, {'action': 'add', 'revision': 1, 'id': first, 'videos': [a]})
    with pytest.raises(EditConflict):
        change(root, {'action': 'add', 'revision': 0, 'id': first, 'videos': [b]})
    with pytest.raises(ValueError, match='Состав'):
        change(root, {'action': 'order', 'revision': 1, 'id': first, 'videos': [a, b]})
    with pytest.raises(ValueError, match='не найдена'):
        change(root, {'action': 'add', 'revision': 1, 'id': first, 'videos': [str(root / 'other.mp4')]})
    with pytest.raises(ValueError, match='название'):
        change(root, {'action': 'rename', 'revision': 1, 'id': first, 'title': '   '})
    assert state(root)['revision'] == 1


def test_missing_recording_stays_listed_until_excluded(library):
    root, (a, b, _) = library
    ident = change(root, {'action': 'create', 'revision': 0, 'title': 'Курс', 'videos': [a, b]})['project']
    job = root / 'output/jobs' / ('a' * 32) / 'job.json'
    write(job, {**json.loads(job.read_text(encoding='utf-8')), 'status': 'deleted'})
    (root / 'output' / ('rec-' + 'a' * 32) / 'manifest.json').unlink()
    part = state(root)['projects'][0]['parts'][0]
    assert part == {'video': a, 'available': False, 'filename': part['filename'], 'name': part['filename']}
    result = change(root, {'action': 'remove', 'revision': 1, 'id': ident, 'video': a})
    assert [part['video'] for part in result['projects'][0]['parts']] == [b]


def test_jobs_listing_marks_project_parts(library):
    root, (a, _, _) = library
    ident = change(root, {'action': 'create', 'revision': 0, 'title': 'Курс', 'videos': [a]})['project']
    jobs = {job['id']: job for job in list_jobs(root)}
    assert jobs['a' * 32]['project'] == ident
    assert 'project' not in jobs['b' * 32]


def test_project_http_api_and_page(library):
    root, (a, b, _) = library
    server = ThreadingHTTPServer(('127.0.0.1', 0), partial(RangeRequestHandler, directory=str(root)))
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    base = f'http://127.0.0.1:{server.server_port}'
    try:
        assert requests.get(base + '/api/projects', timeout=5).json()['revision'] == 0
        created = requests.post(base + '/api/projects', json={'action': 'create', 'revision': 0,
                                                              'title': 'Курс', 'videos': [a]}, timeout=5)
        assert created.status_code == 200
        stale = requests.post(base + '/api/projects', json={'action': 'add', 'revision': 0,
                                                            'id': created.json()['project'], 'videos': [b]}, timeout=5)
        assert stale.status_code == 409
        assert requests.post(base + '/api/projects', json={'action': 'nope', 'revision': 1}, timeout=5).status_code == 400
        assert requests.post(base + '/api/projects', json={'action': 'delete', 'revision': 1, 'id': 'x'},
                             headers={'Origin': 'https://other.example'}, timeout=5).status_code == 403
        page = requests.get(base + '/project?id=' + created.json()['project'], timeout=5)
        assert page.status_code == 200 and 'project.js' in page.text
        assert requests.get(base + '/studio-assets/project.js', timeout=5).status_code == 200
        events = (root / 'output/application-events.jsonl').read_text(encoding='utf-8')
        assert '"project_created"' in events and 'Курс' not in events
    finally:
        server.shutdown()
        server.server_close()
        thread.join()


def test_catalogue_shows_project_row_instead_of_its_parts(library):
    from video_descriptor.library import library_page
    root, (a, b, _) = library
    change(root, {'action': 'create', 'revision': 0, 'title': 'Курс <AWS>', 'videos': [a, b]})
    page = library_page(root / 'output')
    assert 'Курс &lt;AWS&gt;' in page and '/project?id=' in page
    assert 'Проект · 2 части' in page and '20 мин' in page
    assert page.count('<article class="record-row">') == 2
    assert 'a' * 32 + '.mp4' not in page and 'c' * 32 + '.mp4' in page
