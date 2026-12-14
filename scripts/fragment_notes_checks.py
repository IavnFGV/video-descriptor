"""«Мои заметки» on a disposable recording fixture (issue #25).

Real pointer and key input through CDP: dragging over a reply still opens its field with the fragment selected and
offers «Заметка»; a selection over two replies and F9 from the keyboard work too; the list jumps to the real reply
start without playing. Also: dirty guard, conflict with another window, a quote that went stale and came back,
another transcript version, delete confirmation, unchanged click-to-edit, Ctrl+click, search and paragraph mode.
Notes are written only to the temporary fixture.
"""
import json

CTRL = 2
KEYS = {'F9': ('F9', 120), 'Enter': ('Enter', 13), 'Escape': ('Escape', 27), 'KeyF': ('f', 70), 'Tab': ('Tab', 9)}
FEED = '#speech-feed [data-quick-reply]'
DIALOG = 'dialog.fragment-note-dialog'


def run(c, wait_for, root, out):
    evaluate = c.evaluate

    def key(code, modifiers=0):
        name, vk = KEYS[code]
        down = {'type': 'keyDown', 'key': name, 'code': code, 'windowsVirtualKeyCode': vk, 'modifiers': modifiers}
        if code == 'Enter':
            down['text'] = '\r'
        c.call('Input.dispatchKeyEvent', **down)
        c.call('Input.dispatchKeyEvent', type='keyUp', key=name, code=code, windowsVirtualKeyCode=vk, modifiers=modifiers)

    def frames():
        evaluate('new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(()=>setTimeout(r,60))))')

    def point(reply, offset):
        """Screen position just inside a character of a reply's text."""
        return evaluate(f'''(()=>{{const n=document.querySelectorAll({json.dumps(FEED)})[{reply}].firstChild,r=document.createRange();
          r.setStart(n,{offset});r.setEnd(n,{offset}+1);const b=r.getBoundingClientRect();return [b.left+1,b.top+b.height/2]}})()''')

    def drag(start, end):
        for kind, (x, y), buttons in (('mouseMoved', start, 0), ('mousePressed', start, 1), ('mouseMoved', end, 1), ('mouseReleased', end, 0)):
            c.call('Input.dispatchMouseEvent', type=kind, x=x, y=y, button='none' if kind == 'mouseMoved' and not buttons else 'left',
                   buttons=buttons, clickCount=0 if kind == 'mouseMoved' else 1)
        frames()

    def action_visible():
        return evaluate('document.querySelector("#fragment-note-action").checkVisibility()')

    def dialog_open():
        return evaluate(f'!!document.querySelector("{DIALOG}[open]")')

    def feedback():
        return evaluate('document.querySelector("#fragment-notes-feedback").textContent')

    def api(body=None):
        options = '' if body is None else f',{{method:"POST",headers:{{"Content-Type":"application/json"}},body:JSON.stringify({json.dumps(body)})}}'
        query = '' if body is not None else f'?folder={folder}'
        return evaluate(f'fetch("/api/fragment-notes{query}"{options}).then(r=>r.json())')

    def scroll_to(reply):
        evaluate(f'document.querySelectorAll({json.dumps(FEED)})[{reply}].scrollIntoView({{block:"center",behavior:"instant"}})')
        frames()

    def shots(name):
        for width, height in ((1440, 900), (1000, 800)):
            c.call('Emulation.setDeviceMetricsOverride', width=width, height=height, deviceScaleFactor=1, mobile=False)
            frames()
            assert evaluate('document.documentElement.scrollWidth<=innerWidth'), (name, width)
            if not dialog_open():
                evaluate('document.querySelector("#stage-speech .subtitle-tools").scrollIntoView({block:"center",behavior:"instant"})')
                frames()
            c.screenshot(out / f'fragment-notes-{name}-{width}.png')
        c.call('Emulation.setDeviceMetricsOverride', width=1440, height=900, deviceScaleFactor=1, mobile=False)
        frames()

    c.call('Emulation.setDeviceMetricsOverride', width=1440, height=900, deviceScaleFactor=1, mobile=False)
    c.call('Emulation.setFocusEmulationEnabled', enabled=True)
    wait_for(lambda: evaluate(f'!!document.querySelector({json.dumps(FEED)})'), timeout=20)
    c.click('#workspace-tab-transcript')
    wait_for(lambda: evaluate(f'document.querySelector({json.dumps(FEED)}).checkVisibility()&&!document.querySelector("#fragment-notes-open").hidden'))
    folder = evaluate('document.querySelector("#recording-speech").value')
    notes_file = root / 'output' / folder / 'fragment-notes.json'
    transcript = {path.name: path.read_bytes() for path in (root / 'output' / folder).glob('*.json')}
    evaluate('window.uiErrors.splice(0);window.plays=0;HTMLMediaElement.prototype.play=function(){plays++;return Promise.resolve()}')

    # Empty list explains how to add a note.
    c.click('#fragment-notes-open')
    wait_for(lambda: evaluate('document.querySelector("#fragment-notes .hint").textContent.includes("F9")'))
    shots('empty')
    key('Escape')
    assert evaluate('document.querySelector("#fragment-notes").hidden&&document.activeElement.id') == 'fragment-notes-open'

    # A plain click still opens the reply, without offering a note.
    scroll_to(2)
    x, y = point(2, 3)
    drag((x, y), (x, y))
    assert evaluate('speechReplyEditing()') and not action_visible()
    key('Escape')

    # Dragging over a fragment opens the field with it selected, and the action is beside it.
    drag(point(2, 11), point(2, 19))
    selected = evaluate('(()=>{const a=document.activeElement;return a.matches(".quick-reply-editor textarea")&&a.value.slice(a.selectionStart,a.selectionEnd)})()')
    assert selected == 'Проверка', selected
    wait_for(action_visible)
    c.screenshot(out / 'fragment-notes-action-field.png')
    c.click('#fragment-note-action')
    wait_for(dialog_open)
    assert not evaluate('speechReplyEditing()') and not action_visible()
    assert evaluate(f'document.querySelector("{DIALOG} .fragment-note-cite").textContent') == 'Проверка'
    assert evaluate(f'document.querySelector("{DIALOG} .fragment-note-time").textContent') == '00:01:00'

    # Typed text is guarded; the guard keeps it, then Ctrl+Enter saves.
    c.call('Input.insertText', text='Спросить на семинаре')
    shots('dialog')
    key('Escape')
    wait_for(lambda: evaluate('!!document.querySelector("[data-keep-editing]")'))
    assert evaluate('fragmentNotes.dirty()')
    c.click('[data-keep-editing]')
    assert evaluate(f'document.querySelector("{DIALOG} textarea").value') == 'Спросить на семинаре'

    # Another window changes the notes first: nothing is lost, the second save succeeds.
    current = api()
    api({'action': 'create', 'folder': folder, 'revision': current['revision'], 'text': 'Из другого окна',
         'replies': [{'id': 's5', 'quote': 'Реплика 5.'}]})
    evaluate(f'document.querySelector("{DIALOG} textarea").focus()')
    key('Enter', CTRL)
    wait_for(lambda: 'другом окне' in evaluate(f'document.querySelector("{DIALOG} [role=alert]").textContent'))
    assert len(api()['notes']) == 1 and evaluate(f'document.querySelector("{DIALOG} textarea").value') == 'Спросить на семинаре'
    key('Enter', CTRL)
    wait_for(lambda: not dialog_open())
    assert feedback() == 'Заметка добавлена.'
    assert evaluate('document.querySelector("#fragment-notes-open").getAttribute("aria-label")') == 'Мои заметки: 2'
    assert evaluate('Number(document.activeElement.closest("[data-speech-index]").dataset.speechIndex)') == 2

    # A selection over two replies: no field opens, the quote holds reply text only.
    scroll_to(8)
    drag(point(8, 11), point(9, 10))
    assert not evaluate('speechReplyEditing()') and action_visible()
    c.screenshot(out / 'fragment-notes-action-range.png')
    c.click('#fragment-note-action')
    wait_for(dialog_open)
    assert evaluate(f'document.querySelector("{DIALOG} .fragment-note-cite").textContent') == 'Проверка синхронизации и правок.\nРеплика 9.'
    c.click(f'{DIALOG} button[type=submit]')  # no text: a bookmark
    wait_for(lambda: not dialog_open())
    assert feedback() == 'Закладка добавлена.'

    # Keyboard only: F9 on a focused reply, and F9 inside an edited field, whose text is saved first.
    scroll_to(12)
    evaluate(f'document.querySelectorAll({json.dumps(FEED)})[12].focus()')
    key('F9')
    wait_for(dialog_open)
    assert evaluate(f'document.querySelector("{DIALOG} .fragment-note-cite").textContent').startswith('Реплика 12.')
    key('Escape')
    wait_for(lambda: not dialog_open())
    assert evaluate('Number(document.activeElement.closest("[data-speech-index]").dataset.speechIndex)') == 12
    key('Enter')
    wait_for(lambda: evaluate('speechReplyEditing()'))
    c.call('Input.insertText', text=' Формула Эйлера.')
    evaluate('(()=>{const a=document.activeElement,i=a.value.indexOf("Формула");a.setSelectionRange(i,i+14)})()')
    key('F9')
    wait_for(dialog_open, timeout=8)
    assert evaluate(f'document.querySelector("{DIALOG} .fragment-note-cite").textContent') == 'Формула Эйлера'
    c.call('Input.insertText', text='К экзамену')
    key('Enter', CTRL)
    wait_for(lambda: not dialog_open())
    assert evaluate(f'document.querySelectorAll({json.dumps(FEED)})[12].textContent').endswith('Формула Эйлера.')

    # The list: jump to the real reply start without playing, following stays linked to the same reply.
    c.click('#fragment-notes-open')
    wait_for(lambda: evaluate('document.querySelectorAll(".fragment-note").length') == 4)
    evaluate('document.querySelector("#speech-feed").scrollTop=0')
    c.click('.fragment-note:nth-child(3) .fragment-note-jump')
    frames()
    assert evaluate('[document.querySelector("#process-video").currentTime,plays,document.querySelector("#speech-feed .utterance.active").dataset.speechIndex]') == [240, 0, '8']
    assert evaluate('(()=>{const a=document.querySelector("#speech-feed").getBoundingClientRect(),b=document.querySelector("#speech-feed .active").getBoundingClientRect();return b.top>=a.top&&b.top<a.bottom})()')
    shots('list')

    # Undo of the edit removes the quote: the note stays and is marked; redo clears the mark.
    c.click('#stage-speech .subtitle-history button')
    wait_for(lambda: evaluate('document.querySelectorAll(".fragment-note-outdated").length') == 1, timeout=10)
    assert evaluate('document.querySelector(".fragment-note:has(.fragment-note-outdated) .fragment-note-quote").textContent') == 'Формула Эйлера'
    shots('outdated')
    c.click('.fragment-note:has(.fragment-note-outdated) .fragment-note-jump')
    assert evaluate('document.querySelector("#process-video").currentTime') == 360
    c.click('#stage-speech .subtitle-history button:nth-of-type(2)')
    wait_for(lambda: evaluate('document.querySelectorAll(".fragment-note-outdated").length') == 0, timeout=10)

    # Edit with a conflict on the same note: the other text is shown before it is replaced.
    stored = json.loads(notes_file.read_text(encoding='utf-8'))['notes']
    mine = next(note for note in stored if note['text'] == 'Спросить на семинаре')
    c.click('.fragment-note:first-child [data-key^=edit]')
    wait_for(dialog_open)
    api({'action': 'edit', 'folder': folder, 'revision': api()['revision'], 'id': mine['id'], 'text': 'Чужая правка'})
    c.call('Input.insertText', text=' или позже')
    key('Enter', CTRL)
    wait_for(lambda: 'Чужая правка' in evaluate(f'document.querySelector("{DIALOG} [role=alert]").textContent'))
    key('Enter', CTRL)
    wait_for(lambda: not dialog_open())
    assert api()['notes'][0]['text'] == 'Спросить на семинаре или позже'
    assert evaluate('document.activeElement.dataset.key') == 'edit-' + mine['id']

    # Delete asks first, with focus on «Отмена».
    c.click('.fragment-note:nth-child(3) [data-key^=delete]')
    assert evaluate('document.activeElement.textContent') == 'Отмена'
    key('Enter')
    assert len(api()['notes']) == 4
    c.click('.fragment-note:nth-child(3) [data-key^=delete]')
    c.click('dialog[open] .vd-button--danger')
    wait_for(lambda: evaluate('document.querySelectorAll(".fragment-note").length') == 3)
    assert feedback() == 'Закладка удалена.'

    # Transcript files other than the one edited reply are the same bytes; notes sit in their own file.
    after = {path.name: path.read_bytes() for path in (root / 'output' / folder).glob('*.json')}
    assert {name: after[name] for name in transcript if name != 'transcript-edits.json'} == \
        {name: value for name, value in transcript.items() if name != 'transcript-edits.json'}

    # Another version shows the same notes; the edited reply is absent there, so its note is marked.
    other = 'original' if folder != 'original' else 'notes-b'
    c.fill('#recording-speech', other)
    wait_for(lambda: evaluate('fragmentNotes.state()?.folder') == other, timeout=15)
    wait_for(lambda: evaluate('document.querySelectorAll(".fragment-note").length') == 3)
    assert evaluate('[...document.querySelectorAll(".fragment-note")].map(n=>!!n.querySelector(".fragment-note-outdated"))') == [False, False, True]
    assert not (root / 'output' / other / 'fragment-notes.json').exists()
    c.click('#fragment-notes-close')

    # Neighbouring behaviour: Ctrl+click plays, Ctrl+F takes the selection, paragraph mode keeps the action.
    wait_for(lambda: evaluate(f'document.querySelectorAll({json.dumps(FEED)}).length') > 10)
    scroll_to(4)
    x, y = point(4, 3)
    for kind in ('mousePressed', 'mouseReleased'):
        c.call('Input.dispatchMouseEvent', type=kind, x=x, y=y, button='left', clickCount=1, modifiers=CTRL)
    assert evaluate('plays') == 1 and not evaluate('speechReplyEditing()')
    drag(point(4, 11), point(4, 19))
    key('KeyF', CTRL)
    wait_for(lambda: evaluate('transcriptFind.state().open'))
    assert evaluate('transcriptFind.state().query') == 'Проверка' and not action_visible()
    key('Escape')
    evaluate('workspaceView.setDisplay("paragraphs")')
    scroll_to(5)
    drag(point(5, 11), point(6, 10))
    assert action_visible()
    # Selecting only a translation or a speaker name offers nothing.
    evaluate('''(()=>{const p=document.createElement('p');p.className='subtitle-ru';p.textContent='Перевод';
      document.querySelector('[data-speech-index="5"]').append(p);getSelection().selectAllChildren(p)})()''')
    frames()
    assert not action_visible()
    key('F9')
    wait_for(dialog_open)
    key('Escape')
    assert evaluate('window.uiErrors') == [], evaluate('window.uiErrors')
    print('PASS: click-to-edit and carried selection kept, «Заметка» from a field, a range and F9, dirty guard, conflicts,'
          ' jump without playing, stale and restored quote, other version, delete confirmation, Ctrl+click, Ctrl+F', flush=True)
