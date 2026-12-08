"""Which application build runs this code, and which source produced it.

A packaged release carries `build-info.json` at its root, written by
`windows-app/build_release.py` (version, build and the Git commit of a clean
build). A source checkout reads the tracked version/BUILD files instead.
"""
from __future__ import annotations

import json
import subprocess
from functools import lru_cache
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REPOSITORY = 'IavnFGV/video-descriptor'
COMMIT_LENGTH = 40


def _commit(value):
    value = str(value or '').strip().lower()
    return value if len(value) == COMMIT_LENGTH and all(c in '0123456789abcdef' for c in value) else None


@lru_cache(maxsize=1)
def identity(root=ROOT):
    """{'version', 'build', 'commit', 'packaged'}; unknown parts are None."""
    root = Path(root)
    try:
        packaged = json.loads((root / 'build-info.json').read_text(encoding='utf-8'))
    except (OSError, ValueError):
        packaged = None
    if isinstance(packaged, dict):
        build = packaged.get('build')
        return {'version': packaged.get('version') or None, 'build': build if type(build) is int else None,
                'commit': _commit(packaged.get('commit')), 'packaged': True}
    try:
        version = json.loads((root / 'windows-app/release-inputs.json').read_text(encoding='utf-8'))['version']
    except (OSError, ValueError, KeyError, TypeError):
        version = None
    try:
        build = int((root / 'BUILD').read_text(encoding='ascii').strip())
    except (OSError, ValueError):
        build = None
    return {'version': version, 'build': build, 'commit': None, 'packaged': False}


def job_fields(root=ROOT):
    """Fields stored in job.json at creation: the build that queued and runs the job."""
    current = identity(root)
    return {'app_version': current['version'], 'app_build': current['build']}


def tag(version, build):
    return f'v{version}-build.{build:04d}' if version and type(build) is int else None


def _git(root, *args):
    try:
        result = subprocess.run(['git', '-C', str(root), *args], capture_output=True, text=True,
                                timeout=5, check=False, stdin=subprocess.DEVNULL)
    except (OSError, subprocess.SubprocessError):
        return None
    return result.stdout.strip() if result.returncode == 0 else None


def source(root=ROOT):
    """Report Hub `source`: release tag (+commit) for a package, branch for a checkout, else None."""
    current = identity(root)
    if current['packaged']:
        ref = tag(current['version'], current['build'])
        if not ref and not current['commit']:
            return None
        value = {'repo': REPOSITORY}
        if ref:
            value['ref'] = ref
        if current['commit']:
            value['commit'] = current['commit']
        return value
    if not (Path(root) / '.git').exists():
        return None
    branch = _git(root, 'rev-parse', '--abbrev-ref', 'HEAD')
    commit = _commit(_git(root, 'rev-parse', 'HEAD'))
    value = {'repo': REPOSITORY}
    if branch and branch != 'HEAD':
        value['ref'] = branch
    if commit:
        value['commit'] = commit
    return value if len(value) > 1 else None
