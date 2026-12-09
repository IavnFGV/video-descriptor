import json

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
