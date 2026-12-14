"""«Скопировать для ИИ» and «Скачать для ИИ (.md)» in the «Экспорт» menu (issue #37).

Disposable fixture of speakers_quality_checks: two renamed participants and two replies without a genuine end.
Checks the real clipboard payload against the server text, the original-only rule, the compactness against TXT,
the download link, and both failure paths (server error, clipboard refusal). No real media or inference.
"""
import json

STATUS = 'Array.from(document.querySelectorAll(\'.vd-help[role=status]\')).map(e=>e.textContent).join("|")'


def run(c, wait_for, out):
    evaluate = c.evaluate
    wait_for(lambda: evaluate('!!document.querySelector("#speech-feed .utterance")'), timeout=20)
    c.call('Emulation.setDeviceMetricsOverride', width=1440, height=900, deviceScaleFactor=1, mobile=False)
    folder = evaluate('new URL(document.querySelector("#download-ai").href).searchParams.get("folder")')
    link = evaluate('(()=>{const a=document.querySelector("#download-ai"),u=new URL(a.href);return {hidden:a.hidden,text:a.textContent,download:u.searchParams.get("download"),path:u.pathname}})()')
    assert link == {'hidden': False, 'text': 'Скачать для ИИ (.md)', 'download': '1', 'path': '/api/transcript-ai'}, link
    evaluate('window.clipboardText=null;window.clipboardCalls=0;Object.defineProperty(navigator,"clipboard",{configurable:true,value:{writeText:async text=>{clipboardCalls++;window.clipboardText=text}}})')

    def open_menu():
        if not evaluate('document.querySelector("details.export-menu").open'):
            c.click('details.export-menu > summary')
        wait_for(lambda: evaluate('document.querySelector("details.export-menu").open'))

    open_menu()
    assert evaluate('document.querySelector("#desktop-copy-ai").textContent') == 'Скопировать для ИИ'
    c.screenshot(out / 'copy-ai-menu-1440x900.png')
    c.click('#desktop-copy-ai')
    wait_for(lambda: evaluate('clipboardText!==null'))
    assert evaluate('!document.querySelector("details.export-menu").open')
    text = evaluate('clipboardText')
    assert 'Текст для ИИ скопирован.' in evaluate(STATUS)
    served = evaluate(f'fetch("/api/transcript-ai?folder={folder}").then(r=>r.text())')
    assert text == served and text.startswith('# Расшифровка: '), text[:200]
    assert '- Участники: Саша (speaker_1), Борис (speaker_2)' in text and 'Это автоматическая расшифровка' in text
    assert '## Реплики' in text and '[00:00:00] Саша: ' in text and 'Борис: ' in text
    assert '-1' not in text and 'Сохранённый перевод' not in text
    plain = evaluate(f'fetch("/api/transcript-text?folder={folder}").then(r=>r.text())')
    body = text.split('## Реплики\n\n', 1)[1]
    assert len(body) < len(plain), (len(body), len(plain))
    assert evaluate(f'fetch("/api/transcript-ai?folder={folder}&download=1").then(r=>r.headers.get("content-disposition"))').startswith('attachment')

    # Server failure: nothing reaches the clipboard and the status says so.
    evaluate('window.clipboardText=null;window.clipboardCalls=0;window.realFetch=window.fetch;window.fetch=(u,o)=>String(u).includes("/api/transcript-ai")?Promise.resolve(new Response("x",{status:500})):realFetch(u,o)')
    open_menu()
    c.click('#desktop-copy-ai')
    wait_for(lambda: 'Не удалось подготовить текст для ИИ.' in evaluate(STATUS))
    assert evaluate('clipboardCalls')==0
    evaluate('window.fetch=window.realFetch')

    # Clipboard refusal: the status points to the download.
    evaluate('Object.defineProperty(navigator,"clipboard",{configurable:true,value:{writeText:async()=>{throw new Error("denied")}}})')
    open_menu()
    c.click('#desktop-copy-ai')
    wait_for(lambda: 'Буфер обмена недоступен. Скачайте «Для ИИ (.md)».' in evaluate(STATUS))
    c.screenshot(out / 'copy-ai-failure-1440x900.png')
    c.call('Emulation.setDeviceMetricsOverride', width=1000, height=800, deviceScaleFactor=1, mobile=False)
    open_menu()
    assert evaluate('document.documentElement.scrollWidth<=innerWidth')
    c.screenshot(out / 'copy-ai-menu-1000x800.png')
    assert evaluate('window.uiErrors') == [], evaluate('window.uiErrors')
    print('PASS: «Скопировать для ИИ» and «Скачать для ИИ (.md)»: server text on the clipboard, compact, original only, '
          'both failure paths', flush=True)
