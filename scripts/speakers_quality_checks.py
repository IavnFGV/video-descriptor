"""Speaker merge and suspicious-fragment navigation on a disposable recording fixture (issues #27, #29).

#27: «Объединить с…» in «Участники…» opens a native dialog with focus on «Отмена»; cancelling changes nothing;
confirming moves every reply to the target in one save: times, text, ids and end=-1 stay, the source leaves the lists,
the speaker timeline shows one lane and «Абзацы» joins the replies; one ↶ restores everything, ↷ repeats it.
#29, #43: replies with end=-1, a repeated phrase and the listed recognition gap are the only suspicious fragments; ↑/↓ and F8 / Shift+F8 walk
them, scroll, focus, pause following and never seek or change a time.
#38: the dialog edits a reply with end=-1 without asking for an end, and the rebuilt report marks such replies. No inference, no real media.
"""
import json

FEED = '#speech-feed'
FOLDER = None


def sizes(c, out, name):
    for width in (1000, 1440):
        c.call('Emulation.setDeviceMetricsOverride', width=width, height=900, deviceScaleFactor=1, mobile=False)
        c.screenshot(out / f'{name}-{width}.png')


def open_end_checks(c, wait_for, root, out, result):
    """#38: a reply without an end is edited in the dialog, keeps end=-1, and the rebuilt report marks it."""
    evaluate = c.evaluate
    report = root / 'output' / FOLDER / 'report.html'
    built = (root / 'output' / FOLDER / 'notes.json').is_file()

    def edit(text, end=''):
        evaluate(f'document.querySelector(\'{FEED} [data-speech-index="7"] .edit-subtitle\').click()')
        wait_for(lambda: evaluate('!!document.querySelector("dialog.reply-editor[open]")'), timeout=10)
        assert evaluate('document.querySelector("dialog.reply-editor [name=endTime]").value') == ''
        assert 'конец не определён' in evaluate('document.querySelector("dialog.reply-editor .bounds").textContent')
        assert evaluate('document.querySelector("dialog.reply-editor .split").checkVisibility()') is False
        if not end:
            sizes(c, out, 'open-end-dialog')
        c.fill('dialog.reply-editor textarea[name=left]', text)
        if end:
            c.fill('dialog.reply-editor [name=endTime]', end)
        c.click('dialog.reply-editor button[type=submit]')
        wait_for(lambda: evaluate('!document.querySelector("dialog.reply-editor")'), timeout=10)

    before = result()['segments'][7]
    edit('Правка реплики без конца')
    row = result()['segments'][7]
    assert row == {**before, 'text': 'Правка реплики без конца'} and row['end'] == -1, row
    if built:
        page = report.read_text(encoding='utf-8')
        assert 'Правка реплики без конца' in page and page.count('class="open-end"') == 2
    edit('Правка с концом', '230')
    assert result()['segments'][7]['end'] == 230
    if built:
        assert report.read_text(encoding='utf-8').count('class="open-end"') == 1


def report_checks(c, wait_for, root, out):
    """The standalone report: marks, playback position and no errors."""
    report = root / 'output' / 'notes-a' / 'report.html'
    from video_descriptor.translate import refresh_reports
    refresh_reports(report.parent)
    c.call('Page.navigate', url=report.as_uri())
    wait_for(lambda: c.evaluate('location.protocol==="file:"&&document.readyState==="complete"&&!!document.querySelector(".open-end")'), timeout=20)
    c.evaluate('document.querySelector(".open-end").scrollIntoView({block:"center"})')
    sizes(c, out, 'open-end-report')
    start = c.evaluate('document.querySelector(".open-end").closest(".utterance").dataset.start')
    active = c.evaluate(f'''(()=>{{const v=document.getElementById("video");Object.defineProperty(v,"currentTime",{{value:Number("{start}")+5,configurable:true}});
      sync();return document.querySelector(".utterance.active")?.dataset.start}})()''')
    assert active == start, (active, start)


def run(c, wait_for, workspace_ready, root, out):
    evaluate = c.evaluate
    global FOLDER

    def frames():
        evaluate('new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(r)))')

    def key(name, code, vk, shift=False):
        modifiers = 8 if shift else 0
        c.call('Input.dispatchKeyEvent', type='rawKeyDown', key=name, code=code, windowsVirtualKeyCode=vk, modifiers=modifiers)
        c.call('Input.dispatchKeyEvent', type='keyUp', key=name, code=code, windowsVirtualKeyCode=vk, modifiers=modifiers)

    FOLDER = evaluate('new URL(document.querySelector("#download-transcript").href).searchParams.get("folder")')

    def result():
        return evaluate(f'fetch("/api/speech?folder={FOLDER}",{{cache:"no-store"}}).then(r=>r.json()).then(d=>d.result)')

    def facts(rows):
        return [(r['id'], r['start'], r['end'], r['text']) for r in rows]

    wait_for(lambda: evaluate(f'!!document.querySelector("{FEED} .utterance")'), timeout=20)
    c.click('#workspace-tab-transcript')
    wait_for(lambda: evaluate(f'document.querySelector("{FEED}").checkVisibility()'), timeout=10)
    evaluate('window.uiErrors.splice(0)')
    initial = result()
    assert len({r['speaker'] for r in initial['segments']}) == 2

    # --- #29 -------------------------------------------------------------------------------
    assert not evaluate('document.querySelector("#suspicious-nav").hidden')
    assert evaluate('document.querySelector("#suspicious-count").textContent') == '4 сомнительных'
    assert evaluate(f'document.querySelectorAll("{FEED} [data-suspicious]").length') == 3
    assert evaluate(f'document.querySelectorAll("{FEED} .unresolved-interval").length') == 1
    assert evaluate('document.querySelector("#suspicious-next").getAttribute("aria-label")') == 'Следующий сомнительный фрагмент'
    position = evaluate('document.querySelector("#process-video").currentTime')

    def current():
        return evaluate(f'''(()=>{{const f=document.querySelector("{FEED}"),e=document.activeElement,a=f.getBoundingClientRect(),b=e.getBoundingClientRect();
          return {{id:e.dataset.gapId||e.dataset.speechIndex,suspicious:e.matches("[data-gap-id],[data-suspicious]"),current:e.classList.contains("current"),
          inside:b.top>=a.top-1&&b.bottom<=a.bottom+1,linked:recordingUI.linked(),count:f.querySelectorAll(".current").length}}}})()''')

    c.click('#suspicious-next')
    wait_for(lambda: evaluate('document.activeElement.matches("[data-gap-id]")'), timeout=5)
    state = current()
    assert state['id'] == 'u-0001600000-0001760000' and state['current'] and state['inside'] and not state['linked'] and state['count'] == 1, state
    key('F8', 'F8', 119)
    wait_for(lambda: evaluate('document.activeElement.dataset.speechIndex==="7"'), timeout=5)
    assert current()['suspicious']
    c.click('#suspicious-next')
    wait_for(lambda: evaluate('document.activeElement.dataset.speechIndex==="40"'), timeout=5)
    state = current()
    assert state['inside'] and state['count'] == 1, state
    c.screenshot(out / 'suspicious-navigated.png')
    c.click('#suspicious-next')
    wait_for(lambda: evaluate('document.activeElement.dataset.speechIndex==="60"'), timeout=5)
    assert evaluate('document.activeElement.querySelector(".vd-status").textContent') == 'Возможен повтор'
    assert evaluate(f'document.querySelectorAll("{FEED} .utterance .vd-status").length') == 1
    c.screenshot(out / 'repeated-phrase.png')
    c.click('#suspicious-next')
    wait_for(lambda: evaluate('document.activeElement.matches("[data-gap-id]")'), timeout=5)
    key('F8', 'F8', 119, shift=True)
    wait_for(lambda: evaluate('document.activeElement.dataset.speechIndex==="60"'), timeout=5)
    key('F8', 'F8', 119, shift=True)
    wait_for(lambda: evaluate('document.activeElement.dataset.speechIndex==="40"'), timeout=5)
    c.click('#suspicious-prev')
    wait_for(lambda: evaluate('document.activeElement.dataset.speechIndex==="7"'), timeout=5)
    # Navigation only moves the view: the playhead and the data stay.
    assert evaluate('document.querySelector("#process-video").currentTime') == position
    assert result()['edit_revision'] == initial['edit_revision']
    if evaluate('!!document.querySelector("#desktop-shortcuts-dialog")'):
        assert 'F8 / Shift+F8' in evaluate('document.querySelector("#desktop-shortcuts-dialog").textContent')

    # --- #27 -------------------------------------------------------------------------------
    def lanes():
        return evaluate('document.querySelectorAll("#speaker-timeline .speaker-timeline-names span").length')

    def tones():
        return evaluate(f'[...new Set([...document.querySelectorAll("{FEED} .utterance")].map(r=>r.dataset.tone))].join()')

    def joined():
        return evaluate(f'document.querySelectorAll("{FEED} [data-same-speaker]").length')

    c.click('#workspace-view-menu > summary')
    c.click('#workspace-view-menu [name=transcript-display][value=paragraphs]')
    frames()
    c.click('#workspace-view-menu > summary')
    assert lanes() == 2 and tones() in ('1,2', '2,1'), (lanes(), tones())
    paragraphs_before = joined()
    c.click('#toggle-speaker-names')
    wait_for(lambda: evaluate('document.querySelectorAll("[data-merge-speaker]").length') == 2, timeout=10)
    assert evaluate('!!document.querySelector("[data-merge-speaker=unknown]")') is False
    c.screenshot(out / 'speakers-merge-list.png')

    def open_dialog():
        c.click('[data-merge-speaker=speaker_2]')
        wait_for(lambda: evaluate('!!document.querySelector("dialog[open] [data-merge-target]")'), timeout=5)

    open_dialog()
    assert evaluate('document.activeElement.matches("[data-merge-cancel]")'), 'focus must start on Отмена'
    assert evaluate('[...document.querySelector("[data-merge-target]").options].map(o=>o.value).includes("speaker_2")') is False
    c.screenshot(out / 'speakers-merge-dialog.png')
    key('Escape', 'Escape', 27)
    wait_for(lambda: evaluate('!document.querySelector("dialog[open]")'), timeout=5)
    assert result()['edit_revision'] == initial['edit_revision']
    assert json.loads((root / 'output' / FOLDER / 'transcript-edits.json').read_text(encoding='utf-8'))['segments'] == initial['segments']

    open_dialog()
    evaluate('document.querySelector("[data-merge-target]").value="speaker_1"')
    c.click('[data-merge-confirm]')
    try:
        wait_for(lambda: not evaluate('!!document.querySelector("dialog[open]")') and lanes() == 1, timeout=10)
    except TimeoutError:
        raise AssertionError('merge not applied: ' + str(evaluate('document.querySelector("[data-merge-status]")?.textContent')))
    merged = result()
    assert {r['speaker'] for r in merged['segments']} == {'speaker_1'}, {r['speaker'] for r in merged['segments']}
    assert facts(merged['segments']) == facts(initial['segments']), 'times, ids and text must not change'
    assert [r['end'] for r in merged['segments'] if r['id'] in ('s7', 's40')] == [-1, -1]
    assert 'speaker_2' not in merged['speaker_options'] and merged['hidden_speakers'] == ['speaker_2']
    wait_for(lambda: evaluate('document.querySelectorAll("#speaker-names input").length') == 1, timeout=10)
    assert evaluate('!!document.querySelector("[data-merge-speaker=speaker_2]")') is False
    assert tones() == '1' and joined() > paragraphs_before, (tones(), joined(), paragraphs_before)
    assert evaluate('document.querySelector("#suspicious-count").textContent') == '4 сомнительных'
    assert evaluate('document.querySelector("#speaker-timeline").classList.contains("single-lane")')
    c.screenshot(out / 'speakers-merged.png')

    undo, redo = '#stage-speech .subtitle-history button:first-of-type', '#stage-speech .subtitle-history button:nth-of-type(2)'
    wait_for(lambda: not evaluate(f'document.querySelector("{undo}").disabled'), timeout=10)
    c.click(undo)
    wait_for(lambda: lanes() == 2, timeout=10)
    restored = result()
    assert restored['segments'] == initial['segments'] and restored['hidden_speakers'] == []
    assert 'speaker_2' in restored['speaker_options'] and joined() == paragraphs_before
    try:
        wait_for(lambda: not evaluate(f'document.querySelector("{redo}").disabled'), timeout=10)
    except TimeoutError:
        raise AssertionError(evaluate('document.querySelector("#stage-speech .subtitle-history").innerText'))
    c.click(redo)
    wait_for(lambda: lanes() == 1, timeout=10)
    assert result()['segments'] == merged['segments']
    c.click(undo)
    wait_for(lambda: lanes() == 2, timeout=10)
    assert result()['segments'] == initial['segments']
    open_end_checks(c, wait_for, root, out, result)
    c.click('#workspace-view-menu > summary')
    c.click('.workspace-view-content > button')
    assert evaluate('window.uiErrors') == [], evaluate('window.uiErrors')
    report_checks(c, wait_for, root, out)
    print('PASS: «Объединить с…» confirms in a native dialog (focus on Отмена), moves all replies in one save without touching'
          ' times, ids, text or end=-1, updates colours, timeline and «Абзацы», and one ↶ restores it (↷ repeats);'
          ' ↑/↓ and F8 / Shift+F8 walk the 4 suspicious fragments (2 replies without end, 1 repeated phrase, 1 gap), focus and pause following'
          ' without seeking or editing', flush=True)
