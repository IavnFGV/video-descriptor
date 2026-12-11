"""Fixture screenshots of every desktop screen for visual review.

PYTHONUTF8=1 python scripts/ui-screenshots.py OUTPUT_DIR [--widths 1000 1600] [--pages records workspace] [--preparing]

Starts the shared server over a temporary workspace with synthetic recordings and
native fixtures, opens headless Edge and saves full-page PNGs of the library, new
record, each settings section, diagnostics, the catalogue and each tab of an open
recording. --preparing shows recognition still loading (header indicator and the
notice on «Новая запись»). Writes report.json with horizontal overflow and page errors per shot.
No services, models, user records or network are used; the workspace is deleted.
"""
import argparse
import json
import socket
import subprocess
import sys
import tempfile
import threading
import time
from functools import partial
from http.server import ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / 'scripts'))
sys.path.insert(0, str(ROOT / 'windows-app/sandbox'))
from acceptance_ui import CDP, read_http, wait_for
from desktop_design_checks import native_fixture

from video_descriptor import construction, live, serve
from video_descriptor.jobs import write_json
from video_descriptor.models import Source
from video_descriptor.report import render

EDGE = r'C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe'
PAGE_SCRIPT = """window.uiErrors=[];addEventListener('error',e=>uiErrors.push(String(e.message)));
addEventListener('unhandledrejection',e=>uiErrors.push('rejection: '+(e.reason&&e.reason.message||e.reason)));
Object.defineProperties(HTMLMediaElement.prototype,{readyState:{get:()=>2},duration:{get:()=>2400}});
HTMLMediaElement.prototype.load=function(){};"""
PROJECT = '9' * 32
TEXT = ['Сегодня обсудим план запуска и сроки.', 'Начнём с того, что уже готово к релизу.',
        'Остались вопросы по дизайну настроек.', 'Предлагаю закончить черновик к пятнице.']


def fixture_video(path, index):
    """A short synthetic clip so library posters render; plain bytes when FFmpeg is absent."""
    from video_descriptor.media import run
    pattern = ['testsrc2', 'smptebars', 'rgbtestsrc', 'testsrc', 'pal75bars', 'yuvtestsrc'][index % 6]
    try:
        run(['ffmpeg', '-y', '-v', 'error', '-f', 'lavfi', '-i', f'{pattern}=size=320x180:rate=5:duration=6',
             '-pix_fmt', 'yuv420p', str(path)])
    except RuntimeError:
        path.write_bytes(b'fixture')


def build_workspace(root):
    video = root / 'data/meeting.mp4'
    video.parent.mkdir(parents=True)
    video.write_bytes(b'fixture')
    rows = [{'id': f's{i}', 'start': i * 30, 'end': i * 30 + 28, 'text': TEXT[i % len(TEXT)],
             'speaker': 'speaker_1' if i % 3 else 'speaker_2'} for i in range(40)]

    def recording(name, kind, video):
        folder = root / 'output' / name
        folder.mkdir(parents=True)
        if name in {'original-b', 'original-1'}:
            transcript = [{**rows[0], 'text': 'Для запуска подготовим отдельный график и сверим сроки.'}, *rows[1:]]
        else:
            transcript = rows
        write_json(folder / 'manifest.json', {'video': str(video), 'processed_duration': 1968})
        write_json(folder / 'speech.json', {'folder': name, 'status': 'done', 'engine': 'whisper-local',
                                            'segments': transcript, 'speaker_names': {'speaker_1': 'Анна', 'speaker_2': 'Олег'},
                                            'unresolved': []})
        write_json(folder / 'transcript.json', transcript)
        write_json(folder / 'translations.json', {})
        write_json(folder / 'frames.json', [])
        if kind:
            write_json(folder / 'construction-settings.json',
                       construction.validate({'model': 'qwen3.5:9b', 'result_kind': kind}))
            write_json(folder / 'notes.json', {'notes': [], 'sections': []})
            render(folder, video, [Source(**{k: v for k, v in row.items() if k != 'speaker'}) for row in rows], [])
            (folder / 'notes.user.md').write_text(
                '## [00:00:00] План запуска\n\nСроки и готовность.\n\n## [00:02:00] Настройки\n\nЧерновик к пятнице.\n',
                encoding='utf-8')

    now = time.time()
    jobs = [('a' * 32, 'Планёрка команды', 'notes-a', 'done', 'postprocess', 'notes', now - 3600),
            ('b' * 32, 'Интервью с заказчиком', 'original', 'done', 'audio', 'speech', now - 86400 * 2),
            ('c' * 32, 'Созвон по дизайну', 'article-a', 'done', 'postprocess', 'article', now - 86400 * 5),
            ('d' * 32, 'Лекция про релизы', 'original', 'running', 'audio', 'speech', now - 600),
            ('e' * 32, 'Демо для партнёров', 'original', 'error', 'audio', 'speech', now - 86400 * 9),
            ('f' * 32, 'Ретро за ноябрь', 'original', 'queued', 'audio', 'speech', now - 60),
            ('1' * 32, 'Курс AWS, часть 1', 'original', 'done', 'audio', 'speech', now - 86400 * 3),
            ('2' * 32, 'Курс AWS, часть 2', 'original', 'done', 'audio', 'speech', now - 86400 * 3 + 3600)]
    for index, (ident, title, folder, status, mode, task, created) in enumerate(jobs):
        folder = f'{folder}-{ident[0]}'
        video = root / f'data/{title}.mp4'
        fixture_video(video, index)
        recording(folder, {'notes': 'notes', 'article': 'article'}.get(task, '') if status == 'done' else '', video)
        job_folder = root / 'output/jobs' / ident
        job_folder.mkdir(parents=True)
        write_json(job_folder / 'job.json', {
            'id': ident, 'video': str(video), 'filename': video.name, 'title': title, 'folder': folder,
            'status': status, 'mode': mode, 'task': task, 'created': created,
            'finished': created + 900 if status == 'done' else None,
            'error': 'Распознавание остановилось на 12:40.' if status == 'error' else None})
    # Two recordings of one lecture form a project; the library shows one project row for them.
    write_json(root / 'output/projects.json', {'revision': 1, 'projects': [{
        'id': PROJECT, 'title': 'Курс AWS', 'created': now - 86400 * 3,
        'parts': [{'video': str((root / f'data/Курс AWS, часть {n}.mp4').resolve())} for n in (1, 2)]}]})
    return 'a' * 32


def start_server(root, preparing=False):
    live.active_video = lambda _: False
    serve.start_worker = lambda *_: None

    class Handler(serve.RangeRequestHandler):
        def do_GET(self):
            path = urlsplit(self.path).path
            fixture = native_fixture(path)
            if fixture is not None and preparing and path == '/api/doctor':
                fixture['compute'].update(selected=None, preparing=True, preparing_since=time.time() - 24,
                                          preparing_device='NPU', preparing_fallback=False)
                for cap in fixture['compute']['capabilities'].values():
                    cap['ready'] = False
            if fixture is not None:
                return self.json_response(200, fixture)
            name = {'/': 'index.html', '/native.js': 'app.js', '/native.css': 'app.css', '/updates.js': 'updates.js'}.get(path)
            if name:
                body = (ROOT / 'windows-app/ui' / name).read_bytes()
                kind = {'html': 'text/html', 'js': 'text/javascript', 'css': 'text/css'}[name.rsplit('.', 1)[1]]
                self.send_response(200)
                self.send_header('Content-Type', kind + '; charset=utf-8')
                self.end_headers()
                self.wfile.write(body)
                return
            return super().do_GET()

        def do_POST(self):
            # Screens are only looked at; mutations are refused without touching files.
            if urlsplit(self.path).path == '/api/notes-export/docx':
                return super().do_POST()
            return self.json_response(409, {'error': 'Скриншоты: изменения отключены'})

        def log_message(self, format, *args):
            pass

    server = ThreadingHTTPServer(('127.0.0.1', 0), partial(Handler, directory=str(root)))
    server.handle_error = lambda *_: None  # the browser aborts media requests on navigation
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server


def close_edge(child, c):
    if c is not None:
        # Close the temporary profile and child processes before teardown.
        try:
            c.call('Browser.close')
        except OSError:
            pass
        finally:
            c.sock.close()
    try:
        child.wait(timeout=5)
    except subprocess.TimeoutExpired:
        # Edge can wait on a renderer even after the browser is told to close.
        # Scope the fallback to this fixture's process tree, never the user's browser.
        subprocess.run(['taskkill', '/PID', str(child.pid), '/T', '/F'], timeout=20,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=False)
        child.wait(timeout=20)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('output', type=Path)
    parser.add_argument('--widths', type=int, nargs='+', default=[1000, 1600])
    parser.add_argument('--preparing', action='store_true', help='recognition model still loading')
    parser.add_argument('--pages', nargs='+', help='only these page names (records, new, settings, diagnostics, create, catalogue, project, project-new, project-part, workspace)')
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    report = {}
    with tempfile.TemporaryDirectory(prefix='vd-shots-', ignore_cleanup_errors=True) as temporary:
        root = Path(temporary)
        job = build_workspace(root / 'ws')
        server = start_server(root / 'ws', args.preparing)
        base = f'http://127.0.0.1:{server.server_port}'
        with socket.socket() as probe:
            probe.bind(('127.0.0.1', 0))
            debug = probe.getsockname()[1]
        child = subprocess.Popen([EDGE, '--headless=new', '--disable-gpu', '--no-first-run', '--hide-scrollbars',
                                  f'--user-data-dir={root / "edge"}', f'--remote-debugging-port={debug}', 'about:blank'],
                                  creationflags=0x08000000, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        c = None
        try:
            tabs = wait_for(lambda: json.loads(read_http(f'http://127.0.0.1:{debug}/json/list')), timeout=30)
            c = CDP(next(t for t in tabs if t.get('type') == 'page')['webSocketDebuggerUrl'])
            c.call('Page.enable')
            c.call('Page.addScriptToEvaluateOnNewDocument', source=PAGE_SCRIPT)
            pages = [('records', '/#records', None), ('new', '/#new', None),
                     ('settings', '/#settings', '#desktop-settings-index [role=tab]'),
                     ('diagnostics', '/#diagnostics', None), ('create', '/create', None),
                     ('catalogue', '/output/', None),
                     ('project', f'/project?id={PROJECT}', None), ('project-new', '/project', None),
                     ('project-part', '/create?job=' + '2' * 32, None),
                     ('article-export', '/create?job=' + 'c' * 32 + '&material=article', None),
                     ('workspace', f'/create?job={job}', '#workspace-tabs [role=tab]')]
            pages = [page for page in pages if not args.pages or page[0] in args.pages]
            for width in args.widths:
                for name, path, tab_selector in pages:
                    metrics(c, width, 900)
                    c.call('Page.navigate', url=base + path)
                    time.sleep(2.5)
                    shot(c, args.output, f'{name}-{width}', report, width)
                    if name in {'records', 'catalogue'}:
                        c.evaluate('''(()=>{const q=document.querySelector('#records-search');q.value='график';
                            q.dispatchEvent(new Event('input'))})()''')
                        wait_for(lambda: c.evaluate("document.querySelector('#transcript-search-results mark')?.textContent === 'график'"))
                        shot(c, args.output, f'{name}-search-{width}', report, width, 'Найдено в тексте')
                    count = c.evaluate(f'document.querySelectorAll({json.dumps(tab_selector)}).length') if tab_selector else 0
                    for index in range(count or 0):
                        label = c.evaluate(f'''(()=>{{const t=document.querySelectorAll({json.dumps(tab_selector)})[{index}];
                            t.click();return t.textContent.trim()}})()''')
                        time.sleep(0.8)
                        shot(c, args.output, f'{name}-{index + 1}-{width}', report, width, label)
                    if name == 'workspace':
                        # Find and replace bar over the transcript with highlighted matches.
                        c.evaluate('''(()=>{document.querySelector('#workspace-tab-transcript').click();transcriptFind.open(true);
                            const q=document.querySelector('#find-query');q.value='план';q.dispatchEvent(new Event('input'));
                            document.querySelector('#find-replacement').value='график'})()''')
                        time.sleep(0.5)
                        shot(c, args.output, f'{name}-find-{width}', report, width, 'Найти и заменить')
                    if name in ('workspace', 'article-export'):
                        c.click('#workspace-tab-' + ('notes' if name == 'workspace' else 'article'))
                        wait_for(lambda: c.evaluate("!!document.querySelector('#report-editor')?.contentDocument?.querySelector('#download-docx')"), timeout=10)
                        c.evaluate("document.querySelector('#report-editor').contentDocument.querySelector('.notes-export').open = true")
                        time.sleep(0.5)
                        shot(c, args.output, f'{name}-menu-{width}', report, width, 'Экспорт')
        finally:
            try:
                close_edge(child, c)
            finally:
                server.shutdown()
                server.server_close()
    (args.output / 'report.json').write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding='utf-8')
    problems = {name: value for name, value in report.items() if value['overflow'] or value['errors']}
    sys.stdout.buffer.write((json.dumps({'shots': len(report), 'problems': problems}, ensure_ascii=False, indent=1) + '\n').encode())


def metrics(c, width, height):
    c.call('Emulation.setDeviceMetricsOverride', width=width, height=height, deviceScaleFactor=1, mobile=False)


def shot(c, output, name, report, width, label=''):
    full = c.evaluate('Math.max(document.documentElement.scrollHeight, document.body?.scrollHeight||0)') or 900
    metrics(c, width, max(900, min(int(full), 3000)))
    time.sleep(0.3)
    c.screenshot(output / f'{name}.png')
    report[name] = {'label': label, 'errors': c.evaluate('window.uiErrors.splice(0)'),
                    'overflow': c.evaluate('''[...document.querySelectorAll('body *')].filter(e=>e.checkVisibility()
                        && e.getBoundingClientRect().right>innerWidth+1 && !e.closest('[hidden],dialog:not([open])'))
                        .slice(0,5).map(e=>e.id||e.className||e.tagName)''')}
    metrics(c, width, 900)


if __name__ == '__main__':
    main()
