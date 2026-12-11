"""Projects: ordered groups of recordings, stored apart from the recordings themselves.

A project only references recordings by their source file. Adding, reordering or
excluding a part rewrites ``output/projects.json`` and never touches a recording's
source, transcript, versions or edits. Part paths are JSON values under the
``video`` key, so moving the records folder rewrites them with the other paths.
"""

import os
import threading
import time
import uuid
from pathlib import Path
from urllib.parse import urlencode

from .action_history import record
from .editor import EditConflict
from .jobs import read_json, write_json

LOCK = threading.Lock()
MAX_PARTS = 200
KINDS = ('Конспект и перевод', 'Конспект', 'Статья', 'Участники', 'Перевод')


def _path(root):
    return Path(root) / 'output' / 'projects.json'


def source_key(root, video):
    """One spelling of a recording's source path for comparison and storage."""
    if not isinstance(video, str) or not video:
        return ''
    path = Path(video)
    if not path.is_absolute():
        path = Path(root) / path
    return str(path.resolve())


def _load(root):
    value = read_json(_path(root), {})
    if not isinstance(value, dict):
        value = {}
    projects = [item for item in value.get('projects', []) if isinstance(item, dict)
                and isinstance(item.get('id'), str) and isinstance(item.get('parts'), list)]
    revision = value.get('revision')
    return {'revision': revision if type(revision) is int and revision >= 0 else 0, 'projects': projects}


def _duration(manifest):
    value = manifest.get('processed_duration') if isinstance(manifest, dict) else None
    return value if isinstance(value, (int, float)) and not isinstance(value, bool) and value > 0 else None


def _plain_title(title):
    for kind in KINDS:
        if title.startswith(kind + ' · '):
            return title[len(kind) + 3:]
    return title


def recordings(root):
    """Recordings known to the library, keyed by source path: newest job wins, as in the list."""
    root = Path(root)
    output = root / 'output'
    titles = read_json(output / 'lecture-titles.json', {})
    titles = titles if isinstance(titles, dict) else {}
    found = {}
    for path in (output / 'jobs').glob('*/job.json'):
        job = read_json(path, {})
        if not isinstance(job, dict) or job.get('status') == 'deleted' or not isinstance(job.get('id'), str):
            continue
        key = source_key(root, job.get('video'))
        created = job.get('created') if isinstance(job.get('created'), (int, float)) else 0
        if not key or (key in found and found[key]['created'] >= created):
            continue
        folder = job.get('folder') if isinstance(job.get('folder'), str) and Path(job['folder']).name == job['folder'] else ''
        manifest = read_json(output / folder / 'manifest.json', {}) if folder else {}
        title = titles.get(job.get('video')) or _plain_title(job.get('title') or '')
        found[key] = {'video': key, 'job': job['id'], 'folder': folder, 'created': created,
                      'filename': job.get('filename') or Path(key).name, 'name': title or job.get('filename') or Path(key).name,
                      'duration': _duration(manifest), 'status': job.get('status', ''),
                      'url': '/create?' + urlencode({'job': job['id']})}
    for path in output.glob('*/manifest.json'):
        manifest = read_json(path, {})
        if not isinstance(manifest, dict):
            continue
        key = source_key(root, manifest.get('video'))
        if not key or key in found:
            continue
        title = titles.get(manifest.get('video')) or ''
        found[key] = {'video': key, 'job': '', 'folder': path.parent.name, 'created': path.stat().st_mtime,
                      'filename': Path(key).name, 'name': title or Path(key).name,
                      'duration': _duration(manifest), 'status': 'done',
                      'url': '/create?' + urlencode({'folder': path.parent.name})}
    return found


def _view(root, data):
    known = recordings(root)
    members = set()
    projects = []
    for project in data['projects']:
        parts = []
        for part in project['parts']:
            key = source_key(root, part.get('video') if isinstance(part, dict) else None)
            if not key:
                continue
            members.add(key)
            info = known.get(key)
            parts.append({**info, 'available': True} if info else
                         {'video': key, 'available': False, 'filename': Path(key).name, 'name': Path(key).name})
        projects.append({'id': project['id'], 'title': project.get('title', ''),
                         'created': project.get('created', 0), 'parts': parts,
                         'duration': sum(part.get('duration') or 0 for part in parts) or None})
    available = sorted((info for key, info in known.items() if key not in members),
                       key=lambda item: item['created'], reverse=True)
    return {'revision': data['revision'], 'projects': projects, 'available': available}


def state(root):
    return _view(root, _load(root))


def membership(root, data=None):
    """Source path → project id, for marking library rows."""
    data = data or _load(root)
    return {source_key(root, part.get('video')): project['id'] for project in data['projects']
            for part in project['parts'] if isinstance(part, dict) and source_key(root, part.get('video'))}


def _title(value):
    if not isinstance(value, str):
        raise TypeError('Название должно быть текстом')
    value = ' '.join(value.split())
    if not value:
        raise ValueError('Введите название проекта')
    if len(value) > 200:
        raise ValueError('Название — до 200 символов')
    return value


def _videos(root, values, known):
    if not isinstance(values, list) or not all(isinstance(item, str) for item in values):
        raise TypeError('Ожидается список записей')
    keys = [source_key(root, item) for item in values]
    if len(set(keys)) != len(keys):
        raise ValueError('Запись указана дважды')
    for key in keys:
        if key not in known:
            raise ValueError('Запись не найдена')
    return keys


def _project(data, ident):
    project = next((item for item in data['projects'] if item['id'] == ident), None)
    if project is None:
        raise ValueError('Проект не найден')
    return project


def change(root, value):
    """Apply one project action under the stored revision; returns the new state."""
    if not isinstance(value, dict):
        raise TypeError('Ожидается действие с проектом')
    action = value.get('action')
    if action not in {'create', 'rename', 'add', 'remove', 'order', 'delete'}:
        raise ValueError('Неизвестное действие с проектом')
    root = Path(root)
    with LOCK:
        data = _load(root)
        if value.get('revision') != data['revision']:
            raise EditConflict('Проекты изменены в другом окне. Обновите страницу и повторите.')
        if action == 'create':
            known = recordings(root)
            keys = _videos(root, value.get('videos', []), known)
            taken = membership(root, data)
            if any(key in taken for key in keys):
                raise ValueError('Запись уже входит в другой проект')
            project = {'id': uuid.uuid4().hex, 'title': _title(value.get('title')), 'created': time.time(),
                       'parts': [{'video': key} for key in keys]}
            data['projects'].append(project)
        else:
            project = _project(data, value.get('id'))
            parts = [source_key(root, part.get('video')) for part in project['parts'] if isinstance(part, dict)]
            if action == 'rename':
                project['title'] = _title(value.get('title'))
            elif action == 'add':
                keys = _videos(root, value.get('videos'), recordings(root))
                if not keys:
                    raise ValueError('Выберите записи')
                taken = membership(root, data)
                if any(key in taken for key in keys):
                    raise ValueError('Запись уже входит в проект')
                if len(parts) + len(keys) > MAX_PARTS:
                    raise ValueError(f'В проекте — до {MAX_PARTS} частей')
                project['parts'] = [{'video': key} for key in parts + keys]
            elif action == 'remove':
                key = source_key(root, value.get('video'))
                if key not in parts:
                    raise ValueError('Запись не входит в проект')
                project['parts'] = [{'video': item} for item in parts if item != key]
            elif action == 'order':
                order = value.get('videos')
                if not isinstance(order, list) or not all(isinstance(item, str) for item in order):
                    raise TypeError('Ожидается порядок частей')
                keys = [source_key(root, item) for item in order]
                if sorted(keys) != sorted(parts) or len(set(keys)) != len(keys):
                    raise ValueError('Состав проекта изменился. Обновите страницу и повторите.')
                project['parts'] = [{'video': key} for key in keys]
            else:
                data['projects'] = [item for item in data['projects'] if item is not project]
        data['revision'] += 1
        write_json(_path(root), data)
    record({'create': 'project_created', 'delete': 'project_deleted'}.get(action, 'project_changed'),
           path=os.getenv('VIDEO_DESCRIPTOR_EVENTS') or root / 'output' / 'application-events.jsonl',
           stage='project', task=action, status='done')
    result = state(root)
    result['project'] = None if action == 'delete' else project['id']
    return result
