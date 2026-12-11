"""Find and replace in the transcript on a disposable recording fixture (issue #14).

Real key and pointer input through CDP: Ctrl+F/Ctrl+H, case and whole-word options, ё/е,
Enter/Shift+Enter/F3 with wrap, highlights without re-rendering replies, paused auto-follow,
replace one, replace all as one undo step, an open inline edit that is never overwritten,
a revision conflict that keeps the bar state, and Escape returning focus.
Saves go through the real /api/speech-edit into the temporary fixture only.
"""
import json

CTRL, SHIFT = 2, 8
KEYS = {'KeyF': ('f', 70), 'KeyH': ('h', 72), 'Enter': ('Enter', 13), 'Escape': ('Escape', 27), 'F3': ('F3', 114)}
FEED = '#speech-feed [data-quick-reply]'
TEXTS = {0: 'Ёжик Петров сказал: ёлка.', 1: 'петров и Петровский пришли.', 2: 'ПЕТРОВ ушёл, а Петров остался.'}


def run(c, wait_for, root, out):
    evaluate = c.evaluate

    def key(code, modifiers=0):
        name, vk = KEYS[code]
        down = {'type': 'keyDown', 'key': name, 'code': code, 'windowsVirtualKeyCode': vk, 'modifiers': modifiers}
        if code == 'Enter':
            down['text'] = '\r'
        c.call('Input.dispatchKeyEvent', **down)
        c.call('Input.dispatchKeyEvent', type='keyUp', key=name, code=code, windowsVirtualKeyCode=vk, modifiers=modifiers)

    def state():
        return evaluate('''(()=>{const s=transcriptFind.state(),all=CSS.highlights.get('vd-find'),cur=CSS.highlights.get('vd-find-current');
          return {...s,counter:document.querySelector('#find-count').textContent,all:all.size,current:[...cur].map(r=>r.toString()),
          result:document.querySelector('#find-result').textContent,active:document.activeElement?.id||document.activeElement?.className}})()''')

    def typed(selector, text):
        evaluate(f'(()=>{{const e=document.querySelector({json.dumps(selector)});e.focus();e.select()}})()')
        c.call('Input.insertText', text=text)

    def texts():
        return [row['text'] for row in json.loads(edits_file.read_text(encoding='utf-8'))['segments']]

    def posts():
        return evaluate('window.findEditPosts')

    wait_for(lambda: evaluate(f'!!document.querySelector({json.dumps(FEED)})'))
    c.click('#workspace-tab-transcript')
    wait_for(lambda: evaluate(f'document.querySelector({json.dumps(FEED)}).checkVisibility()'))
    folder = evaluate('document.querySelector("#recording-speech").value')
    edits_file = root / 'output' / folder / 'transcript-edits.json'
    rows = json.loads((root / 'output' / folder / 'transcript.json').read_text(encoding='utf-8'))
    for index, text in TEXTS.items():
        rows[index] = {**rows[index], 'text': text}
    edits_file.write_text(json.dumps({'segments': rows, 'translations': {'s0': 'Сохранённый перевод'}}, ensure_ascii=False), encoding='utf-8')
    evaluate('recordingSelection.refresh()')
    wait_for(lambda: evaluate(f'document.querySelector({json.dumps(FEED)}).textContent') == TEXTS[0], timeout=8)
    evaluate('''window.findEditPosts=0;const findFetch=window.fetch;
      window.fetch=(url,options)=>{if(url==='/api/speech-edit'&&options?.method==='POST')findEditPosts++;return findFetch(url,options)}''')
    loading_errors = evaluate('window.uiErrors.splice(0)')
    if loading_errors:
        print('Note: errors before find checks started:', loading_errors, flush=True)
    assert evaluate('document.querySelector("#playback-link").checked') and evaluate('recordingUI.linked()')

    # Ctrl+F from a focused reply opens the bar with focus in the search field.
    evaluate(f'(()=>{{const p=document.querySelectorAll({json.dumps(FEED)})[4];p.scrollIntoView({{block:"center",behavior:"instant"}});p.focus();window.findOpener=p;}})()')
    evaluate(f'document.querySelector("#speech-feed").scrollTop=0')
    key('KeyF', CTRL)
    wait_for(lambda: state()['open'])
    assert evaluate('document.activeElement.id') == 'find-query'
    assert evaluate('document.querySelector("#find-replace-row").hidden')
    # Highlights must not re-render the list: the same reply nodes stay in place.
    evaluate(f'window.findNodes=[...document.querySelectorAll({json.dumps(FEED)})]')
    c.call('Input.insertText', text='петров')
    s = state()
    assert s['count'] == 5 and s['counter'] == '1 из 5' and s['all'] == 4 and s['current'] == ['Петров'], s
    assert evaluate(f'[...document.querySelectorAll({json.dumps(FEED)})].every((n,i)=>n===findNodes[i])')
    assert not evaluate('recordingUI.linked()')  # follow paused like a manual scroll

    # Whole word skips «Петровский»; case-sensitive keeps only the exact spelling.
    c.click('#find-word')
    assert state()['count'] == 4
    c.click('#find-case')
    s = state()
    assert s['count'] == 1 and s['current'] == ['петров'], s
    c.click('#find-case')
    # ё and е are the same without «Учитывать регистр», different with it.
    typed('#find-query', 'елка')
    assert state()['count'] == 1 and state()['current'] == ['ёлка']
    typed('#find-query', 'ЕЖИК')
    assert state()['current'] == ['Ёжик']
    c.click('#find-case')
    assert state()['count'] == 0 and state()['counter'] == 'Нет совпадений' and state()['all'] == 0
    c.click('#find-case')

    # Enter / Shift+Enter / F3 move between matches and wrap around.
    typed('#find-query', 'петров')
    assert state()['counter'] == '1 из 4'
    key('Enter', SHIFT)
    assert state()['counter'] == '4 из 4'
    key('Enter')
    assert state()['counter'] == '1 из 4'
    key('Enter')
    assert state()['counter'] == '2 из 4' and state()['current'] == ['петров']
    key('F3')
    key('F3', SHIFT)
    assert state()['counter'] == '2 из 4'
    evaluate('new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(r)))')
    c.screenshot(out / 'find-bar-open.png')

    # Ctrl+H shows the replace row; Enter in it replaces the current match only.
    key('KeyH', CTRL)
    wait_for(lambda: not evaluate('document.querySelector("#find-replace-row").hidden'))
    assert evaluate('document.activeElement.id') == 'find-replacement'
    before = json.loads(edits_file.read_text(encoding='utf-8'))
    typed('#find-replacement', 'Сидоров')
    c.screenshot(out / 'find-replace-open.png')
    c.call('Emulation.setDeviceMetricsOverride', width=1000, height=800, deviceScaleFactor=1, mobile=False)
    evaluate('document.querySelector("#transcript-find").scrollIntoView({block:"start",behavior:"instant"});'
             'new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(r)))')
    c.screenshot(out / 'find-replace-1000.png')
    c.call('Emulation.setDeviceMetricsOverride', width=1920, height=1080, deviceScaleFactor=1, mobile=False)
    evaluate('document.querySelector("#find-replacement").focus()')
    key('Enter')
    wait_for(lambda: 'Заменено в 1 реплике' in state()['result'], timeout=8)
    after = json.loads(edits_file.read_text(encoding='utf-8'))
    assert after['segments'][1]['text'] == 'Сидоров и Петровский пришли.'
    for old, new in zip(before['segments'], after['segments']):
        assert {k: v for k, v in old.items() if k != 'text'} == {k: v for k, v in new.items() if k != 'text'}
    assert after['segments'][0]['text'] == TEXTS[0] and after['translations']['s0'] == 'Сохранённый перевод'
    s = state()
    assert s['count'] == 3 and s['counter'] == '2 из 3', s  # next match after the replaced one
    assert posts() == 1

    # Replace all: one request, one undo step.
    before_all = texts()
    c.click('[data-find="replace-all"]')
    wait_for(lambda: 'Заменено в 2 репликах (3 совпадения)' in state()['result'], timeout=8)
    assert texts()[:3] == ['Ёжик Сидоров сказал: ёлка.', 'Сидоров и Петровский пришли.', 'Сидоров ушёл, а Сидоров остался.']
    assert posts() == 2 and state()['count'] == 0
    c.click('#stage-speech .subtitle-history button')  # «↶ Отменить» once
    wait_for(lambda: texts() == before_all, timeout=8)
    wait_for(lambda: state()['count'] == 3, timeout=8)
    assert posts() == 3

    # An open inline edit with a failed save is never overwritten: nothing is sent.
    evaluate(f'document.querySelectorAll({json.dumps(FEED)})[5].scrollIntoView({{block:"center",behavior:"instant"}})')
    c.click(f'#speech-feed .utterance:nth-child(6) [data-quick-reply]')
    wait_for(lambda: evaluate('speechReplyEditing()'))
    rows = json.loads(edits_file.read_text(encoding='utf-8'))
    rows['segments'][40]['text'] = 'Изменено в другой вкладке'
    edits_file.write_text(json.dumps(rows, ensure_ascii=False), encoding='utf-8')
    evaluate('(()=>{const a=document.activeElement;a.select()})()')
    c.call('Input.insertText', text='Черновик Петров')
    key('Enter')
    wait_for(lambda: 'изменились' in evaluate('document.querySelector(".quick-reply-editor [role=status]").textContent'), timeout=8)
    sent = posts()
    saved_before = edits_file.read_bytes()
    c.click('[data-find="replace-all"]')
    wait_for(lambda: 'Сначала сохраните или отмените правку' in state()['result'], timeout=8)
    assert evaluate('document.querySelector(".quick-reply-editor textarea").value') == 'Черновик Петров'
    assert posts() == sent and edits_file.read_bytes() == saved_before
    c.click('.quick-reply-editor textarea')
    key('Escape')
    wait_for(lambda: not evaluate('speechReplyEditing()'))
    evaluate('recordingSelection.refresh()')
    wait_for(lambda: evaluate(f'[...document.querySelectorAll({json.dumps(FEED)})].some(p=>p.textContent==="Изменено в другой вкладке")'), timeout=8)

    # A dirty inline edit is saved first by leaving the field; the replacement then applies on top of it.
    evaluate(f'document.querySelectorAll({json.dumps(FEED)})[6].scrollIntoView({{block:"center",behavior:"instant"}})')
    c.click(f'#speech-feed .utterance:nth-child(7) [data-quick-reply]')
    wait_for(lambda: evaluate('speechReplyEditing()'))
    evaluate('(()=>{const a=document.activeElement;a.setSelectionRange(a.value.length,a.value.length)})()')
    c.call('Input.insertText', text=' Петров')
    sent = posts()
    c.click('[data-find="replace-all"]')
    wait_for(lambda: 'Заменено в 3 репликах (4 совпадения)' in state()['result'], timeout=8)
    assert texts()[6] == 'Реплика 6. Проверка синхронизации и правок. Сидоров'
    assert posts() == sent + 2  # the inline save, then one replace

    # A revision changed elsewhere: nothing is written, the bar keeps its text and options.
    c.click('#stage-speech .subtitle-history button')
    wait_for(lambda: state()['count'] == 4, timeout=8)
    rows = json.loads(edits_file.read_text(encoding='utf-8'))
    rows['segments'][41]['text'] = 'Ещё одна правка в другой вкладке'
    edits_file.write_text(json.dumps(rows, ensure_ascii=False), encoding='utf-8')
    saved_before = edits_file.read_bytes()
    c.click('[data-find="replace-all"]')
    wait_for(lambda: 'изменились' in state()['result'], timeout=8)
    assert edits_file.read_bytes() == saved_before
    assert evaluate('[document.querySelector("#find-query").value,document.querySelector("#find-replacement").value,document.querySelector("#find-word").checked]') == ['петров', 'Сидоров', True]
    assert state()['open'] and state()['count'] == 4

    # Escape closes and clears highlights. The reply focused at Ctrl+F was re-rendered by the saves,
    # so focus goes to «Найти»; a reply still in place gets focus back.
    evaluate('document.querySelector("#find-query").focus()')
    key('Escape')
    s = state()
    assert not s['open'] and s['all'] == 0 and s['current'] == []
    assert evaluate('!findOpener.isConnected&&document.activeElement.id') == 'transcript-find-open'
    evaluate(f'(()=>{{const p=document.querySelectorAll({json.dumps(FEED)})[3];p.focus();window.findOpener=p;}})()')
    key('KeyF', CTRL)
    wait_for(lambda: state()['open'] and state()['count'] == 4)
    key('Escape')
    assert not state()['open'] and evaluate('document.activeElement===findOpener')
    # Over another tab Ctrl+F is not taken.
    c.click('#workspace-tab-details')
    key('KeyF', CTRL)
    assert not state()['open']
    c.click('#workspace-tab-transcript')
    assert evaluate('window.uiErrors') == [], evaluate('window.uiErrors')
    print('PASS: Ctrl+F/Ctrl+H, case, whole word, ё/е, Enter/Shift+Enter/F3 wrap, highlights without re-render,'
          ' follow paused, replace one, replace all + single undo, open inline edit kept, dirty edit saved first,'
          ' revision conflict keeps state, Escape focus return', flush=True)
