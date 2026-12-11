"""Playback controls on a disposable recording fixture (issue #13).

Real key input through CDP while the in-place reply editor and the notes editor are
focused: play/pause, -/+5 s, replay of the current reply, speed shortcuts and the
speed button, persistence across a reload, rewind after a pause (not after a seek),
and the «Сочетания клавиш» dialog (focus, Escape, no playback behind it).
The media element is stubbed: no real decoding happens in headless Edge.
"""
import json

ALT, CTRL, SHIFT = 1, 2, 8
FEED = '#speech-feed [data-quick-reply]'
KEYS = {'Space': (' ', 32), 'Comma': (',', 188), 'Period': ('.', 190), 'Escape': ('Escape', 27),
        'ArrowRight': ('ArrowRight', 39), 'KeyA': ('a', 65)}
STUB = '''(()=>{const v=document.querySelector('#process-video');window.playbackPlays=0;let paused=true;
  Object.defineProperty(v,'paused',{configurable:true,get:()=>paused});
  v.play=function(){if(paused){paused=false;playbackPlays++;this.dispatchEvent(new Event('play'));}return Promise.resolve()};
  v.pause=function(){if(!paused){paused=true;this.dispatchEvent(new Event('pause'));}};})()'''


def run(c, wait_for, workspace_ready, out):
    evaluate = c.evaluate

    def key(code, modifiers=0, text=None, key_name=None):
        name, vk = KEYS[code]
        down = {'type': 'keyDown', 'key': key_name or name, 'code': code, 'windowsVirtualKeyCode': vk, 'modifiers': modifiers}
        if text:
            down['text'] = text
        c.call('Input.dispatchKeyEvent', **down)
        c.call('Input.dispatchKeyEvent', type='keyUp', key=key_name or name, code=code, windowsVirtualKeyCode=vk, modifiers=modifiers)

    def time():
        return evaluate('document.querySelector("#process-video").currentTime')

    def set_time(value):
        evaluate(f'document.querySelector("#process-video").currentTime={value}')

    def state():
        return evaluate('''(()=>{const v=document.querySelector('#process-video'),a=document.activeElement;
          return {time:v.currentTime,paused:v.paused,plays:playbackPlays,rate:v.playbackRate,pitch:v.preservesPitch,
          button:document.querySelector('#playback-rate').textContent,name:document.querySelector('#playback-rate').getAttribute('aria-label'),editing:speechReplyEditing(),
          value:a?.matches('.quick-reply-editor textarea')?a.value:null}})()''')

    def open_editor(position):
        evaluate(f'''(()=>{{const p=document.querySelectorAll({json.dumps(FEED)})[{position}];
          p.scrollIntoView({{block:'center',behavior:'instant'}});}})()''')
        c.click(f'#speech-feed .utterance:nth-child({position + 1}) [data-quick-reply]')
        wait_for(lambda: evaluate('document.activeElement?.matches(".quick-reply-editor textarea")'), timeout=8)

    wait_for(lambda: evaluate(f'!!document.querySelector({json.dumps(FEED)})'))
    c.click('#workspace-tab-transcript')
    wait_for(lambda: evaluate(f'document.querySelector({json.dumps(FEED)}).checkVisibility()'))
    evaluate('localStorage.removeItem("video-descriptor:ui:playback")')
    evaluate(STUB)
    loading_errors = evaluate('window.uiErrors.splice(0)')
    if loading_errors:
        print('Note: errors before playback checks started:', loading_errors, flush=True)
    assert evaluate('document.querySelector("#shared-player .player-actions").firstElementChild.id') == 'playback-rate'
    assert state()['button'] == '1×' and state()['name'] == 'Скорость 1×' and state()['rate'] == 1 and state()['pitch'] is True

    # Shortcuts while typing in the in-place reply editor: the text and the editor stay as they are.
    open_editor(2)
    c.call('Input.insertText', text='черновик')
    typed = state()['value']
    set_time(100)
    key('Space', CTRL, text=' ')
    s = state()
    assert s['plays'] == 1 and not s['paused'] and s['editing'] and s['value'] == typed, s
    key('Comma', CTRL)
    assert state()['time'] == 95
    key('Period', CTRL)
    key('Period', CTRL, key_name='ю')  # Russian layout: the same key position
    assert state()['time'] == 105
    key('Comma', CTRL, key_name='б')
    assert state()['time'] == 100

    # Pause, then resume 1.5 s earlier.
    key('Space', CTRL, text=' ')
    s = state()
    assert s['paused'] and s['value'] == typed, s
    key('Space', CTRL, text=' ')
    s = state()
    assert not s['paused'] and s['time'] == 98.5 and s['plays'] == 2, s

    # A seek during the pause cancels the rewind.
    key('Space', CTRL, text=' ')
    set_time(300)
    key('Space', CTRL, text=' ')
    assert state()['time'] == 300

    # Replay the reply being edited from its genuine start (reply 2 starts at 60 s).
    key('Space', CTRL | SHIFT, text=' ')
    s = state()
    assert s['time'] == 60 and not s['paused'] and s['value'] == typed and s['editing'], s

    # Speed shortcuts in the editor, then the button cycles; preservesPitch stays on.
    key('Period', CTRL | SHIFT)
    assert state()['rate'] == 1.25 and state()['button'] == '1,25×'
    for _ in range(3):
        key('Comma', CTRL | SHIFT)
    assert state()['rate'] == 0.75 and state()['button'] == '0,75×'
    assert state()['value'] == typed
    # The #12 keys still belong to the editor: Escape cancels the draft.
    key('Escape')
    wait_for(lambda: not evaluate('speechReplyEditing()'))
    c.click('#playback-rate')
    assert state()['rate'] == 1
    for _ in range(4):
        c.click('#playback-rate')
    assert state()['rate'] == 2 and state()['button'] == '2×'
    c.click('#playback-rate')
    assert state()['rate'] == 0.75
    c.click('#playback-rate')
    c.click('#playback-rate')
    c.click('#playback-rate')
    assert state()['rate'] == 1.5 and state()['pitch'] is True
    assert json.loads(evaluate('localStorage.getItem("video-descriptor:ui:playback")')) == {'version': 1, 'rate': 1.5}

    # Without a focused reply, the reply under the playhead is replayed.
    evaluate('document.activeElement.blur()')
    set_time(135)
    key('Space', CTRL | SHIFT, text=' ')
    assert state()['time'] == 120

    # The speaker timeline keeps its own arrow keys.
    evaluate('document.querySelector("#process-video").pause()')
    set_time(10)
    evaluate('document.querySelector("#speaker-timeline").focus()')
    key('ArrowRight')
    assert state()['time'] == 15

    # In the notes editor the shortcuts drive the shared player without touching the text.
    c.click('#workspace-tab-notes')
    wait_for(lambda: evaluate('!!document.querySelector("#report-editor").contentDocument?.querySelector(".CodeMirror")'), timeout=20)
    evaluate('''window.reviewFrame=document.querySelector("#report-editor");window.reviewDoc=reviewFrame.contentDocument;
      reviewDoc.querySelector("[data-notes-view=edit]").click();reviewDoc.querySelector(".CodeMirror textarea").focus()''')
    set_time(40)
    key('Period', CTRL)
    key('Space', CTRL, text=' ')
    s = state()
    assert s['time'] == 45 and not s['paused'], s
    assert not evaluate('reviewFrame.contentWindow.notesEditorDirty()')
    key('Space', CTRL, text=' ')
    assert state()['paused']

    # Help: the shortcuts dialog lists playback and #12 editing keys; nothing plays behind it.
    c.call('Emulation.setDeviceMetricsOverride', width=1200, height=800, deviceScaleFactor=1, mobile=False)
    evaluate('document.querySelector("#desktop-help-menu").open=true')
    c.click('#desktop-shortcuts-open')
    wait_for(lambda: evaluate('document.querySelector("#desktop-shortcuts-dialog").open'))
    assert evaluate('document.activeElement===document.querySelector("#desktop-shortcuts-dialog .vd-actions button")')
    assert evaluate('document.querySelector("#desktop-shortcuts-dialog").scrollTop') == 0
    text = c.visible_text('#desktop-shortcuts-dialog')
    for expected in ['Ctrl+Пробел', 'Ctrl+Shift+Пробел', 'Ctrl+,', 'Ctrl+Shift+.', 'Shift+Enter', 'Ctrl+Enter', 'Esc', 'Ctrl+щелчок', 'PageUp']:
        assert expected in text, expected
    plays = state()['plays']
    key('Space', CTRL, text=' ')
    assert state()['plays'] == plays and state()['paused']
    assert evaluate('document.querySelector("#desktop-shortcuts-dialog").open')  # Ctrl+Space did not press «Закрыть»
    evaluate('new Promise(r=>setTimeout(()=>requestAnimationFrame(()=>requestAnimationFrame(r)),200))')
    c.screenshot(out / 'playback-shortcuts-dialog.png')
    key('Escape')
    wait_for(lambda: not evaluate('document.querySelector("#desktop-shortcuts-dialog").open'))
    wait_for(lambda: evaluate('document.activeElement===document.querySelector("#desktop-help-menu summary")'), timeout=10)

    # The speed survives reopening the recording.
    c.click('#workspace-tab-transcript')
    c.call('Page.reload')
    wait_for(workspace_ready, timeout=35)
    wait_for(lambda: evaluate('!!document.querySelector("#playback-rate")'))
    assert evaluate('[document.querySelector("#process-video").playbackRate,document.querySelector("#playback-rate").textContent]') == [1.5, '1,5×']
    evaluate('new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(r)))')
    c.screenshot(out / 'playback-speed-button.png')
    assert evaluate('window.uiErrors') == [], evaluate('window.uiErrors')
    print('PASS: Ctrl+Space/Ctrl+,/Ctrl+./Ctrl+Shift+Space in the reply editor and notes editor, Russian layout,'
          ' rewind after pause and not after seek, speed shortcuts and button, persisted speed, timeline keys,'
          ' shortcuts dialog focus/Escape', flush=True)
