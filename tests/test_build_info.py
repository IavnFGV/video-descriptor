import importlib.util
import io
import json
import subprocess
from pathlib import Path

from video_descriptor import build_info, jobs

ROOT = Path(__file__).resolve().parents[1]


def test_packaged_identity_and_source_use_release_tag_and_commit(tmp_path):
    (tmp_path / 'build-info.json').write_text(json.dumps({'version': '0.9.6', 'build': 18, 'commit': 'B' * 40}))
    assert build_info.identity(tmp_path) == {'version': '0.9.6', 'build': 18, 'commit': 'b' * 40, 'packaged': True}
    assert build_info.source(tmp_path) == {'repo': 'IavnFGV/video-descriptor', 'ref': 'v0.9.6-build.0018',
                                           'commit': 'b' * 40}
    other = tmp_path / 'other'
    other.mkdir()
    (other / 'build-info.json').write_text(json.dumps({'version': '0.9.6', 'build': 7, 'commit': 'dirty'}))
    assert build_info.source(other) == {'repo': 'IavnFGV/video-descriptor', 'ref': 'v0.9.6-build.0007'}


def test_source_checkout_reads_tracked_files_and_omits_source_without_git(tmp_path):
    (tmp_path / 'windows-app').mkdir()
    (tmp_path / 'windows-app/release-inputs.json').write_text(json.dumps({'version': '0.9.6'}))
    (tmp_path / 'BUILD').write_text('0016\n')
    assert build_info.identity(tmp_path) == {'version': '0.9.6', 'build': 16, 'commit': None, 'packaged': False}
    assert build_info.job_fields(tmp_path) == {'app_version': '0.9.6', 'app_build': 16}
    assert build_info.source(tmp_path) is None


def test_source_checkout_reports_branch_and_commit():
    branch = subprocess.run(['git', '-C', str(ROOT), 'rev-parse', '--abbrev-ref', 'HEAD'],
                            capture_output=True, text=True, check=True).stdout.strip()
    value = build_info.source(ROOT)
    assert value['repo'] == 'IavnFGV/video-descriptor' and len(value['commit']) == 40
    assert value.get('ref') == (None if branch == 'HEAD' else branch)


def test_new_job_records_the_build_that_created_it(tmp_path, monkeypatch):
    monkeypatch.setattr(build_info, 'job_fields', lambda root=None: {'app_version': '0.9.6', 'app_build': 18})
    job = jobs.enqueue(tmp_path, io.BytesIO(b'a'), 1, 'a.mp4')
    stored = json.loads((tmp_path / 'output/jobs' / job['id'] / 'job.json').read_text(encoding='utf-8'))
    assert stored['app_version'] == '0.9.6' and stored['app_build'] == 18


def test_release_payload_build_info_keeps_commit_only_for_clean_checkout(tmp_path, monkeypatch):
    spec = importlib.util.spec_from_file_location('build_release_info', ROOT / 'windows-app/build_release.py')
    builder = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(builder)
    assert builder.build_info('0.9.6', 18, 'c' * 40) == {'version': '0.9.6', 'build': 18, 'commit': 'c' * 40}
    assert builder.build_info('0.9.6', 18, None) == {'version': '0.9.6', 'build': 18}
    replies = {'rev-parse': 'c' * 40 + '\n', 'status': ''}

    def run(command, **kwargs):
        return subprocess.CompletedProcess(command, 0, replies[command[3]], '')
    monkeypatch.setattr(builder.subprocess, 'run', run)
    assert builder.source_commit(tmp_path) == 'c' * 40
    replies['status'] = ' M windows-app/app.py\n'
    assert builder.source_commit(tmp_path) is None
