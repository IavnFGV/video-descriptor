"""Isolated Windows Edge scenario for /project?view=lecture (issue #39)."""

import json
import os
import socket
import subprocess
import sys
import tempfile
import threading
import wave
from functools import partial
from http.server import ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / 'windows-app/sandbox'))
from acceptance_ui import CDP, read_http, wait_for

from video_descriptor.jobs import write_json
from video_descriptor.projects import change
from video_descriptor.serve import RangeRequestHandler

EDGE = Path(r'C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe')
OUT = ROOT / 'windows-app/runtime/issue39-ui'


def part(root, letter, seconds, rows, title, *, created):
    ident = letter * 32
    name = f'part-{letter}'
    source = root / 'data/uploads' / ident / f'{name}.wav'
    source.parent.mkdir(parents=True)
    with wave.open(str(source), 'wb') as stream:
        stream.setparams((1, 1, 8000, 0, 'NONE', 'not compressed'))
        stream.writeframes(b'\x80' * round(seconds * 8000))
    folder = root / 'output' / name
    folder.mkdir(parents=True)
    (root / 'output/jobs' / ident).mkdir(parents=True)
    write_json(folder / 'manifest.json', {'video': str(source), 'start': 0, 'duration': None, 'processed_duration': 99})
    write_json(folder / 'speech.json', {'status': 'done', 'segments': rows, 'duration': seconds, 'language': 'ru'})
    write_json(folder / 'transcript.json', rows)
    write_json(root / 'output/jobs' / ident / 'job.json', {
        'id': ident, 'video': str(source), 'filename': source.name, 'title': title,
        'status': 'done', 'folder': name, 'created': created
    })
    return source, folder


def reply(ident, start, end, text):
    return {'id': ident, 'start': start, 'end': end, 'text': text, 'speaker': 'SPEAKER_00'}


def create_project(root, videos, title, revision):
    return change(root, {'action': 'create', 'title': title, 'revision': revision, 'videos': list(map(str, videos))})['project']


def key(c, name, modifiers=0, code=''):
    for action in ('keyDown', 'keyUp'):
        c.call('Input.dispatchKeyEvent', type=action, key=name, code=code, modifiers=modifiers)


def viewport(c, width):
    c.call('Emulation.setDeviceMetricsOverride', width=width, height=900, deviceScaleFactor=1, mobile=False)
    assert c.evaluate('document.documentElement.scrollWidth <= innerWidth')


def scenario(c, base, root):
    first, first_folder = part(root, 'a', 2.5, [reply('a1', 0, 1, 'Лекция начинается. Обсудим расчёты.'),
                                               reply('a2', 1, 2, 'Проверьте исходные данные.')], 'Введение', created=1)
    second, second_folder = part(root, 'b', 5, [reply('b1', 0, 1, 'Расчеты продолжаются во второй части.'),
                                                reply('b2', 1.5, -1, 'Реплика без конца.'),
                                                reply('b3', 3, 4, 'Подведём итоги.')], 'Практическая часть', created=2)
    project = create_project(root, [first, second], 'Лекция о проверке расчётов', 0)
    page = f'{base}/project?id={project}'
    files = [first_folder / name for name in ('manifest.json', 'speech.json', 'transcript.json')]
    files += [second_folder / name for name in ('manifest.json', 'speech.json', 'transcript.json')]
    original = {file: file.read_bytes() for file in files}
    c.call('Page.navigate', url=page)
    wait_for(lambda: c.evaluate('document.querySelector("#project-view")?.hidden === false'), timeout=10)
    assert c.evaluate('!document.querySelector("#project-parts").hidden')
    key(c, 'а', modifiers=2, code='KeyF')
    wait_for(lambda: c.evaluate('document.activeElement?.id === "lecture-query"'), timeout=10)
    assert 'Часть 2 из 2 · 00:00:02' in c.visible_text('.lecture-part-section:nth-child(2) header')
    assert c.visible_text('[data-lecture-reply="3"] .lecture-stamp') == '00:00:04'
    assert c.visible_text('.lecture-open-end') == 'Конец неизвестен'
    assert 'без времени конца — 1' in c.visible_text('#lecture-export-note')
    c.fill('#lecture-query', 'РАСЧЁТЫ')
    wait_for(lambda: c.visible_text('#lecture-count') == 'Реплика 1 из 2')
    key(c, 'Enter')
    wait_for(lambda: c.visible_text('#lecture-count') == 'Реплика 2 из 2')
    assert c.visible_text('.lecture-part-section:nth-child(2) mark').lower() == 'расчеты'
    for width in (1440, 1000):
        viewport(c, width)
        c.screenshot(OUT / f'lecture-{width}.png')

    c.click('[data-lecture-reply="0"] [data-lecture-play]')
    wait_for(lambda: c.evaluate('''(() => {
        const player = document.querySelector('#lecture-media audio');
        return player?.src.endsWith('part-b.wav') && !player.paused && player.currentTime > .05;
    })()'''), timeout=10)
    c.click('[data-lecture-reply="0"] [data-lecture-play]')
    c.click('[data-lecture-reply="3"] [data-lecture-play]')
    wait_for(lambda: c.evaluate('''(() => {
        const player = document.querySelector('#lecture-media audio');
        return player?.src.endsWith('part-b.wav') && !player.paused && player.currentTime >= 1.5;
    })()'''), timeout=10)
    c.evaluate("document.querySelector('#lecture-media audio').pause()")
    assert original == {file: file.read_bytes() for file in files}

    c.click('[data-lecture-reply="3"] [data-lecture-edit]')
    c.fill('#lecture-edit-text', 'Исправленная реплика без конца.')
    c.click('#lecture-edit-save')
    wait_for(lambda: 'Реплика сохранена' in c.visible_text('#lecture-status'))
    assert 'Исправленная реплика' in c.visible_text('[data-lecture-reply="3"]')
    assert not (first_folder / 'transcript-edits.json').exists()
    overlay = second_folder / 'transcript-edits.json'
    saved = json.loads(overlay.read_text(encoding='utf-8'))['segments'][1]
    assert saved == reply('b2', 1.5, -1, 'Исправленная реплика без конца.')
    assert original == {file: file.read_bytes() for file in files}

    c.click('[data-lecture-reply="3"] [data-lecture-edit]')
    c.fill('#lecture-edit-text', 'Мой несохранённый черновик.')
    concurrent = c.evaluate(f'''(async () => {{
        const {{parts}} = await fetch('/api/project-lecture?id={project}').then(r=>r.json());
        const result = parts[1].result;
        const response = await fetch('/api/speech-edit', {{method:'POST', headers:{{'Content-Type':'application/json'}},
          body:JSON.stringify({{folder:result.folder, revision:result.edit_revision, index:0, action:'edit',
            speaker:'SPEAKER_00', text:'Эта строка обновлена в другом окне.'}})}});
        return response.status;
    }})()''')
    assert concurrent == 200
    current = overlay.read_bytes()
    c.click('#lecture-edit-save')
    wait_for(lambda: 'Реплики изменились' in c.visible_text('#lecture-edit-status'))
    assert c.evaluate('document.querySelector("#lecture-edit-text").value') == 'Мой несохранённый черновик.'
    assert overlay.read_bytes() == current
    c.screenshot(OUT / 'lecture-conflict-1000.png')
    c.click('#lecture-edit-cancel')
    wait_for(lambda: c.evaluate('!!document.querySelector("dialog[open] [data-keep-editing]")'))
    c.click('[data-discard]')
    wait_for(lambda: c.evaluate('!document.querySelector("#lecture-edit").open'))
    c.click('#lecture-refresh')
    wait_for(lambda: 'в другом окне' in c.visible_text('[data-lecture-reply="2"]'))

    # Stub only the clipboard to avoid changing the host clipboard.
    c.evaluate('''Object.defineProperty(navigator,'clipboard',{value:{writeText:async text=>{window.copied=text}}})''')
    c.click('#lecture-export summary')
    c.click('#lecture-copy-ai')
    wait_for(lambda: 'скопирован' in c.visible_text('#lecture-status'))
    text = c.evaluate('window.copied')
    assert all(value in text for value in ('Введение', 'Практическая часть', 'Исправленная реплика без конца.'))
    assert c.evaluate('''Promise.all([...document.querySelectorAll('[data-lecture-export]')].map(async link => {
        const response = await fetch(link.href);
        return response.ok && response.headers.get('Content-Disposition').startsWith('attachment');
    })).then(results => results.every(Boolean))''')

    # Missing second file stops playback; missing first file leaves later replies on local time.
    second.unlink()
    c.click('#lecture-refresh')
    wait_for(lambda: 'файл записи не найден' in c.visible_text('.lecture-part-section:nth-child(2)'))
    c.click('[data-lecture-reply="0"] [data-lecture-play]')
    wait_for(lambda: 'Часть 2 из 2: файл недоступен' in c.visible_text('#lecture-player-status'), timeout=10)
    first.unlink()
    c.click('#lecture-refresh')
    wait_for(lambda: 'Общее время неизвестно' in c.visible_text('.lecture-part-section:nth-child(2) header'))
    assert c.visible_text('[data-lecture-reply="3"] .lecture-stamp') == '00:00:01'
    assert 'с неизвестным общим временем — 2' in c.visible_text('#lecture-export-note')
    c.screenshot(OUT / 'lecture-missing-1000.png')
    assert c.evaluate('window.uiErrors') == []


def large_project(c, base, root):
    sources = []
    for letter, unique in [('c', 'Первое совпадение'), ('d', 'Последнее совпадение')]:
        rows = [reply(f'{letter}{i}', i / 2, (i + 1) / 2, f'Реплика {i} о ходе лекции.') for i in range(2500)]
        rows[0 if letter == 'c' else -1]['text'] = unique
        source, _ = part(root, letter, 1250, rows, f'Часть {letter}', created=3)
        sources.append(source)
    project = create_project(root, sources, 'Длинная лекция', 1)
    c.call('Page.navigate', url=f'{base}/project?id={project}&view=lecture')
    wait_for(lambda: c.evaluate('document.querySelectorAll("[data-lecture-reply]").length === 5000'), timeout=15)
    c.fill('#lecture-query', 'совпадение')
    wait_for(lambda: c.visible_text('#lecture-count') == 'Реплика 1 из 2', timeout=3)
    c.click('#lecture-next')
    wait_for(lambda: c.visible_text('#lecture-count') == 'Реплика 2 из 2', timeout=3)
    assert c.visible_text('[data-lecture-reply="4999"] mark') == 'совпадение'
    assert c.evaluate('''(() => {
        const row = document.querySelector('[data-lecture-reply="4999"]').getBoundingClientRect();
        const feed = document.querySelector('#lecture-feed').getBoundingClientRect();
        return row.top < feed.bottom && row.bottom > feed.top;
    })()''')
    assert c.evaluate('window.uiErrors') == []


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='workspace-', dir=OUT, ignore_cleanup_errors=True) as temporary:
        root = Path(temporary)
        os.environ['VIDEO_DESCRIPTOR_EVENTS'] = str(root / 'events.jsonl')
        os.environ['VIDEO_DESCRIPTOR_WORKSPACE'] = str(root)
        with ThreadingHTTPServer(('127.0.0.1', 0), partial(RangeRequestHandler, directory=str(root))) as server:
            threading.Thread(target=server.serve_forever, daemon=True).start()
            with socket.socket() as probe:
                probe.bind(('127.0.0.1', 0))
                debug_port = probe.getsockname()[1]
            child = None
            c = None
            try:
                child = subprocess.Popen([str(EDGE), '--headless=new', '--disable-gpu', '--no-first-run',
                                          f'--user-data-dir={root / "edge"}', f'--remote-debugging-port={debug_port}',
                                          'about:blank'], creationflags=0x08000000,
                                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                tabs = wait_for(lambda: json.loads(read_http(f'http://127.0.0.1:{debug_port}/json/list')), timeout=20)
                c = CDP(next(tab for tab in tabs if tab.get('type') == 'page')['webSocketDebuggerUrl'])
                c.call('Page.enable')
                c.call('Page.addScriptToEvaluateOnNewDocument', source='''
                    window.uiErrors = [];
                    addEventListener('error', event => { if (event.message) uiErrors.push(event.message); });
                    addEventListener('unhandledrejection', event => uiErrors.push(String(event.reason)));
                ''')
                viewport(c, 1440)
                base = f'http://127.0.0.1:{server.server_port}'
                scenario(c, base, root)
                large_project(c, base, root)
                print('PASS: lecture playback, search, exports, missing file, edits, conflict and 5000 replies.')
            finally:
                if c:
                    c.sock.close()
                if child and child.poll() is None:
                    subprocess.run(['taskkill', '/PID', str(child.pid), '/T', '/F'], timeout=15, check=False,
                                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                    child.wait(timeout=15)
                server.shutdown()


if __name__ == '__main__':
    main()
