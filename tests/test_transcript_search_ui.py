"""Opt-in headless Edge scenario on an isolated library: VD_TEST_SEARCH_UI=1."""

import json
import os
import runpy
import subprocess
import wave
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

import pytest
from test_transcript_search import row, version, write

from video_descriptor import live, serve


@pytest.mark.skipif(os.getenv('VD_TEST_SEARCH_UI') != '1', reason='requires local headless Edge')
def test_search_on_both_libraries_opens_exact_reply(tmp_path, monkeypatch):
    root = tmp_path / 'workspace'
    folder = version(root, 'lecture', [], job='1' * 32)
    rows = [row('Пример', i, i / 20) for i in range(70)]
    rows[65]['text'] = 'После паузы 💡 <b>Ёж</b> вернулся.'
    for item in rows:
        item['end'] = item['start'] + 0.05
    write(folder / 'transcript.json', rows)
    write(folder / 'speech.json', {'status': 'done', 'segments': rows})
    source = root / 'data/lecture.wav'
    source.parent.mkdir()
    with wave.open(str(source), 'wb') as audio:
        audio.setparams((1, 2, 8000, 0, 'NONE', 'not compressed'))
        audio.writeframes(b'\0' * 80000)

    harness = runpy.run_path(str(Path(__file__).resolve().parents[1] / 'scripts/ui-screenshots.py'))
    for module, name in [(serve, 'start_worker'), (live, 'active_video')]:
        monkeypatch.setattr(module, name, getattr(module, name))
    server = harness['start_server'](root)
    base = f'http://127.0.0.1:{server.server_port}'
    profile = tmp_path / 'edge'
    child = c = None
    try:
        child = subprocess.Popen([harness['EDGE'], '--headless=new', '--disable-gpu', '--no-first-run',
                                  f'--user-data-dir={profile}', '--remote-debugging-port=0', 'about:blank'],
                                 stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        def wait_for(read):
            return harness['wait_for'](read, timeout=20)

        port_file = profile / 'DevToolsActivePort'
        port = wait_for(lambda: port_file.read_text().splitlines()[0] if port_file.exists() else None)
        tabs = json.loads(harness['read_http'](f'http://127.0.0.1:{port}/json/list'))
        c = harness['CDP'](next(tab for tab in tabs if tab['type'] == 'page')['webSocketDebuggerUrl'])
        c.call('Page.enable')
        c.call('Page.addScriptToEvaluateOnNewDocument', source=harness['PAGE_SCRIPT'].split('Object.defineProperties')[0])
        put = "q=>{const el=document.querySelector('#records-search');el.value=q;el.dispatchEvent(new Event('input'))}"
        mark = "document.querySelector('#transcript-search-results mark')?.textContent"
        result = '#transcript-search-results .record-row-link'
        for path, title, selector in [('/#records', 'Лекция', '#jobs .job'), ('/output/', 'lecture', '#catalogue-records .record-row')]:
            visible = f'document.querySelector({json.dumps(selector)})?.checkVisibility()'
            c.call('Page.navigate', url=base + path)
            wait_for(lambda visible=visible: c.evaluate(visible))
            c.evaluate(f'({put})({json.dumps(title)})')
            assert c.evaluate(visible)
            # The first response ignores AbortSignal and arrives after the second one.
            c.evaluate('''window.realFetch=window.fetch;window.fetch=(url,options)=>{
              if (!String(url).startsWith('/api/search?q=stale')) return realFetch(url,options);
              return new Promise(resolve=>window.releaseStale=()=>resolve(new Response('{"results":[]}')));
            }''')
            c.evaluate(f'({put})("stale")')
            wait_for(lambda: c.evaluate('Boolean(window.releaseStale)'))
            c.evaluate(f'({put})("еЖ")')
            wait_for(lambda: c.evaluate(mark) == 'Ёж')
            c.evaluate('window.releaseStale()')
            assert c.evaluate(mark) == 'Ёж'
            assert not c.evaluate(visible)
            assert c.evaluate("document.querySelector('.library-search-snippet').textContent.includes('<b>Ёж</b>')")
            assert not c.evaluate("document.querySelector('.library-search-snippet b') !== null")

            if path == '/#records':
                c.evaluate("window.guard=window.mayLeaveQuickReply;window.mayLeaveQuickReply=async()=>{window.guardChecked=true;return false}")
                c.click(result)
                wait_for(lambda: c.evaluate('window.guardChecked'))
                assert c.evaluate("location.hash === '#records'")
                c.evaluate(f'window.mayLeaveQuickReply=window.guard;document.querySelector({json.dumps(result)}).focus()')
                c.call('Input.dispatchKeyEvent', type='keyDown', key=' ', code='Space', text=' ', windowsVirtualKeyCode=32)
                c.call('Input.dispatchKeyEvent', type='keyUp', key=' ', code='Space', windowsVirtualKeyCode=32)
            else:
                c.click(result)
            try:
                wait_for(lambda: c.evaluate("Math.abs(document.querySelector('#process-video')?.currentTime - 3.25) < 0.01"))
            except TimeoutError:
                pytest.fail(str(c.evaluate('''(()=>{const v=document.querySelector('#process-video');return {
                  url:location.href,time:v?.currentTime,src:v?.currentSrc,ready:v?.readyState,
                  error:v?.error?.message,reply:!!document.querySelector('[data-speech-index="65"]'),
                  status:document.querySelector('#run-message')?.textContent,errors:window.uiErrors}})()''')))
            assert c.evaluate("document.querySelector('#process-video').paused")
            assert c.evaluate("document.querySelector('[data-speech-index=\"65\"]').classList.contains('active')")
            assert c.evaluate("document.querySelector('[data-speech-index=\"65\"]').checkVisibility()")
            query = parse_qs(urlsplit(c.evaluate('location.href')).query)
            assert query == {'folder': ['lecture'], 'stage': ['speech'], 't': ['3.25'], 'reply': ['original-65']}
    finally:
        if child is not None:
            harness['stop_edge'](child, c)
        server.shutdown()
        server.server_close()
