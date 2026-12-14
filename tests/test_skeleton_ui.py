"""Skeleton rows (issue #30): static contracts and an opt-in headless Edge scenario (VD_TEST_SKELETON_UI=1)."""
import json
import os
import runpy
import subprocess
import wave
from pathlib import Path

import pytest
from test_transcript_search import row, version, write

ROOT = Path(__file__).resolve().parents[1]
FOUNDATION = (ROOT / 'design-system/foundation.css').read_text(encoding='utf-8')
SKELETON = (ROOT / 'video_descriptor/assets/skeleton.js').read_text(encoding='utf-8')
CREATE = (ROOT / 'video_descriptor/assets/create.js').read_text(encoding='utf-8')
APP = (ROOT / 'windows-app/ui/app.js').read_text(encoding='utf-8')


def test_skeleton_is_registered_loaded_before_its_users_and_silent():
    assert "'skeleton.js'" in (ROOT / 'video_descriptor/serve.py').read_text(encoding='utf-8')
    for page in ['video_descriptor/assets/create.html', 'windows-app/ui/index.html']:
        html = (ROOT / page).read_text(encoding='utf-8')
        assert html.index('/studio-assets/skeleton.js') < html.index('create.js' if 'create' in page else '/native.js')
    assert "setAttribute('aria-hidden','true')" in SKELETON and "setAttribute('aria-busy','true')" in SKELETON
    assert 'role' not in SKELETON and 'aria-live' not in SKELETON


def test_skeleton_motion_is_a_token_pulse_that_the_shared_switches_stop():
    tokens = (ROOT / 'design-system/tokens.css').read_text(encoding='utf-8')
    assert '--vd-loop-pulse:' in tokens and '--vd-skeleton-delay:' in tokens
    assert 'animation:vd-pulse var(--vd-loop-pulse)' in FOUNDATION
    assert 'progress:indeterminate' in FOUNDATION and '[data-motion=off] progress:indeterminate' in FOUNDATION
    assert '[data-loading]>.empty{display:none}' in FOUNDATION


def test_first_load_only_and_progress_never_invents_a_denominator():
    assert 'jobsLoaded' in APP and 'vdSkeleton?.begin($(\'jobs\')' in APP
    assert "window.vdSkeleton?.begin($('speech-feed')" in CREATE and CREATE.count("vdSkeleton?.end($('speech-feed'))") >= 3
    assert 'Math.max(1, snapshot.duration)' not in CREATE
    assert "removeAttribute('value')" in CREATE


@pytest.mark.skipif(os.getenv('VD_TEST_SKELETON_UI') != '1', reason='requires local headless Edge')
def test_skeletons_delay_error_and_motion_off(tmp_path):
    root = tmp_path / 'workspace'
    folder = version(root, 'lecture', [], job='1' * 32)
    rows = [row('Пример', i, i / 20) for i in range(30)]
    for item in rows:
        item['end'] = item['start'] + 0.05
    write(folder / 'transcript.json', rows)
    write(folder / 'speech.json', {'status': 'done', 'segments': rows})
    source = root / 'data/lecture.wav'
    source.parent.mkdir()
    with wave.open(str(source), 'wb') as audio:
        audio.setparams((1, 2, 8000, 0, 'NONE', 'not compressed'))
        audio.writeframes(b'\0' * 16000)

    harness = runpy.run_path(str(ROOT / 'scripts/ui-screenshots.py'))
    server = harness['start_server'](root)
    base = f'http://127.0.0.1:{server.server_port}'
    profile = tmp_path / 'edge'
    child = c = None
    # Controlled latency and failure for the two first-load requests, read from localStorage per page load.
    hook = '''(()=>{const real=window.fetch.bind(window);window.skeletonSeen=false;
      new MutationObserver(()=>{if(document.querySelector('.vd-skeleton'))window.skeletonSeen=true}).observe(document,{childList:true,subtree:true});
      window.fetch=async(url,options)=>{const target=/^\\/api\\/(jobs|progress)\\b/.test(String(url));
        if(!target||window.skeletonRelease)return real(url,options);
        const delay=Number(localStorage.getItem('skeletonDelay')||0);if(delay)await new Promise(r=>setTimeout(r,delay));
        if(localStorage.getItem('skeletonFail')==='1')return new Response('{"error":"Сбой теста"}',{status:500,headers:{'Content-Type':'application/json'}});
        return real(url,options)}})()'''
    try:
        child = subprocess.Popen([harness['EDGE'], '--headless=new', '--disable-gpu', '--no-first-run',
                                  f'--user-data-dir={profile}', '--remote-debugging-port=0', 'about:blank'],
                                 stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

        def wait_for(read, timeout=20):
            return harness['wait_for'](read, timeout=timeout)

        port_file = profile / 'DevToolsActivePort'
        port = wait_for(lambda: port_file.read_text().splitlines()[0] if port_file.exists() else None)
        tabs = json.loads(harness['read_http'](f'http://127.0.0.1:{port}/json/list'))
        c = harness['CDP'](next(tab for tab in tabs if tab['type'] == 'page')['webSocketDebuggerUrl'])
        c.call('Page.enable')
        c.call('Page.addScriptToEvaluateOnNewDocument', source=harness['PAGE_SCRIPT'].split('Object.defineProperties')[0])
        c.call('Page.addScriptToEvaluateOnNewDocument', source=hook)

        def load(path, delay=0, fail=False, motion=True):
            c.call('Page.navigate', url=base + '/robots.txt')
            wait_for(lambda: c.evaluate('document.readyState==="complete"'))
            c.evaluate(f'''localStorage.setItem('skeletonDelay','{delay}');localStorage.setItem('skeletonFail','{int(fail)}');
              localStorage.setItem('video-descriptor:ui:motion',JSON.stringify({{version:1,enabled:{str(motion).lower()}}}))''')
            c.call('Page.navigate', url=base + path)

        def state(region, list_selector):
            return c.evaluate(f'''(()=>{{const list=document.querySelector({json.dumps(list_selector)}),box=document.querySelector({json.dumps(region)});
              const r=list?.firstElementChild?.getBoundingClientRect();
              return {{skeleton:Boolean(list),hidden:list?.getAttribute('aria-hidden'),busy:box?.getAttribute('aria-busy'),rows:list?.children.length||0,
                height:r?Math.round(r.height):0,animation:list?getComputedStyle(list.firstElementChild).animationName:null,seen:window.skeletonSeen}}}})()''')

        # Library: slow response shows placeholders, then real rows without a leftover busy flag.
        load('/#records', delay=1500)
        wait_for(lambda: state('#jobs-panel', '#jobs .vd-skeleton')['skeleton'], 5)
        slow = state('#jobs-panel', '#jobs .vd-skeleton')
        assert slow['hidden'] == 'true' and slow['busy'] == 'true' and slow['rows'] == 5 and slow['animation'] == 'vd-pulse'
        assert not c.evaluate("[...document.querySelectorAll('#jobs .empty')].some(n=>n.checkVisibility())")
        wait_for(lambda: c.evaluate("Boolean(document.querySelector('#jobs .job'))"))
        done = state('#jobs-panel', '#jobs .vd-skeleton')
        assert not done['skeleton'] and done['busy'] is None
        assert abs(c.evaluate("document.querySelector('#jobs .job').getBoundingClientRect().height") - slow['height']) <= 4

        # A refresh with content never brings the placeholders back.
        c.evaluate("window.skeletonSeen=false;localStorage.setItem('skeletonDelay','600')")
        c.click('#refresh')
        c.evaluate('new Promise(r=>setTimeout(r,900))')
        assert not c.evaluate('window.skeletonSeen')

        # A fast response never flashes them.
        load('/#records', delay=0)
        wait_for(lambda: c.evaluate("Boolean(document.querySelector('#jobs .job'))"))
        assert not c.evaluate('window.skeletonSeen')

        # An error replaces the placeholders with an error row that differs from the empty text.
        load('/#records', delay=800, fail=True)
        wait_for(lambda: c.evaluate("Boolean(document.querySelector('#jobs .jobs-error'))"))
        failed = state('#jobs-panel', '#jobs .vd-skeleton')
        assert not failed['skeleton'] and failed['busy'] is None
        assert c.evaluate("document.querySelector('#jobs .jobs-error').getAttribute('role')") == 'alert'
        assert 'Здесь появятся' not in c.evaluate("document.querySelector('#jobs').textContent")

        # Motion off: the placeholders are static.
        load('/#records', delay=1500, motion=False)
        wait_for(lambda: state('#jobs-panel', '#jobs .vd-skeleton')['skeleton'], 5)
        assert state('#jobs-panel', '#jobs .vd-skeleton')['animation'] == 'none'
        wait_for(lambda: c.evaluate("Boolean(document.querySelector('#jobs .job'))"))

        # Transcript of a recording.
        load('/create?folder=lecture&stage=speech', delay=1500)
        wait_for(lambda: state('#speech-feed', '#speech-feed .vd-skeleton')['skeleton'], 8)
        reply = state('#speech-feed', '#speech-feed .vd-skeleton')
        assert reply['hidden'] == 'true' and reply['busy'] == 'true' and reply['rows'] == 6
        assert not c.evaluate("[...document.querySelectorAll('#speech-feed .empty')].some(n=>n.checkVisibility())")
        wait_for(lambda: c.evaluate("Boolean(document.querySelector('#speech-feed [data-speech-index]'))"))
        assert not state('#speech-feed', '#speech-feed .vd-skeleton')['skeleton']
        assert state('#speech-feed', '#speech-feed .vd-skeleton')['busy'] is None

        load('/create?folder=lecture&stage=speech', delay=800, fail=True)
        wait_for(lambda: 'Не удалось загрузить расшифровку' in c.evaluate("document.querySelector('#speech-feed')?.textContent||''"))
        assert not state('#speech-feed', '#speech-feed .vd-skeleton')['skeleton']
        assert state('#speech-feed', '#speech-feed .vd-skeleton')['busy'] is None

        load('/create?folder=lecture&stage=speech', delay=1500, motion=False)
        wait_for(lambda: state('#speech-feed', '#speech-feed .vd-skeleton')['skeleton'], 8)
        assert state('#speech-feed', '#speech-feed .vd-skeleton')['animation'] == 'none'
    finally:
        if child is not None:
            harness['close_edge'](child, c)
        server.shutdown()
        server.server_close()
