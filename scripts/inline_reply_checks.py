"""In-place reply editing on a disposable recording fixture (issue #12).

Real pointer and key input through CDP: click-to-caret, carried selection, Escape,
Enter/Tab/arrow navigation, blur save, save-error retention and Ctrl/Alt+click playback.
Saves go through the real /api/speech-edit into the temporary fixture only.
"""
import json

KEYS = {'Escape': 27, 'Enter': 13, 'Tab': 9, 'ArrowUp': 38, 'ArrowDown': 40}
ALT, CTRL, SHIFT = 1, 2, 8
FEED = '#speech-feed [data-quick-reply]'


def run(c, wait_for, root, out):
    evaluate = c.evaluate

    def key(name, modifiers=0, text=None):
        down = {'type': 'keyDown', 'key': name, 'code': name, 'windowsVirtualKeyCode': KEYS[name], 'modifiers': modifiers}
        if text:
            down['text'] = text
        c.call('Input.dispatchKeyEvent', **down)
        c.call('Input.dispatchKeyEvent', type='keyUp', key=name, code=name, windowsVirtualKeyCode=KEYS[name], modifiers=modifiers)

    def press(x, y, modifiers=0, release_at=None):
        c.call('Input.dispatchMouseEvent', type='mouseMoved', x=x, y=y)
        c.call('Input.dispatchMouseEvent', type='mousePressed', x=x, y=y, button='left', clickCount=1, modifiers=modifiers)
        if release_at:
            c.call('Input.dispatchMouseEvent', type='mouseMoved', x=release_at[0], y=release_at[1], button='left', buttons=1)
            x, y = release_at
        c.call('Input.dispatchMouseEvent', type='mouseReleased', x=x, y=y, button='left', clickCount=1, modifiers=modifiers)

    def char_point(position, char):
        # Left edge of a character inside the position-th reply text, where a click puts the caret before it.
        return evaluate(f'''(()=>{{const p=document.querySelectorAll({json.dumps(FEED)})[{position}];
          p.scrollIntoView({{block:'center',behavior:'instant'}});const r=document.createRange();
          r.setStart(p.firstChild,{char});r.setEnd(p.firstChild,{char}+1);const b=r.getBoundingClientRect();
          return [b.left+1,b.top+b.height/2]}})()''')

    def editor():
        return evaluate('''(()=>{const a=document.activeElement,p=a?.closest('.quick-reply-editor');if(!p)return null;
          return {position:[...document.querySelectorAll('#speech-feed [data-quick-reply]')].indexOf(p),value:a.value,
          start:a.selectionStart,end:a.selectionEnd,error:p.querySelector('[role=status]').hidden?'':p.querySelector('[role=status]').textContent,
          actions:!p.querySelector('.vd-actions').hidden,busy:p.hasAttribute('aria-busy')}})()''')

    def wait_editor(position):
        wait_for(lambda: (editor() or {}).get('position') == position and not editor()['busy'], timeout=8)
        return editor()

    def posts():
        return evaluate('window.inlineEditPosts')

    wait_for(lambda: evaluate(f'!!document.querySelector({json.dumps(FEED)})'))
    c.click('#workspace-tab-transcript')
    wait_for(lambda: evaluate(f'document.querySelector({json.dumps(FEED)}).checkVisibility()'))
    folder = evaluate('document.querySelector("#recording-speech").value')
    edits_file = root / 'output' / folder / 'transcript-edits.json'

    def saved():
        return json.loads(edits_file.read_text(encoding='utf-8'))
    original = evaluate(f'[...document.querySelectorAll({json.dumps(FEED)})].slice(0,5).map(p=>p.textContent)')
    evaluate('''window.inlineEditPosts=0;window.inlinePlays=0;const inlineFetch=window.fetch;
      window.fetch=(url,options)=>{if(url==='/api/speech-edit'&&options?.method==='POST')inlineEditPosts++;return inlineFetch(url,options)};
      HTMLMediaElement.prototype.play=function(){inlinePlays++;return Promise.resolve()}''')
    assert not evaluate('speechReplyEditing()')
    # Errors from loading the fixture page are reported, not attributed to editing.
    loading_errors = evaluate('window.uiErrors.splice(0)')
    if loading_errors:
        print('Note: errors before editing started:', loading_errors, flush=True)

    # Click puts the caret where it landed; Escape discards typed text without a request.
    press(*char_point(0, 8))
    state = wait_editor(0)
    assert state['start'] == state['end'] == 8, state
    c.call('Input.insertText', text='X')
    key('Escape')
    wait_for(lambda: not evaluate('speechReplyEditing()'))
    assert evaluate(f'document.querySelectorAll({json.dumps(FEED)})[0].textContent') == original[0]
    assert evaluate(f'document.activeElement===document.querySelectorAll({json.dumps(FEED)})[0]')
    assert posts() == 0

    # A mouse-drag selection carries into the field.
    press(*char_point(0, 0), release_at=char_point(0, 7))
    state = wait_editor(0)
    assert (state['start'], state['end']) == (0, 7), state
    key('Escape')
    wait_for(lambda: not evaluate('speechReplyEditing()'))

    # Enter saves through /api/speech-edit and opens the next reply at its start.
    press(*char_point(0, len(original[0]) - 1))
    evaluate('(()=>{const a=document.activeElement;a.setSelectionRange(a.value.length,a.value.length)})()')
    c.call('Input.insertText', text=' правка')
    key('Enter', text='\r')
    state = wait_editor(1)
    assert state['start'] == state['end'] == 0, state
    assert posts() == 1
    rows = saved()
    assert rows['segments'][0]['text'] == original[0] + ' правка'
    assert rows['segments'][0]['speaker'] == 'speaker_1' and rows['segments'][0]['start'] == 0 and rows['segments'][0]['end'] == 30
    assert rows['translations']['s0'] == 'Сохранённый перевод'

    # Shift+Enter is a line break, not a save.
    key('Enter', SHIFT, text='\r')
    assert '\n' in editor()['value'] and posts() == 1
    key('Escape')
    wait_for(lambda: not evaluate('speechReplyEditing()'))

    # Keyboard: Enter on the focused reply opens it at the end; unchanged moves send no request.
    evaluate(f'document.querySelectorAll({json.dumps(FEED)})[1].focus()')
    key('Enter', text='\r')
    state = wait_editor(1)
    assert state['start'] == len(original[1]), state
    key('Tab')
    assert wait_editor(2)['start'] == 0
    key('Tab', SHIFT)
    assert wait_editor(1)['start'] == len(original[1])
    key('ArrowDown')
    assert wait_editor(2)['start'] == 0
    key('ArrowUp')
    assert wait_editor(1)['start'] == len(original[1])
    assert posts() == 1

    # Leaving the field saves.
    c.call('Input.insertText', text=' на уходе')
    c.click('#speech-count')
    wait_for(lambda: saved()['segments'][1]['text'] == original[1] + ' на уходе', timeout=8)
    wait_for(lambda: not evaluate('speechReplyEditing()'))
    assert posts() == 2

    # A failed save keeps the editor, the typed text and the place; polling does not replace it.
    press(*char_point(2, 3))
    wait_editor(2)
    rows = saved()
    rows['segments'][4]['text'] = 'Изменено в другой вкладке'
    edits_file.write_text(json.dumps(rows, ensure_ascii=False), encoding='utf-8')
    evaluate('(()=>{const a=document.activeElement;a.select()})()')
    c.call('Input.insertText', text='Несохранённый текст')
    key('Enter', text='\r')
    wait_for(lambda: 'изменились' in (editor() or {}).get('error', ''), timeout=8)
    state = editor()
    assert state['position'] == 2 and state['value'] == 'Несохранённый текст' and state['actions'], state
    evaluate('recordingSelection.refresh()')
    c.click('#speech-count')
    assert evaluate('document.querySelector(".quick-reply-editor textarea").value') == 'Несохранённый текст'
    assert evaluate('speechReplyEditing()')
    evaluate('''document.querySelector('.quick-reply-editor').scrollIntoView({block:'center',behavior:'instant'});
      new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(r)))''')
    c.screenshot(out / 'inline-reply-error.png')
    c.click('.quick-reply-editor textarea')
    key('Escape')
    wait_for(lambda: not evaluate('speechReplyEditing()'))
    assert saved()['segments'][2]['text'] == original[2]
    evaluate('recordingSelection.refresh()')
    wait_for(lambda: evaluate(f'document.querySelectorAll({json.dumps(FEED)})[4].textContent') == 'Изменено в другой вкладке', timeout=8)

    # Version change with unsaved text asks before discarding.
    press(*char_point(3, 2))
    wait_editor(3)
    c.call('Input.insertText', text='Черновик')
    c.fill('#recording-speech', 'original' if folder != 'original' else 'notes-a')
    wait_for(lambda: evaluate('!!document.querySelector("[data-keep-editing]")'))
    before = posts()
    c.click('[data-keep-editing]')
    assert 'Черновик' in evaluate('document.querySelector(".quick-reply-editor textarea").value')
    assert evaluate('document.activeElement.matches(".quick-reply-editor textarea")')
    assert posts() == before and saved()['segments'][3]['text'] == original[3]
    c.fill('#recording-speech', 'original' if folder != 'original' else 'notes-a')
    wait_for(lambda: evaluate('!!document.querySelector("[data-discard]")'))
    evaluate('document.querySelector("[data-discard]").focus()')
    assert posts() == before and saved()['segments'][3]['text'] == original[3]
    key('Escape')
    wait_for(lambda: not evaluate('!!document.querySelector("[data-discard]")'))
    c.click('.quick-reply-editor textarea')
    key('Escape')
    wait_for(lambda: not evaluate('speechReplyEditing()'))
    evaluate('recordingSelection.refresh()')
    wait_for(lambda: evaluate('document.querySelector("#recording-speech").value') == folder)

    # Ctrl+click and Alt+click play from the reply instead of editing it.
    before = posts()
    press(*char_point(3, 2), modifiers=CTRL)
    assert not evaluate('speechReplyEditing()')
    assert evaluate('document.querySelector("#process-video").currentTime') == 90
    assert evaluate('inlinePlays') == 1
    press(*char_point(1, 2), modifiers=ALT)
    assert not evaluate('speechReplyEditing()')
    assert evaluate('document.querySelector("#process-video").currentTime') == 30
    assert evaluate('inlinePlays') == 2 and posts() == before

    # Screenshot of an open field for visual review; then leave it unchanged.
    press(*char_point(0, 4))
    wait_editor(0)
    evaluate('new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(r)))')
    c.screenshot(out / 'inline-reply-open.png')
    key('Escape')
    assert evaluate('window.uiErrors') == [], evaluate('window.uiErrors')
    print('PASS: click caret, carried selection, Escape, Enter/Shift+Enter, keyboard open, Tab/Shift+Tab,'
          ' arrows, blur save, error keeps text, polling keeps editor, dirty version guard, Ctrl/Alt+click play', flush=True)
