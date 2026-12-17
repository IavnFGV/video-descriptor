"""Offline Edge/CDP check of the real problem-report dialog markup, CSS and JS."""
import json
import socket
import subprocess
import sys
import tempfile
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import psutil

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'windows-app/sandbox'))
from acceptance_ui import CDP, read_http, wait_for

ARCHIVE = r'C:\Users\fixture\Desktop\VideoDescriptor-report-20261208-120000.zip'


def main(screenshots=None):
    health = {'app': 'video-descriptor-windows', 'instance': 'test-instance', 'version': '0.9.6', 'build': 19,
              'report_send': False}
    updates = {'installed': {'version': '0.9.6', 'build': 19}, 'status': 'ok', 'update_available': False}
    calls = []
    replies = []

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            if self.path == '/health':
                body, kind = json.dumps(health).encode(), 'application/json'
            elif self.path == '/api/updates':
                body, kind = json.dumps(updates).encode(), 'application/json'
            elif self.path == '/studio-assets/desktop-shell.js':
                body, kind = (ROOT / 'video_descriptor/assets/desktop-shell.js').read_bytes(), 'text/javascript'
            else:
                name = {'/': 'index.html', '/native.css': 'app.css', '/updates.js': 'updates.js'}.get(self.path)
                if not name:
                    self.send_error(404)
                    return
                text = (ROOT / 'windows-app/ui' / name).read_text(encoding='utf-8')
                if name == 'index.html':
                    text = text.replace('<script src="/native.js">', '<script type="text/plain">')
                    text = text.replace('<script src="/studio-assets/speech-edit.js">', '<script type="text/plain">')
                body = text.encode()
                kind = {'html': 'text/html', 'css': 'text/css', 'js': 'text/javascript'}[name.rsplit('.', 1)[1]]
            self.send_response(200)
            self.send_header('Content-Type', kind + '; charset=utf-8')
            self.end_headers()
            self.wfile.write(body)

        def do_POST(self):
            assert self.headers.get('X-App-Instance') == 'test-instance'
            calls.append((self.path, json.loads(self.rfile.read(int(self.headers.get('Content-Length', 0))))))
            status, payload = replies.pop(0) if replies else (200, {'path': ARCHIVE})
            self.send_response(status)
            self.send_header('Content-Type', 'application/json')
            self.end_headers()
            self.wfile.write(json.dumps(payload).encode())

        def log_message(self, *args):
            pass

    with tempfile.TemporaryDirectory(prefix='vd-support-ui-') as temporary, ThreadingHTTPServer(('127.0.0.1', 0), Handler) as server:
        threading.Thread(target=server.serve_forever, daemon=True).start()
        with socket.socket() as probe:
            probe.bind(('127.0.0.1', 0))
            debug = probe.getsockname()[1]
        edge = r'C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe'
        child = subprocess.Popen([edge, '--headless=new', '--disable-gpu', '--no-first-run',
                                  f'--user-data-dir={temporary}/edge', f'--remote-debugging-port={debug}', 'about:blank'],
                                 stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        browser = psutil.Process(child.pid)
        try:
            tabs = wait_for(lambda: json.loads(read_http(f'http://127.0.0.1:{debug}/json/list')), timeout=30)
            c = CDP(next(tab for tab in tabs if tab.get('type') == 'page')['webSocketDebuggerUrl'])
            c.call('Page.enable')
            base = f'http://127.0.0.1:{server.server_port}/'

            def open_dialog():
                c.call('Page.navigate', url=base)
                wait_for(lambda: c.evaluate('!!document.querySelector("#support-report-open") && !document.querySelector("#support-report-open").hidden'))
                c.evaluate('document.querySelector("#desktop-help-menu").open=true')
                c.click('#support-report-open')
                assert c.evaluate('document.querySelector("#support-dialog").open && document.activeElement.id==="support-description"')

            def shot(name):
                if screenshots:
                    import base64
                    data = c.call('Page.captureScreenshot')['data']
                    (screenshots / name).write_bytes(base64.b64decode(data))

            def visible(selector):
                return c.evaluate(f'document.querySelector("{selector}").checkVisibility()')

            # A build without the token: only saving, as before.
            open_dialog()
            assert not visible('#support-send') and visible('#support-create') and visible('#support-save-help')
            assert not visible('#support-update')
            assert not visible('#support-send-help') and not visible('#support-reveal')
            assert c.evaluate('document.querySelector("#support-create").classList.contains("vd-button--primary")')
            c.evaluate('document.querySelector("#support-description").value="Сохранить"')
            c.click('#support-create')
            wait_for(lambda: c.evaluate('document.querySelector("#support-status").textContent.startsWith("Готово")'))
            assert calls.pop() == ('/api/support/report', {'description': 'Сохранить'})
            print('PASS: without upload settings only «Сохранить на диск» is offered')

            # An outdated version is named before the message is sent; the typed text survives the detour.
            updates.update(update_available=True, latest={'version': '0.9.12', 'build': 33, 'title': 'Release', 'notes': 'Notes'})
            c.call('Page.navigate', url=base)
            wait_for(lambda: c.evaluate('!!window.updatesUI?.available() && !document.querySelector("#support-report-open").hidden'))
            c.evaluate('document.querySelector("#desktop-help-menu").open=true')
            c.click('#support-report-open')
            assert visible('#support-update')
            note = c.evaluate('document.querySelector("#support-update-text").textContent')
            assert '0.9.6 (build 0019)' in note and '0.9.12 (build 0033)' in note
            shot('support-outdated.png')
            c.evaluate('document.querySelector("#support-description").value="Черновик"')
            c.click('#support-update-open')
            assert c.evaluate('document.querySelector("#updates-dialog").open && !document.querySelector("#support-dialog").open')
            c.click('#updates-later')
            c.evaluate('document.querySelector("#desktop-help-menu").open=true')
            c.click('#support-report-open')
            assert c.evaluate('document.querySelector("#support-description").value==="Черновик"') and calls == []
            updates.update(update_available=False, latest=None)
            print('PASS: an outdated version is named with a way to the update; the draft is kept')

            # A release build: send is the single primary action and its contents are stated before the click.
            health['report_send'] = True
            open_dialog()
            assert visible('#support-send') and visible('#support-send-help') and not visible('#support-save-help')
            assert c.evaluate('document.querySelectorAll("#support-dialog .vd-button--primary").length===1')
            assert c.evaluate('document.querySelector("#support-send").classList.contains("vd-button--primary")')
            help_text = c.evaluate('document.querySelector("#support-help").textContent+document.querySelector("#support-send-help").textContent')
            for phrase in ('журналы заданий и приложения', 'версия', 'сведения о системе', 'Имена видеофайлов', 'только по этой кнопке'):
                assert phrase in help_text, phrase
            assert calls == []  # opening the dialog sends nothing
            shot('support-send-consent.png')
            c.click('#support-send')
            assert c.evaluate('document.querySelector("#support-description").getAttribute("aria-invalid")==="true"') and calls == []
            for width, height in [(1440, 900), (1024, 768), (760, 560), (375, 700)]:
                c.call('Emulation.setDeviceMetricsOverride', width=width, height=height, deviceScaleFactor=1, mobile=False)
                assert c.evaluate('document.documentElement.scrollWidth<=innerWidth'), width
                assert c.evaluate('document.querySelector("#support-dialog").scrollWidth<=document.querySelector("#support-dialog").clientWidth'), width
            c.call('Emulation.setDeviceMetricsOverride', width=1024, height=768, deviceScaleFactor=1, mobile=False)

            replies.append((200, {'path': ARCHIVE, 'send_error': {'kind': 'rate_limited', 'retry_after': None,
                                                                   'message': 'Слишком часто, попробуйте позже.'}}))
            c.evaluate('document.querySelector("#support-description").value="Не отправилось"')
            c.click('#support-send')
            wait_for(lambda: c.evaluate('document.querySelector("#support-status").textContent.startsWith("Не отправлено")'))
            assert calls.pop() == ('/api/support/report', {'description': 'Не отправилось', 'send': True})
            status = c.evaluate('document.querySelector("#support-status").textContent')
            assert 'Слишком часто, попробуйте позже.' in status and ARCHIVE in status and 'вручную' in status
            assert c.evaluate('document.querySelector("#support-status").className==="vd-error"')
            assert visible('#support-reveal') and c.evaluate('document.querySelector("#support-send").textContent==="Повторить отправку"')
            assert c.evaluate('document.querySelector("#support-description").value==="Не отправилось"')
            shot('support-send-failed.png')
            c.click('#support-reveal')
            wait_for(lambda: calls)
            assert calls.pop() == ('/api/support/reveal', {'path': ARCHIVE})

            replies.append((200, {'path': ARCHIVE, 'sent': {'id': 'r-1', 'duplicate': True}}))
            c.click('#support-send')
            wait_for(lambda: c.evaluate('document.querySelector("#support-status").textContent.startsWith("Отправлено, спасибо")'))
            assert calls.pop() == ('/api/support/send', {'path': ARCHIVE})
            assert c.evaluate('document.querySelector("#support-status").className===""')
            assert c.evaluate('document.querySelector("#support-send").textContent==="Отправить разработчику"')
            assert c.evaluate('!document.querySelector("#support-send").disabled && document.querySelector("#support-send").getAttribute("aria-busy")==="false"')
            c.call('Input.dispatchKeyEvent', type='keyDown', key='Escape', code='Escape', windowsVirtualKeyCode=27)
            c.call('Input.dispatchKeyEvent', type='keyUp', key='Escape', code='Escape', windowsVirtualKeyCode=27)
            wait_for(lambda: c.evaluate('!document.querySelector("#support-dialog").open'))
            assert calls == []
            print('PASS: consent text before sending, empty-description guard, failure keeps archive with «Показать файл», retry of the same archive, success, 375–1440 px, Escape')
        finally:
            for process in reversed(browser.children(recursive=True)):
                try:
                    process.terminate()
                except psutil.NoSuchProcess:
                    pass
            child.terminate()
            child.wait(timeout=10)
            server.shutdown()


if __name__ == '__main__':
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--screenshots', type=Path, help='Folder for consent/failure screenshots')
    main(parser.parse_args().screenshots)
