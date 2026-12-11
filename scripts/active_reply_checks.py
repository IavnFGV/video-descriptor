"""Active reply wash and live reply arrival on a disposable recording fixture (issue #17).

The active reply follows simulated playback (stubbed currentTime + timeupdate) and cross-fades
through its ::before wash; motion on gives the slow opacity transition, the «Анимации» switch and
prefers-reduced-motion give none while the wash still shows. Row boxes do not move. A live
recognition update is simulated by rewriting /api/job and /api/progress responses in the page:
only replies that are new against the previous render rise in once; a re-render, a selection
change, an open inline editor and auto-follow are left alone. Find highlights keep working.
Contrast of the reply text on the wash stays at or above 4.5:1. No inference, no real media.
"""
import json

FEED = '#speech-feed'
ROWS = '#speech-feed .utterance'
KEY = 'video-descriptor:ui:motion'
STUB = '''(()=>{const v=document.querySelector('#process-video');let t=0;
  Object.defineProperty(v,'currentTime',{configurable:true,get:()=>t,set:x=>{t=x}});
  window.playTo=x=>{t=x;v.dispatchEvent(new Event('timeupdate'))};})()'''
# Rewrites progress snapshots in the page: running state and a prefix of the replies.
LIVE = '''(()=>{if(window.liveFixture)return;window.liveFixture={running:false,count:null,stamp:0};const base=window.fetch;
  window.fetch=async(url,options)=>{const response=await base(url,options);const path=String(url);
    if(!liveFixture.on||!(path.startsWith('/api/job?')||path.startsWith('/api/progress?')))return response;
    const data=await response.clone().json(),snap=data.progress||data;if(!snap?.speech)return response;
    snap.running=liveFixture.running;if(liveFixture.count!=null)snap.speech=snap.speech.slice(0,liveFixture.count);
    snap.speaker_names={...(snap.speaker_names||{}),fixture:'stamp '+liveFixture.stamp};liveFixture.served=liveFixture.stamp;
    return new Response(JSON.stringify(data),{status:response.status,headers:{'Content-Type':'application/json'}});};})()'''


def run(c, wait_for, workspace_ready, out):
    evaluate = c.evaluate

    def frames():
        evaluate('new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(r)))')

    def load():
        evaluate('window.activeCheckOldPage=true')
        c.call('Page.reload')
        wait_for(lambda: evaluate('!window.activeCheckOldPage&&document.readyState==="complete"'), timeout=35)
        wait_for(workspace_ready, timeout=35)
        prepare()

    def prepare():
        wait_for(lambda: evaluate(f'!!document.querySelector({json.dumps(ROWS)})'), timeout=20)
        c.click('#workspace-tab-transcript')
        wait_for(lambda: evaluate(f'document.querySelector({json.dumps(FEED)}).checkVisibility()'), timeout=10)
        evaluate(STUB)
        evaluate(LIVE)

    def active():
        return evaluate(f'[...document.querySelectorAll({json.dumps(ROWS)})].filter(r=>r.classList.contains("active")).map(r=>Number(r.dataset.speechIndex))')

    def wash(index):
        return evaluate(f'''(()=>{{const r=document.querySelector('{FEED} [data-speech-index="{index}"]'),s=getComputedStyle(r,'::before');
          return {{opacity:s.opacity,duration:s.transitionDuration,property:s.transitionProperty,position:s.position,z:s.zIndex,
          image:s.backgroundImage,running:r.getAnimations({{subtree:true}}).filter(a=>a.effect?.pseudoElement==='::before').map(a=>a.transitionProperty)}}}})()''')

    def boxes():
        # Positions inside the feed's scrolled content: following playback may scroll, rows must not move.
        return evaluate(f'''(()=>{{const f=document.querySelector({json.dumps(FEED)}),o=f.getBoundingClientRect();
          return [...f.querySelectorAll('.utterance')].slice(0,12).map(r=>{{const b=r.getBoundingClientRect();
          return [Math.round((b.top-o.top+f.scrollTop)*10),Math.round(b.height*10),Math.round((b.left-o.left)*10),Math.round(b.width*10)]}})}})()''')

    def start(index):
        return evaluate(f'recordingUI.replyStart({index})')

    def settle():
        evaluate('Promise.all(document.getAnimations().map(a=>a.finished.catch(()=>null)))')
        frames()

    def live(running, count):
        # One poll through the real create.js path with a rewritten snapshot.
        evaluate(f'liveFixture.on=true;liveFixture.running={json.dumps(running)};liveFixture.count={json.dumps(count)};liveFixture.stamp++')
        def served():
            evaluate('recordingSelection.refresh()')
            return evaluate('liveFixture.served===liveFixture.stamp')
        wait_for(served, timeout=10)
        frames()
        assert evaluate(f'document.querySelectorAll({json.dumps(ROWS)}).length') == count, count

    def fresh():
        return evaluate(f'[...document.querySelectorAll({json.dumps(ROWS)})].filter(r=>r.classList.contains("reply-new")).map(r=>[Number(r.dataset.speechIndex),r.getAnimations().map(a=>a.animationName)])')

    evaluate(f'localStorage.removeItem({json.dumps(KEY)})')
    load()
    evaluate('window.uiErrors.splice(0)')
    assert evaluate('vdMotion.allowed()') is True
    assert evaluate('recordingUI.linked()')
    total = evaluate(f'document.querySelectorAll({json.dumps(ROWS)}).length')
    assert total >= 10, total

    # Initial load of a finished transcript: nothing rises in.
    assert fresh() == [], fresh()

    # The wash: an absolutely placed pseudo-element under the text, opacity-only slow transition.
    still = boxes()
    assert active() == [0], active()
    first = wash(1)
    assert first['opacity'] == '0' and first['position'] == 'absolute' and first['z'] == '-1', first
    assert first['duration'] == '0.45s' and first['property'] == 'opacity', first
    assert 'linear-gradient' in first['image'], first
    fill = evaluate(f'getComputedStyle(document.querySelector({json.dumps(ROWS)}+".active")).backgroundColor')
    assert fill == 'rgba(0, 0, 0, 0)', ('the active row must not keep the old instant fill', fill)

    # Playback moves the highlight; the previous wash fades out while the next fades in.
    evaluate(f'playTo({start(2)}+0.1)')
    settle()
    assert active() == [2], active()
    assert wash(2)['opacity'] == '1'
    evaluate(f'playTo({start(3)}+0.1)')
    frames()
    assert active() == [3], active()
    crossing = (wash(2)['running'], wash(3)['running'])
    assert crossing == (['opacity'], ['opacity']), crossing
    c.screenshot(out / 'active-reply-crossfade.png')
    settle()
    assert (wash(2)['opacity'], wash(3)['opacity']) == ('0', '1')
    assert boxes() == still, 'rows moved when the active reply changed'

    # Contrast of reply text, timestamp and speaker name on the full-strength wash.
    contrast = evaluate('''(()=>{const row=document.querySelector('#speech-feed .utterance.active');
      const tint=getComputedStyle(document.documentElement).getPropertyValue('--vd-accent-tint').trim();
      const probe=document.createElement('i');probe.style.color=tint;document.body.append(probe);const bg=getComputedStyle(probe).color;probe.remove();
      const rgb=v=>v.match(/[\\d.]+/g).slice(0,3).map(Number),lum=c=>{const [r,g,b]=c.map(x=>{x/=255;return x<=0.03928?x/12.92:((x+0.055)/1.055)**2.4});return 0.2126*r+0.7152*g+0.0722*b};
      const ratio=(a,b)=>{const [x,y]=[lum(rgb(a)),lum(rgb(b))].sort((p,q)=>q-p);return (x+0.05)/(y+0.05)};
      const parts={text:row.querySelector('.subtitle-original'),time:row.querySelector('.timestamp'),speaker:row.querySelector('.speaker-select,.reply-heading>strong')};
      return Object.fromEntries(Object.entries(parts).filter(([,e])=>e).map(([k,e])=>[k,Math.round(ratio(getComputedStyle(e).color,bg)*100)/100]))})()''')
    assert contrast['text'] >= 4.5, contrast

    # Hover keeps the wash; the inline editor opens inside the active reply without moving others.
    row3 = evaluate(f'(()=>{{const p=document.querySelector(\'{FEED} [data-speech-index="3"] [data-quick-reply]\');p.scrollIntoView({{block:"center",behavior:"instant"}});const b=p.getBoundingClientRect();return [b.left+4,b.top+b.height/2]}})()')
    c.call('Input.dispatchMouseEvent', type='mouseMoved', x=row3[0], y=row3[1])
    frames()
    assert wash(3)['opacity'] == '1'
    c.click(f'{FEED} [data-speech-index="3"] [data-quick-reply]')
    wait_for(lambda: evaluate('document.activeElement?.matches(".quick-reply-editor textarea")'), timeout=8)
    assert active() == [3] and wash(3)['opacity'] == '1'
    assert evaluate(f'document.elementFromPoint({row3[0]},{row3[1]})?.matches(".quick-reply-editor textarea")')
    c.screenshot(out / 'active-reply-editing.png')

    # A live update while the editor is open does not re-render or animate under it.
    evaluate('document.activeElement.value+=" правка"')
    live_count = total - 2
    evaluate(f'liveFixture.on=true;liveFixture.running=true;liveFixture.count={live_count};liveFixture.stamp++')
    evaluate('recordingSelection.refresh()')
    evaluate('new Promise(r=>setTimeout(r,600))')
    assert evaluate('document.activeElement?.matches(".quick-reply-editor textarea")&&document.activeElement.value.endsWith(" правка")')
    assert fresh() == []
    c.call('Input.dispatchKeyEvent', type='keyDown', key='Escape', code='Escape', windowsVirtualKeyCode=27)
    c.call('Input.dispatchKeyEvent', type='keyUp', key='Escape', code='Escape', windowsVirtualKeyCode=27)
    wait_for(lambda: not evaluate('speechReplyEditing()'), timeout=5)

    # Recognition running with auto-follow: first the shorter list (no rows are new against the
    # full list), then two more replies arrive and only those rise in, once.
    live(True, live_count)
    assert fresh() == [], fresh()
    evaluate('document.querySelector("#follow").checked=true')
    live(True, total)
    arrived = fresh()
    assert arrived == [[total - 2, ['vd-enter']], [total - 1, ['vd-enter']]], arrived
    animation = evaluate(f'(()=>{{const s=getComputedStyle(document.querySelector(\'{FEED} [data-speech-index="{total - 1}"]\'));return [s.animationName,s.animationDuration,s.animationTimingFunction]}})()')
    assert animation[0] == 'vd-enter' and animation[1] == '0.25s', animation
    settle()
    assert fresh() == [], 'the arrival class must be dropped after one run'
    assert evaluate(f'(()=>{{const f=document.querySelector({json.dumps(FEED)});return f.scrollHeight-f.clientHeight-f.scrollTop<=1}})()'), 'auto-follow left the bottom'
    c.screenshot(out / 'active-reply-live.png')
    # Re-render of the same replies (another poll with changed metadata): no animation.
    live(True, total)
    assert fresh() == [], fresh()
    # The highlight survives a re-render.
    evaluate('document.querySelector("#follow").checked=false')
    evaluate(f'playTo({start(5)}+0.1)')
    frames()
    assert active() == [5], active()

    # Find highlights paint over the wash.
    evaluate('transcriptFind.open(false)')
    c.call('Input.insertText', text='Реплика')
    wait_for(lambda: evaluate('transcriptFind.state().count') > 0, timeout=5)
    assert evaluate('CSS.highlights.get("vd-find").size') > 0
    hit = evaluate(f'[...CSS.highlights.get("vd-find")].some(r=>r.startContainer.parentElement.closest(\'[data-speech-index="5"]\'))')
    assert hit
    c.screenshot(out / 'active-reply-find.png')
    c.call('Input.dispatchKeyEvent', type='keyDown', key='Escape', code='Escape', windowsVirtualKeyCode=27)
    c.call('Input.dispatchKeyEvent', type='keyUp', key='Escape', code='Escape', windowsVirtualKeyCode=27)

    # Motion off: the wash still shows at once, no transition and no arrival animation.
    def assert_still(label):
        evaluate(f'playTo({start(6)}+0.1)')
        frames()
        assert active() == [6], (label, active())
        now = wash(6)
        assert now['opacity'] == '1' and now['running'] == [] and set(now['duration'].split(', ')) == {'0s'}, (label, now)
        live(True, total - 1)
        live(True, total)
        assert fresh() == [], (label, fresh())

    evaluate('vdMotion.set(false)')
    wait_for(lambda: evaluate('document.documentElement.dataset.motion') == 'off', timeout=5)
    assert_still('switch off')
    evaluate('vdMotion.set(true)')
    wait_for(lambda: evaluate('document.documentElement.dataset.motion') is None, timeout=5)
    c.call('Emulation.setEmulatedMedia', features=[{'name': 'prefers-reduced-motion', 'value': 'reduce'}])
    try:
        assert_still('reduced motion')
    finally:
        c.call('Emulation.setEmulatedMedia', features=[])

    # A selection change (version switch) starts a new baseline: nothing rises in.
    live(True, total - 3)
    evaluate('document.dispatchEvent(new CustomEvent("recording-selection",{detail:{}}))')
    live(True, total)
    assert fresh() == [], fresh()
    evaluate('liveFixture.on=false')
    evaluate(f'localStorage.removeItem({json.dumps(KEY)})')
    assert evaluate('window.uiErrors') == [], evaluate('window.uiErrors')
    print('PASS: active reply wash follows playback and cross-fades (0.45s opacity, ::before under the text, no row'
          f' movement, text contrast {contrast}); hover, inline editor and find highlights keep working; live replies'
          ' rise in once (vd-enter 0.25s) only when new, not on re-render, open editor or selection change; auto-follow'
          ' stays at the bottom; «Анимации» off and reduced motion show the wash with no transition or arrival', flush=True)
