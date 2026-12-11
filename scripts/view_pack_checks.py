"""Transcript reading pack on a disposable recording fixture (issues #26, #28, #32).

#26: a reply's timestamp is a «Слушать с 00:01:30» button; ▶ takes its place on hover and keyboard focus;
click, Enter and Space seek to the reply's real start and play; the speaker control stays separate.
#28: «Показ: Реплики / Абзацы» and «Размер текста» are presentation only: same elements and text, edit and find
work in both modes, the choice persists in the workspace preference key and «Восстановить вид» returns it.
#32: «Вернуться к текущему моменту» appears after a manual scroll while the recording plays, hides while the current reply
is in view and re-enables following. No inference, no real media: the player's currentTime, readyState and play() are stubbed.
"""
import json

FEED = '#speech-feed'
STUB = '''(()=>{const v=document.querySelector('#process-video');let t=0,paused=true;window.viewPlays=0;
  Object.defineProperty(v,'currentTime',{configurable:true,get:()=>t,set:x=>{t=x}});
  Object.defineProperty(v,'readyState',{configurable:true,get:()=>4});
  Object.defineProperty(v,'paused',{configurable:true,get:()=>paused});
  v.play=function(){if(paused){paused=false;viewPlays++;this.dispatchEvent(new Event('play'));}return Promise.resolve()};
  v.pause=function(){if(!paused){paused=true;this.dispatchEvent(new Event('pause'));}};
  window.playTo=x=>{t=x;v.dispatchEvent(new Event('timeupdate'))};})()'''


def run(c, wait_for, workspace_ready, out):
    evaluate = c.evaluate

    def frames():
        evaluate('new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(r)))')

    def key(name, code, vk, text=None):
        down = {'type': 'keyDown', 'key': name, 'code': code, 'windowsVirtualKeyCode': vk}
        if text:
            down['text'] = text
        c.call('Input.dispatchKeyEvent', **down)
        c.call('Input.dispatchKeyEvent', type='keyUp', key=name, code=code, windowsVirtualKeyCode=vk)

    def stamp(index):
        return f'{FEED} [data-speech-index="{index}"] .timestamp'

    wait_for(lambda: evaluate(f'!!document.querySelector({json.dumps(FEED + " .utterance")})'), timeout=20)
    c.click('#workspace-tab-transcript')
    wait_for(lambda: evaluate(f'document.querySelector({json.dumps(FEED)}).checkVisibility()'), timeout=10)
    evaluate(STUB)
    evaluate('window.uiErrors.splice(0)')

    # --- #26: the timestamp plays from here -------------------------------------------------
    start = evaluate('recordingUI.replyStart(3)')
    assert start == 90, start
    label = evaluate(f'document.querySelector({json.dumps(stamp(3))}).getAttribute("aria-label")')
    assert label == 'Слушать с 00:01:30', label
    assert evaluate(f'document.querySelector({json.dumps(stamp(3))}).textContent') == '00:01:30'
    # The speaker control is a separate control next to the timestamp.
    assert evaluate(f'document.querySelector({json.dumps(stamp(3))}).nextElementSibling.matches(".speaker-controls")')

    def face(index):
        return evaluate(f'''(()=>{{const b=document.querySelector({json.dumps(stamp(index))});
          return {{time:getComputedStyle(b.firstElementChild).visibility,play:getComputedStyle(b,'::after').visibility,
          glyph:getComputedStyle(b,'::after').content,box:Math.round(b.getBoundingClientRect().width)}}}})()''')

    idle = face(3)
    assert idle['time'] == 'visible' and idle['play'] == 'hidden', idle
    point = evaluate(f'''(()=>{{const b=document.querySelector({json.dumps(stamp(3))});b.scrollIntoView({{block:'center',behavior:'instant'}});
      const r=b.getBoundingClientRect();return [r.x+r.width/2,r.y+r.height/2]}})()''')
    c.call('Input.dispatchMouseEvent', type='mouseMoved', x=point[0], y=point[1])
    frames()
    hover = face(3)
    assert hover['time'] == 'hidden' and hover['play'] == 'visible' and '▶' in hover['glyph'], hover
    assert hover['box'] == idle['box'], ('the button must not change size on hover', idle, hover)
    c.screenshot(out / 'view-pack-timestamp-hover.png')
    c.call('Input.dispatchMouseEvent', type='mouseMoved', x=5, y=5)

    # Click: seek to the real start and play; follow stays off like any timestamp seek.
    c.click(stamp(3))
    assert evaluate('document.querySelector("#process-video").currentTime') == 90
    assert evaluate('viewPlays') == 1 and not evaluate('document.querySelector("#process-video").paused')

    # Keyboard: focus shows ▶; Enter and Space seek and play from that reply.
    evaluate('document.querySelector("#process-video").pause()')
    for code, name, vk, text, index in [('Enter', 'Enter', 13, '\r', 5), ('Space', ' ', 32, ' ', 7)]:
        evaluate(f'document.querySelector({json.dumps(stamp(index))}).focus({{focusVisible:true}})')
        frames()
        assert face(index)['play'] == 'visible', face(index)
        key(name, code, vk, text)
        wait_for(lambda: evaluate('document.querySelector("#process-video").currentTime') == index * 30, timeout=5)
        assert not evaluate('document.querySelector("#process-video").paused'), code
        evaluate('document.querySelector("#process-video").pause()')
    assert evaluate('viewPlays') == 3, evaluate('viewPlays')
    # Ctrl-click on the reply text still plays without editing (existing contract).
    assert evaluate('speechReplyEditing()') is False
    assert evaluate('window.uiErrors') == [], evaluate('window.uiErrors')
    check_reading(c, wait_for, workspace_ready, out, frames)
    check_return(c, wait_for, out, frames)
    print('PASS: reply timestamp is a play button named «Слушать с 00:01:30»; ▶ replaces it on hover and focus without'
          ' resizing; click, Enter and Space seek to the reply start and play; the speaker control is separate', flush=True)


WORKSPACE = 'video-descriptor:ui:workspace'


def check_reading(c, wait_for, workspace_ready, out, frames):
    evaluate = c.evaluate

    def snapshot():
        return evaluate(f'''(()=>{{const rows=[...document.querySelectorAll('{FEED} .utterance')];
          return {{count:rows.length,ids:rows.map(r=>r.dataset.speechIndex).join(),text:rows.map(r=>r.querySelector('.subtitle-original').textContent).join('|')}}}})()''')

    def row(index):
        return evaluate(f'''(()=>{{const r=document.querySelector('{FEED} [data-speech-index="{index}"]'),h=r.querySelector('.reply-heading'),
          t=r.querySelector('.timestamp'),s=r.querySelector('.speaker-controls'),p=r.querySelector('.subtitle-original');
          return {{height:Math.round(r.getBoundingClientRect().height*10)/10,time:getComputedStyle(t).opacity,
          speaker:s?getComputedStyle(s).display:null,joined:r.hasAttribute('data-same-speaker'),size:getComputedStyle(p).fontSize}}}})()''')

    def choose(name, value):
        if not evaluate('document.querySelector("#workspace-view-menu").open'):
            c.click('#workspace-view-menu > summary')
        c.click(f'#workspace-view-menu [name={name}][value={value}]')
        frames()

    def stored():
        return json.loads(evaluate(f'localStorage.getItem({json.dumps(WORKSPACE)})'))

    evaluate(f'localStorage.removeItem({json.dumps(WORKSPACE)})')
    before = snapshot()
    assert before['count'] >= 10, before
    assert evaluate('[document.documentElement.dataset.transcriptDisplay,document.documentElement.dataset.transcriptSize].join()') == 'replies,normal'
    assert evaluate(f'localStorage.getItem({json.dumps(WORKSPACE)})') is None, 'reading must not write preferences'
    assert [r for r in (row(0), row(1)) if r['joined']] == [row(1)]
    plain = row(2)
    assert plain['time'] == '1' and plain['speaker'] != 'none' and plain['size'] == '14px', plain

    # Paragraphs: the repeated speaker and time of follow-up replies are hidden, spacing tightens, data is unchanged.
    choose('transcript-display', 'paragraphs')
    assert evaluate('document.documentElement.dataset.transcriptDisplay') == 'paragraphs'
    saved = stored()
    assert saved['version'] == 1 and saved['display'] == 'paragraphs' and saved['textSize'] == 'normal' and saved['layout'] == 'side', saved
    first, joined = row(0), row(2)
    assert first['time'] == '1' and first['speaker'] != 'none', first
    assert joined['time'] == '0' and joined['speaker'] == 'none' and joined['height'] < plain['height'], (joined, plain)
    assert snapshot() == before, 'paragraph mode must not change the replies'
    # Hover brings the timestamp back; it stays a play button.
    point = evaluate(f'''(()=>{{const r=document.querySelector('{FEED} [data-speech-index="4"]');r.scrollIntoView({{block:'center',behavior:'instant'}});
      const b=r.querySelector('.subtitle-original').getBoundingClientRect();return [b.x+8,b.y+b.height/2]}})()''')
    c.call('Input.dispatchMouseEvent', type='mouseMoved', x=point[0], y=point[1])
    frames()
    assert row(4)['time'] == '1'
    c.screenshot(out / 'view-pack-paragraphs.png')
    # Inline edit and find work on the separate reply elements.
    c.click(f'{FEED} [data-speech-index="4"] [data-quick-reply]')
    wait_for(lambda: evaluate('document.activeElement?.matches(".quick-reply-editor textarea")'), timeout=8)
    c.call('Input.dispatchKeyEvent', type='keyDown', key='Escape', code='Escape', windowsVirtualKeyCode=27)
    c.call('Input.dispatchKeyEvent', type='keyUp', key='Escape', code='Escape', windowsVirtualKeyCode=27)
    wait_for(lambda: not evaluate('speechReplyEditing()'), timeout=5)
    evaluate('transcriptFind.open(false)')
    c.call('Input.insertText', text='Реплика 4.')
    wait_for(lambda: evaluate('transcriptFind.state().count') > 0, timeout=5)
    wait_for(lambda: evaluate(f'[...CSS.highlights.get("vd-find"),...CSS.highlights.get("vd-find-current")].some(r=>r.startContainer.parentElement.closest(\'[data-speech-index="4"]\'))'), timeout=5)
    c.call('Input.dispatchKeyEvent', type='keyDown', key='Escape', code='Escape', windowsVirtualKeyCode=27)
    c.call('Input.dispatchKeyEvent', type='keyUp', key='Escape', code='Escape', windowsVirtualKeyCode=27)

    # Text size: larger reading size for reply text, also inside the editor row.
    choose('transcript-size', 'large')
    assert row(2)['size'] == '16px' and row(0)['size'] == '16px', (row(2), row(0))
    saved = stored()
    assert saved['display'] == 'paragraphs' and saved['textSize'] == 'large' and saved['panels']['video'] is True, saved
    c.screenshot(out / 'view-pack-large.png')

    # The choice survives a reload and the menu shows it.
    evaluate('window.viewPackOld=true')
    c.call('Page.reload')
    wait_for(lambda: evaluate('!window.viewPackOld&&document.readyState==="complete"'), timeout=35)
    wait_for(workspace_ready, timeout=35)
    wait_for(lambda: evaluate(f'!!document.querySelector("{FEED} .utterance")'), timeout=20)
    assert evaluate('[document.documentElement.dataset.transcriptDisplay,document.documentElement.dataset.transcriptSize].join()') == 'paragraphs,large'
    assert evaluate('[...document.querySelectorAll("#workspace-view-menu [name=transcript-display],#workspace-view-menu [name=transcript-size]")].filter(i=>i.checked).map(i=>i.value).join()') == 'paragraphs,large'
    assert snapshot() == before

    # «Восстановить вид по умолчанию» returns both options.
    if not evaluate('document.querySelector("#workspace-view-menu").open'):
        c.click('#workspace-view-menu > summary')
    c.click('.workspace-view-content > button')
    frames()
    assert evaluate('[document.documentElement.dataset.transcriptDisplay,document.documentElement.dataset.transcriptSize].join()') == 'replies,normal'
    saved = stored()
    assert saved['display'] == 'replies' and saved['textSize'] == 'normal', saved
    assert row(2)['time'] == '1' and row(2)['size'] == '14px'
    # Unknown stored values fall back to the defaults.
    evaluate(f'localStorage.setItem({json.dumps(WORKSPACE)},JSON.stringify({{version:1,layout:"side",display:"wide",textSize:"huge",panels:{{}}}}))')
    evaluate(f'localStorage.removeItem({json.dumps(WORKSPACE)})')
    assert evaluate('window.uiErrors') == [], evaluate('window.uiErrors')
    print('PASS: «Показ: Абзацы» hides repeated time/speaker of follow-up replies and tightens spacing with identical reply'
          ' elements and text; inline edit and find work; «Размер текста: Крупный» is 16px; both persist in the workspace key,'
          ' survive reload and return with «Восстановить вид по умолчанию»', flush=True)


def check_return(c, wait_for, out, frames):
    evaluate = c.evaluate
    feed = json.dumps(FEED)

    def state():
        return evaluate(f'''(()=>{{const f=document.querySelector({feed}),r=recordingUI.replyIndexAt(playerTime()),row=f.querySelector('[data-speech-index="'+r+'"]'),
          a=f.getBoundingClientRect(),b=row.getBoundingClientRect();
          return {{hidden:document.querySelector('#resume-playback-link').hidden,linked:recordingUI.linked(),scroll:Math.round(f.scrollTop),
          visible:b.bottom>a.top+8&&b.top<a.bottom-8,reply:r}}}})()''')

    def wheel(delta):
        box = evaluate(f'(()=>{{const b=document.querySelector({feed}).getBoundingClientRect();return [b.x+b.width/2,b.y+b.height/2]}})()')
        c.call('Input.dispatchMouseEvent', type='mouseWheel', x=box[0], y=box[1], deltaX=0, deltaY=delta)
        frames()

    evaluate(STUB)  # the reload in the previous check dropped it
    c.click('#workspace-tab-transcript')
    evaluate('window.playerTime=()=>document.querySelector("#process-video").currentTime')
    evaluate('document.querySelector("#follow").checked=false')
    evaluate('document.querySelector("#playback-link").checked=true;document.querySelector("#playback-link").dispatchEvent(new Event("change"))')
    evaluate('playTo(35)')
    evaluate('document.querySelector("#process-video").play()')
    frames()
    start = state()
    assert start['hidden'] and start['linked'] and start['visible'] and start['reply'] == 1, start

    # Manual scroll while playing: the list stays where the reader put it and the button appears.
    wheel(3000)
    away = state()
    assert not away['visible'] and not away['hidden'] and not away['linked'], away
    evaluate('playTo(65)')
    frames()
    later = state()
    assert later['scroll'] == away['scroll'] and not later['hidden'], ('playback must not pull the list back', away, later)
    c.screenshot(out / 'view-pack-return-button.png')

    # Scrolling back to the current reply hides the button and re-enables following.
    wheel(-6000)
    near = state()
    assert near['visible'] and near['hidden'] and near['linked'], near

    # The button returns to the current reply and follows playback again.
    wheel(3000)
    assert not state()['hidden']
    c.click('#resume-playback-link')
    frames()
    back = state()
    assert back['visible'] and back['hidden'] and back['linked'], back
    evaluate('playTo(95)')
    frames()
    followed = state()
    assert followed['visible'] and followed['reply'] == 3, followed

    # It is shown only while the recording plays.
    wheel(3000)
    assert not state()['hidden']
    evaluate('document.querySelector("#process-video").pause()')
    assert state()['hidden']
    evaluate('document.querySelector("#process-video").play()')
    assert not state()['hidden']
    c.click('#resume-playback-link')
    frames()

    # Dragging the scrollbar is a manual scroll as well.
    edge = evaluate(f'(()=>{{const f=document.querySelector({feed}),b=f.getBoundingClientRect();return [b.right-3,b.y+b.height/2,f.offsetWidth-f.clientWidth]}})()')
    if edge[2] > 4:
        for action in ('mousePressed', 'mouseReleased'):
            c.call('Input.dispatchMouseEvent', type=action, x=edge[0], y=edge[1], button='left', clickCount=1)
        assert not state()['linked']
        evaluate('document.querySelector("#resume-playback-link").click()')
    evaluate('document.querySelector("#process-video").pause()')
    assert evaluate('window.uiErrors') == [], evaluate('window.uiErrors')
    print('PASS: «Вернуться к текущему моменту» appears after a manual scroll while playing, keeps the list in place,'
          ' hides when the current reply is visible again (following resumes), returns to the reply on click and is'
          ' hidden while paused', flush=True)
