import base64
import importlib
import json
import re
import socket
import subprocess
import sys
from pathlib import Path
from zipfile import ZipFile

import pytest

ROOT = Path(__file__).resolve().parents[1]
EDGE = Path(r'C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe')


@pytest.mark.skipif(sys.platform != 'win32' or not EDGE.is_file(), reason='Headless Edge is not available')
def test_export_menu_uses_unsaved_text_for_notes_and_article(tmp_path, monkeypatch):
    monkeypatch.syspath_prepend(str(ROOT / 'scripts'))
    shots = importlib.import_module('ui-screenshots')
    # Restore the screenshot server's fixture overrides for subsequent tests.
    monkeypatch.setattr(shots.live, 'active_video', lambda _: False)
    monkeypatch.setattr(shots.serve, 'start_worker', lambda *_: None)
    monkeypatch.setenv('VIDEO_DESCRIPTOR_EVENTS', str(tmp_path / 'events.jsonl'))
    root = tmp_path / 'workspace'
    shots.build_workspace(root)
    with socket.socket() as sock:
        sock.bind(('127.0.0.1', 0))
        debug = sock.getsockname()[1]
    server = shots.start_server(root)
    try:
        with subprocess.Popen([str(EDGE), '--headless=new', '--disable-gpu', '--no-first-run',
                               f'--user-data-dir={tmp_path / "edge"}', f'--remote-debugging-port={debug}', 'about:blank'],
                              creationflags=0x08000000, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL) as process:
            c = None
            try:
                targets = shots.wait_for(lambda: json.loads(shots.read_http(f'http://127.0.0.1:{debug}/json/list')), timeout=20)
                c = shots.CDP(next(t for t in targets if t['type'] == 'page')['webSocketDebuggerUrl'])
                c.call('Page.enable')
                c.call('Page.addScriptToEvaluateOnNewDocument', source=shots.PAGE_SCRIPT)
                c.call('Page.addScriptToEvaluateOnNewDocument', source='''if (window === top && location.search.includes('material=article')) {
                    window.chrome.webview = new EventTarget();
                    chrome.webview.postMessage = value => {window.pdfCommand = value};
                }''')
                c.call('Browser.setDownloadBehavior', behavior='allow', downloadPath=str(tmp_path))
                shots.metrics(c, 1440, 900)
                check_menu(c, shots.wait_for, server.server_port, tmp_path)
            finally:
                shots.close_edge(process, c)
    finally:
        server.shutdown()
        server.server_close()


def check_menu(c, wait_for, port, tmp_path):
    rows = '\n'.join(f'| кириллица {index} | ещё текст |' for index in range(120))
    draft = '# Начало\n\n## [00:05:30] Черновик\n\n| A | B |\n| --- | --- |\n' + rows
    for kind, job, title, folder in [('notes', 'a', 'Планёрка команды', 'notes-a-a'),
                                     ('article', 'c', 'Созвон по дизайну', 'article-a-c')]:
        saved = tmp_path / 'workspace' / 'output' / folder / 'notes.user.md'
        original = saved.read_bytes()
        c.call('Page.navigate', url=f'http://127.0.0.1:{port}/create?job={job * 32}&material={kind}')
        ready = f'''new URLSearchParams(location.search).get('job') === {json.dumps(job * 32)}
            && document.querySelector('#workspace-tab-{kind}')?.getAttribute('aria-selected') === 'true' '''
        wait_for(lambda ready=ready: c.evaluate(ready), timeout=20)
        c.evaluate('window.ed = () => document.querySelector("#report-editor")?.contentDocument')
        wait_for(lambda: c.evaluate('!!ed()?.querySelector("#personal-preview")?.textContent.includes("Настройки")'), timeout=15)
        original_editor = c.evaluate('ed().querySelector(".CodeMirror").CodeMirror.getValue()')
        assert c.evaluate("[...ed().querySelectorAll('.notes-export button:not([hidden])')].map(b=>b.textContent)") == [
            'Markdown (.md)', 'HTML (.html)', 'Word (.docx)', 'PDF']
        c.evaluate(f'ed().querySelector(".CodeMirror").CodeMirror.setValue({json.dumps(draft)})')
        c.evaluate('window.exportClick = id => {ed().querySelector(".notes-export summary").click(); ed().getElementById(id).click()}')
        c.evaluate('exportClick("download-docx")')
        word = tmp_path / (title + '.docx')
        wait_for(word.is_file, timeout=10)
        with ZipFile(word) as archive:
            xml = archive.read('word/document.xml').decode('utf-8')
            assert '[00:05:30] Черновик' in xml and 'кириллица 119' in xml
        assert c.evaluate('!ed().querySelector(".notes-export").open && ed().defaultView.notesEditorDirty()')
        assert saved.read_bytes() == original

        if kind == 'notes':
            c.evaluate('window.print = () => {window.printCount = (window.printCount || 0) + 1}; exportClick("download-pdf")')
            assert c.evaluate('window.printCount') == 1
            assert c.evaluate('document.querySelector(".notes-print h2").textContent') == '[00:05:30] Черновик'
            assert c.evaluate('getComputedStyle(document.querySelector(".notes-print")).display') == 'none'
            c.call('Emulation.setEmulatedMedia', media='print')
            assert c.evaluate('getComputedStyle(document.querySelector(".notes-print h2")).breakBefore') == 'page'
            assert c.evaluate('!document.querySelector("#report-editor").checkVisibility()')
            pages = base64.b64decode(c.call('Page.printToPDF', preferCSSPageSize=True)['data'])
            assert len(re.findall(rb'/Type\s*/Page\b', pages)) >= 4  # H2 starts a page; the table spans others.
            assert b'/MediaBox [0 0 594.95996 841.91998]' in pages or b'/MediaBox [0 0 595' in pages
            c.evaluate('dispatchEvent(new Event("afterprint"))')
            c.evaluate('ed().querySelector(".CodeMirror").CodeMirror.setValue(""); exportClick("download-pdf")')
            blank = base64.b64decode(c.call('Page.printToPDF', preferCSSPageSize=True)['data'])
            assert len(re.findall(rb'/Type\s*/Page\b', blank)) == 1
            c.evaluate('dispatchEvent(new Event("afterprint"))')
            c.call('Emulation.setEmulatedMedia', media='')
        else:
            # Only the fixed command travels to the host; simulate its cancellation response.
            c.evaluate('exportClick("download-pdf")')
            assert c.evaluate('window.pdfCommand') == 'notes-pdf'
            c.evaluate('chrome.webview.dispatchEvent(new MessageEvent("message", {data:"notes-pdf:cancelled"}))')
        assert c.evaluate('!document.querySelector(".notes-print") && ed().defaultView.notesEditorDirty()')
        assert saved.read_bytes() == original
        # Leave this fixture without carrying the test draft to the second recording.
        c.evaluate(f'ed().querySelector(".CodeMirror").CodeMirror.setValue({json.dumps(original_editor)})')
        assert c.evaluate('!ed().defaultView.notesEditorDirty()')
