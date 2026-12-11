"""Speaker merge and suspicious-fragment navigation on a disposable recording fixture (issues #27, #29).

#27: «Объединить с…» in «Участники…» opens a native dialog with focus on «Отмена»; cancelling changes nothing;
confirming moves every reply to the target in one save: times, text, ids and end=-1 stay, the source leaves the lists,
the speaker timeline shows one lane and «Абзацы» joins the replies; one ↶ restores everything, ↷ repeats it.
#29: replies with end=-1 and the listed recognition gap are the only suspicious fragments; ↑/↓ and F8 / Shift+F8 walk
them, scroll, focus, pause following and never seek or change a time. No inference, no real media.
"""
import json

FEED = '#speech-feed'
FOLDER = None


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
    assert evaluate('document.querySelector("#suspicious-count").textContent') == '3 сомнительных'
    assert evaluate(f'document.querySelectorAll("{FEED} [data-suspicious]").length') == 2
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
    wait_for(lambda: evaluate('document.activeElement.matches("[data-gap-id]")'), timeout=5)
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
    assert evaluate('document.querySelector("#suspicious-count").textContent') == '3 сомнительных'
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
    c.click('#workspace-view-menu > summary')
    c.click('.workspace-view-content > button')
    assert evaluate('window.uiErrors') == [], evaluate('window.uiErrors')
    print('PASS: «Объединить с…» confirms in a native dialog (focus on Отмена), moves all replies in one save without touching'
          ' times, ids, text or end=-1, updates colours, timeline and «Абзацы», and one ↶ restores it (↷ repeats);'
          ' ↑/↓ and F8 / Shift+F8 walk the 3 suspicious fragments (2 replies without end, 1 gap), focus and pause following'
          ' without seeking or editing', flush=True)
