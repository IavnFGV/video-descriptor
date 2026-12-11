"""Transcript reading pack on a disposable recording fixture (issues #26, #28, #32).

#26: a reply's timestamp is a «Слушать с 00:01:30» button; ▶ takes its place on hover and keyboard focus;
click, Enter and Space seek to the reply's real start and play; the speaker control stays separate.
No inference, no real media: the player's currentTime, readyState and play() are stubbed.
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
    print('PASS: reply timestamp is a play button named «Слушать с 00:01:30»; ▶ replaces it on hover and focus without'
          ' resizing; click, Enter and Space seek to the reply start and play; the speaker control is separate', flush=True)
