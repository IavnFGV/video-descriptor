"""Page and tab transitions on a disposable recording fixture (issue #16).

Cross-document View Transitions: create.css and app.css opt full shell pages in (only under
prefers-reduced-motion: no-preference), editor.css and the embedded report do not. Library → recording:
the clicked row's thumbnail is named vd-media on the old page; the recording's video grows from it once
shown (or takes the name when already visible); back to the library pairs the video the other way.
Every view-transition-name is unique on both pages. The «Анимации» switch and the OS setting leave no
transition. A recording tab's panel rises in while selection, focus and URL change at once; motion off
keeps it still. A dirty-guard refusal does not navigate or start a transition. In forced colours the
active reply keeps a visible Highlight bar. A mid-transition screenshot is taken at a slowed rate.
"""
import json
import time

KEY = 'video-descriptor:ui:motion'
# Raised while a recording page loads on main as well (desktop-shell fill observers); not a transition error.
RESIZE_LOOP = 'ResizeObserver loop completed with undelivered notifications.'
PROBE = '''(()=>{if(window!==window.top||location.protocol!=='http:')return;
  const log=entry=>{const all=JSON.parse(sessionStorage.getItem('vt-log')||'[]');all.push(entry);sessionStorage.setItem('vt-log',JSON.stringify(all));};
  window.vtNames=()=>{const out={};for(const e of document.querySelectorAll('*')){const n=getComputedStyle(e).viewTransitionName;
    if(n&&n!=='none')(out[n]=out[n]||[]).push(e.id||e.className)}return out;};
  addEventListener('pagereveal',e=>{const vt=e.viewTransition;window.vtReveal={had:!!vt,path:location.pathname};
    if(vt){vt.ready.then(()=>{vtReveal.ready=true;vtReveal.names=vtNames();},()=>{vtReveal.skipped=true;});vt.finished.then(()=>{vtReveal.finished=true;});}});
  addEventListener('pageshow',e=>{window.vtPersisted=e.persisted;});
  // Registered after the page's own handler: records the names the page gave right before leaving.
  document.addEventListener('DOMContentLoaded',()=>addEventListener('pageswap',e=>log({path:location.pathname+location.search+location.hash,
    had:!!e.viewTransition,names:vtNames()})));
  const animate=Element.prototype.animate;
  Element.prototype.animate=function(...args){if(this.id==='process-video'||this.classList?.contains('job-thumb'))
    (window.vtGrow=window.vtGrow||[]).push(this.id||this.className);return animate.apply(this,args);};})()'''


def run(c, wait_for, workspace_ready, out):
    evaluate = c.evaluate

    def safe(script):
        try:
            return evaluate(script)
        except RuntimeError as error:
            if 'navigated' in str(error) or 'context' in str(error):
                return None
            raise

    def go(action, path, ready):
        # A token, not a flag: a page restored from the back/forward cache keeps an older one.
        token = time.time()
        evaluate(f'window.vtOldPage={token};sessionStorage.removeItem("vt-log")')
        action()
        wait_for(lambda: safe(f'window.vtOldPage!=={token}&&location.pathname==={json.dumps(path)}&&document.readyState==="complete"'), timeout=35)
        wait_for(ready, timeout=35)
        wait_for(lambda: safe('!window.vtReveal?.had||window.vtReveal.finished||window.vtReveal.skipped'), timeout=10)
        return evaluate('({reveal:window.vtReveal,swap:JSON.parse(sessionStorage.getItem("vt-log")||"[]"),grow:window.vtGrow||[],persisted:window.vtPersisted,errors:window.uiErrors.filter(e=>e!==%s)})' % json.dumps(RESIZE_LOOP))

    def errors():
        return [error for error in evaluate('window.uiErrors') if error != RESIZE_LOOP]

    def library_ready():
        return safe('!!document.querySelector("#jobs .job[data-job] .job-thumb")?.checkVisibility()')

    def unique(names, label):
        assert all(len(owners) == 1 for owners in names.values()), (label, names)

    def view_transition_rules(target='document'):
        return evaluate(f'''(()=>{{const found=[];const walk=(rules,media)=>{{for(const r of rules){{
          if(r.constructor.name==='CSSViewTransitionRule')found.push({{navigation:r.navigation,media}});
          if(r.cssRules)walk(r.cssRules,r.media?r.media.mediaText:media);}}}};
          for(const s of {target}.styleSheets){{try{{walk(s.cssRules,null);}}catch(_e){{}}}}return found;}})()''')

    c.call('Page.addScriptToEvaluateOnNewDocument', source=PROBE)
    evaluate(f'localStorage.removeItem({json.dumps(KEY)})')
    job = evaluate('fetch("/api/jobs").then(r=>r.json()).then(jobs=>jobs[0]?.id)')
    assert job, 'fixture job'
    recording = f'/create?job={job}'
    row = f'#jobs .job[data-job="{job}"]'

    def open_recording():
        # Address-bar style navigation: no transition, a fresh recording page as the starting point.
        c.call('Page.navigate', url=evaluate(f'new URL({json.dumps(recording)},location.href).href'))

    def open_library():
        # A query keeps it a new document even when the library is already open.
        c.call('Page.navigate', url=evaluate('new URL("/?fresh="+Date.now()+"#records",location.href).href'))

    def transitioned(setup, action, path, ready, label):
        # Headless Edge sometimes reveals the new page without a transition (a Chromium timing race seen
        # mostly when entering "/"); a few attempts separate that from a page that never opts in.
        attempts = []
        for _attempt in range(6):
            setup()
            result = go(action, path, ready)
            attempts.append(bool(result['reveal']['had']))
            if result['reveal']['had']:
                print(f'{label}: transition on attempt {len(attempts)}', flush=True)
                return result
        raise AssertionError((label, attempts, result))

    go(open_recording, '/create', workspace_ready)
    evaluate('window.uiErrors.splice(0)')

    # Opt-in: create.css carries @view-transition under no-preference; the embedded report (editor.css) does not.
    rules = view_transition_rules()
    assert rules == [{'navigation': 'auto', 'media': '(prefers-reduced-motion: no-preference)'}], rules
    assert evaluate('document.querySelector("#report-editor").contentDocument?.styleSheets.length>0')
    assert view_transition_rules('document.querySelector("#report-editor").contentDocument') == []
    assert evaluate('getComputedStyle(document.querySelector(".desktop-header")).viewTransitionName') == 'vd-header'
    unique(evaluate('vtNames()'), 'recording at rest')
    assert 'vd-media' not in evaluate('vtNames()')

    # Recording → library through the shared top bar: a page transition; the video pairs with the row thumbnail.
    to_library = transitioned(lambda: go(open_recording, '/create', workspace_ready), lambda: c.click('.desktop-brand'), '/',
                              library_ready, 'recording → library')
    assert to_library['reveal']['had'] and to_library['reveal'].get('ready'), to_library
    unique(to_library['reveal']['names'], 'library reveal')
    [swap] = to_library['swap']
    assert swap['had'] and swap['path'].startswith('/create'), swap
    unique(swap['names'], 'recording swap')
    assert swap['names'].get('vd-header') == ['desktop-header'], swap
    assert swap['names'].get('vd-media') == ['process-video'], swap
    assert to_library['errors'] == [], to_library['errors']

    # Library → recording: the clicked thumbnail is the only vd-media on the old page; the video grows from it.
    to_recording = transitioned(lambda: go(open_library, '/', library_ready), lambda: c.click(row), '/create',
                                workspace_ready, 'library → recording')
    [swap] = to_recording['swap']
    assert swap['had'] and swap['names'].get('vd-header') == ['topbar desktop-header'], swap
    assert [name.split()[0] for name in swap['names'].get('vd-media', [])] == ['job-thumb'], swap
    unique(swap['names'], 'library swap')
    reveal = to_recording['reveal']
    assert reveal['had'] and reveal.get('ready'), reveal
    unique(reveal['names'], 'recording reveal')
    morphed = reveal['names'].get('vd-media') == ['process-video'] or 'process-video' in to_recording['grow']
    assert morphed, to_recording
    assert errors() == [], errors()
    unique(evaluate('vtNames()'), 'recording after transition')
    assert 'vd-media' not in evaluate('vtNames()'), 'the morph name is released after the transition'

    # Back to the library: the video leaves under vd-media; the row thumbnail pairs or grows back when shown.
    back = transitioned(lambda: (go(open_library, '/', library_ready), go(lambda: c.click(row), '/create', workspace_ready)),
                        lambda: evaluate('history.back()'), '/', library_ready, 'back to the library')
    [swap] = back['swap']
    assert swap['names'].get('vd-media') == ['process-video'], swap
    assert back['reveal']['had'], back
    unique(back['reveal']['names'], 'library back reveal')
    back_morph = ('paired' if back['reveal']['names'].get('vd-media') else 'grew' if back['grow'] else 'cross-fade')
    print(f'Back navigation: bfcache={back["persisted"]}, thumbnail {back_morph}', flush=True)

    # Mid-transition evidence at a tenth of the normal rate.
    c.call('Animation.enable')
    c.call('Animation.setPlaybackRate', playbackRate=0.1)
    try:
        for _attempt in range(6):
            go(open_library, '/', library_ready)
            token = time.time()
            evaluate(f'window.vtOldPage={token}')
            c.click(row)
            wait_for(lambda: safe(f'window.vtOldPage!=={token}&&location.pathname==="/create"&&!!window.vtReveal'), timeout=35)
            if evaluate('window.vtReveal.had'):
                wait_for(lambda: safe('window.vtReveal.ready||window.vtReveal.skipped'), timeout=20)
                time.sleep(0.6)
                c.screenshot(out / 'transition-mid-library-to-recording.png')
                wait_for(lambda: safe('window.vtReveal.finished'), timeout=20)
                break
        else:
            raise AssertionError('no transition for the mid-transition screenshot')
    finally:
        c.call('Animation.setPlaybackRate', playbackRate=1)
    wait_for(workspace_ready, timeout=35)

    # Recording tabs: the panel rises in; selection, focus and URL change at once (mouse and keyboard).
    def tab_state(name):
        return evaluate(f'''(()=>{{const t=document.querySelector('#workspace-tab-{name}');
          return {{selected:t.getAttribute('aria-selected'),tabIndex:t.tabIndex,focused:document.activeElement===t,
          tab:document.documentElement.dataset.workspaceTab,search:location.search}}}})()''')

    def panel_animations(selector):
        return evaluate(f'document.querySelector({json.dumps(selector)}).getAnimations().map(a=>a.animationName)')

    c.click('#workspace-tab-notes')
    state = tab_state('notes')
    assert state['selected'] == 'true' and state['tabIndex'] == 0 and state['focused'] and state['tab'] == 'notes', state
    assert 'material=notes' in state['search'], state
    assert panel_animations('#stage-notes') == ['vd-enter'], panel_animations('#stage-notes')
    assert evaluate('getComputedStyle(document.querySelector("#stage-notes")).animationDuration') == '0.25s'
    c.call('Input.dispatchKeyEvent', type='keyDown', key='ArrowRight', code='ArrowRight', windowsVirtualKeyCode=39)
    c.call('Input.dispatchKeyEvent', type='keyUp', key='ArrowRight', code='ArrowRight', windowsVirtualKeyCode=39)
    state = tab_state('article')
    assert state['selected'] == 'true' and state['focused'] and 'material=article' in state['search'], state
    assert panel_animations('#stage-notes') in ([], ['vd-enter']), 'notes → article keeps the same panel'
    c.call('Input.dispatchKeyEvent', type='keyDown', key='ArrowRight', code='ArrowRight', windowsVirtualKeyCode=39)
    c.call('Input.dispatchKeyEvent', type='keyUp', key='ArrowRight', code='ArrowRight', windowsVirtualKeyCode=39)
    state = tab_state('details')
    assert state['selected'] == 'true' and state['focused'] and state['tab'] == 'details', state
    assert panel_animations('#recording-details') == ['vd-enter']
    c.click('#workspace-tab-transcript')
    assert tab_state('transcript')['focused'] and panel_animations('#stage-speech') == ['vd-enter']
    assert errors() == [], errors()

    # A dirty-guard refusal: no navigation and no page transition.
    c.click('#workspace-tab-notes')
    wait_for(lambda: evaluate('''(()=>{const f=document.querySelector('#report-editor'),d=f.contentDocument;
      return d?.querySelector('.CodeMirror') && d.querySelector('[data-notes-view=edit]') && d.querySelector('#personal-preview')?.textContent.includes('Начало')})()'''), timeout=20)
    evaluate('''window.reviewFrame=document.querySelector("#report-editor");window.reviewDoc=reviewFrame.contentDocument;
      reviewDoc.querySelector("[data-notes-view=edit]").click();reviewDoc.querySelector(".CodeMirror textarea").focus()''')
    c.call('Input.insertText', text='Unsaved transition review. ')
    assert evaluate('reviewFrame.contentWindow.notesEditorDirty()')
    evaluate('sessionStorage.removeItem("vt-log");window.vtStay=true')
    c.click('.desktop-brand')
    time.sleep(1)
    assert evaluate('window.vtStay===true&&location.pathname==="/create"&&reviewFrame.contentDocument===reviewDoc&&reviewFrame.contentWindow.notesEditorDirty()')
    assert evaluate('sessionStorage.getItem("vt-log")') is None
    assert 'Сохраните' in c.visible_text('#recording-status')
    evaluate('reviewDoc.querySelector(".CodeMirror textarea").focus()')
    c.call('Input.dispatchKeyEvent', type='keyDown', key='z', code='KeyZ', windowsVirtualKeyCode=90, modifiers=2)
    wait_for(lambda: not evaluate('reviewFrame.contentWindow.notesEditorDirty()'), timeout=10)
    c.click('#workspace-tab-transcript')

    # Forced colours (Windows high contrast): the active reply keeps a Highlight bar instead of the tinted wash.
    c.call('Emulation.setEmulatedMedia', features=[{'name': 'forced-colors', 'value': 'active'}])
    try:
        wait_for(lambda: evaluate('!!document.querySelector("#speech-feed .utterance.active")'), timeout=10)
        bar = evaluate('''(()=>{const r=document.querySelector('#speech-feed .utterance.active'),s=getComputedStyle(r,'::before'),plain=getComputedStyle(document.querySelector('#speech-feed .utterance:not(.active)'),'::before');
          return {color:s.backgroundColor,width:s.width,opacity:s.opacity,adjust:s.forcedColorAdjust,plainOpacity:plain.opacity,matches:matchMedia('(forced-colors: active)').matches}})()''')
        assert bar['matches'] and bar['opacity'] == '1' and bar['width'] == '4px' and bar['adjust'] == 'none', bar
        assert bar['color'] not in ('rgba(0, 0, 0, 0)', 'transparent') and bar['plainOpacity'] == '0', bar
        evaluate('document.querySelector("#speech-feed .utterance.active").scrollIntoView({block:"center"})')
        c.screenshot(out / 'transition-forced-colors-active-reply.png')
    finally:
        c.call('Emulation.setEmulatedMedia', features=[])

    # The «Анимации» switch: navigation without a transition, no thumbnail growth, still tab panels.
    evaluate('vdMotion.set(false)')
    off_library = go(lambda: c.click('.desktop-brand'), '/', library_ready)
    assert off_library['reveal'] == {'had': False, 'path': '/'}, off_library
    off_recording = go(lambda: c.click(row), '/create', workspace_ready)
    assert off_recording['reveal'] == {'had': False, 'path': '/create'} and off_recording['grow'] == [], off_recording
    c.click('#workspace-tab-details')
    assert tab_state('details')['focused'] and panel_animations('#recording-details') == []
    c.click('#workspace-tab-transcript')
    evaluate('vdMotion.set(true)')

    # The OS setting: the opt-in media query no longer matches.
    c.call('Emulation.setEmulatedMedia', features=[{'name': 'prefers-reduced-motion', 'value': 'reduce'}])
    try:
        reduced = go(lambda: c.click('.desktop-brand'), '/', library_ready)
        assert reduced['reveal'] == {'had': False, 'path': '/'}, reduced
        assert not evaluate('matchMedia("(prefers-reduced-motion: no-preference)").matches')
    finally:
        c.call('Emulation.setEmulatedMedia', features=[])
    assert errors() == [], errors()
    evaluate(f'localStorage.removeItem({json.dumps(KEY)})')
    print('PASS: page transitions opt in only on shell bundles and only with motion; top bar named once; library ↔'
          ' recording names unique on both pages, thumbnail → video morph; tab panels rise in with selection, focus'
          ' and URL at once; dirty-guard refusal stays put; «Анимации» off and reduced motion give no transition;'
          ' forced colours keep a Highlight bar on the active reply', flush=True)
