"""Motion system on a disposable recording fixture (issue #15).

Checks the computed motion of the shared menus, the modal dialog with its backdrop and the
tab indicator in three states: motion on, the in-app «Анимации» switch off (data-motion=off)
and the emulated OS setting prefers-reduced-motion: reduce. The switch persists across a
reload, is shared by «Вид» and the Windows settings page, survives «Восстановить вид по
умолчанию», and menus/dialogs still open, close and return focus without motion.
Also checks the playback speed button: one steady width for «1×» and «1,75×» and one row.
"""
import json

KEY = 'video-descriptor:ui:motion'
MENU = '.workspace-view-content'
HELP_MENU = '#desktop-help-menu .desktop-menu-content'
DIALOG = '#desktop-shortcuts-dialog'


def run(c, wait_for, workspace_ready, out):
    evaluate = c.evaluate

    def key(name, vk):
        c.call('Input.dispatchKeyEvent', type='keyDown', key=name, code=name, windowsVirtualKeyCode=vk)
        c.call('Input.dispatchKeyEvent', type='keyUp', key=name, code=name, windowsVirtualKeyCode=vk)

    def load(url=None):
        # A marker on the old document: readiness counts only on the new one.
        evaluate('window.motionCheckOldPage=true')
        c.call('Page.reload') if url is None else c.call('Page.navigate', url=url)
        wait_for(lambda: evaluate('!window.motionCheckOldPage&&document.readyState==="complete"'), timeout=35)

    def frames():
        evaluate('new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(r)))')

    def style(selector, pseudo=None):
        return evaluate(f'''(()=>{{const s=getComputedStyle(document.querySelector({json.dumps(selector)}),{json.dumps(pseudo)});
          return {{animation:s.animationName,animationDuration:s.animationDuration,transition:s.transitionDuration,property:s.transitionProperty}}}})()''')

    def open_view_menu():
        c.click('#workspace-view-menu summary')
        wait_for(lambda: evaluate('document.querySelector("#workspace-view-menu").open'), timeout=5)
        return style(MENU)

    def close_with_escape(selector, focus):
        key('Escape', 27)
        wait_for(lambda: not evaluate(f'document.querySelector({json.dumps(selector)}).open'), timeout=5)
        wait_for(lambda: evaluate(f'document.activeElement===document.querySelector({json.dumps(focus)})'), timeout=5)

    def open_help_menu():
        c.click('#desktop-help-menu summary')
        wait_for(lambda: evaluate('document.querySelector("#desktop-help-menu").open'), timeout=5)
        return style(HELP_MENU)

    def open_dialog():
        open_help_menu()
        c.click('#desktop-shortcuts-open')
        wait_for(lambda: evaluate(f'document.querySelector({json.dumps(DIALOG)}).open'), timeout=5)
        wait_for(lambda: evaluate(f'document.activeElement===document.querySelector("{DIALOG} button")'), timeout=5)
        return style(DIALOG), style(DIALOG, '::backdrop')

    def tab_switch():
        # Transitions running right after a tab change, and the indicator's resting position.
        return evaluate('''(async()=>{const tabs=document.querySelectorAll('#workspace-tabs [role=tab]');
          const next=[...tabs].find(t=>t.getAttribute('aria-selected')!=='true'&&t.checkVisibility());next.click();
          await new Promise(r=>requestAnimationFrame(r));
          const line=document.getAnimations().filter(a=>a.effect?.target===document.querySelector('#workspace-tabs')&&a.effect?.pseudoElement==='::after');
          const running=line.map(a=>a.transitionProperty);
          await Promise.all(line.map(a=>a.finished.catch(()=>null)));
          const style=getComputedStyle(document.querySelector('#workspace-tabs'),'::after'),box=next.getBoundingClientRect(),list=document.querySelector('#workspace-tabs').getBoundingClientRect();
          return {running,left:Math.round(parseFloat(style.left)),expected:Math.round(box.left-list.left),width:Math.round(parseFloat(style.width)),tab:Math.round(box.width)}})()''')

    def assert_still(label):
        menu = open_view_menu()
        assert menu['animation'] == 'none', (label, menu)
        close_with_escape('#workspace-view-menu', '#workspace-view-menu summary')
        help_menu = open_help_menu()
        assert help_menu['animation'] == 'none', (label, help_menu)
        key('Escape', 27)
        dialog, backdrop = open_dialog()
        assert dialog['animation'] == 'none' and backdrop['animation'] == 'none', (label, dialog, backdrop)
        close_with_escape(DIALOG, '#desktop-help-menu summary')
        tabs = style('#workspace-tabs', '::after')
        button = style('#workspace-tabs [role=tab]')
        assert set(tabs['transition'].split(', ')) == {'0s'} and set(button['transition'].split(', ')) == {'0s'}, (label, tabs, button)
        switched = tab_switch()
        assert switched['running'] == [] and abs(switched['left'] - switched['expected']) <= 1, (label, switched)
        assert evaluate('vdMotion.allowed()') is False, label

    wait_for(lambda: evaluate('!!document.querySelector("#workspace-view-menu")'))
    evaluate(f'localStorage.removeItem({json.dumps(KEY)})')
    load()
    wait_for(workspace_ready, timeout=35)
    wait_for(lambda: evaluate('!!document.querySelector("#workspace-view-menu summary")?.checkVisibility()'), timeout=10)
    evaluate('window.uiErrors.splice(0)')
    assert evaluate('document.documentElement.dataset.motion') is None and evaluate('vdMotion.allowed()') is True

    # Motion on: short enter animations and a sliding tab indicator, all from the duration tokens.
    menu = open_view_menu()
    assert menu['animation'] == 'vd-enter' and menu['animationDuration'] == '0.15s', menu
    assert evaluate('document.querySelector("#view-motion").checked') is True
    assert evaluate('document.querySelector("[data-motion-system-note]").hidden') is True
    evaluate('new Promise(r=>setTimeout(r,400))')  # let the enter animation finish
    c.screenshot(out / 'motion-view-menu.png')
    close_with_escape('#workspace-view-menu', '#workspace-view-menu summary')
    help_menu = open_help_menu()
    assert help_menu['animation'] == 'vd-enter' and help_menu['animationDuration'] == '0.15s', help_menu
    key('Escape', 27)
    dialog, backdrop = open_dialog()
    assert dialog['animation'] == 'vd-enter' and dialog['animationDuration'] == '0.25s', dialog
    assert backdrop['animation'] == 'vd-fade' and backdrop['animationDuration'] == '0.25s', backdrop
    close_with_escape(DIALOG, '#desktop-help-menu summary')
    tabs = style('#workspace-tabs', '::after')
    assert set(tabs['transition'].split(', ')) == {'0.25s'} and 'left' in tabs['property'], tabs
    assert style('#workspace-tabs [role=tab]')['transition'].startswith('0.15s')
    assert style('.vd-button')['transition'] == '0.15s'
    switched = tab_switch()
    assert 'left' in switched['running'] or 'right' in switched['running'], switched
    assert abs(switched['left'] - switched['expected']) <= 1 and abs(switched['width'] - switched['tab']) <= 1, switched
    c.click('#workspace-tab-transcript')

    # The «Анимации» switch in «Вид» turns motion off and persists.
    open_view_menu()
    c.click('#view-motion')
    wait_for(lambda: evaluate('document.documentElement.dataset.motion') == 'off', timeout=5)
    assert json.loads(evaluate(f'localStorage.getItem({json.dumps(KEY)})')) == {'version': 1, 'enabled': False}
    key('Escape', 27)
    assert_still('switch off')
    load()
    wait_for(workspace_ready, timeout=35)
    assert evaluate('document.documentElement.dataset.motion') == 'off'
    open_view_menu()
    assert evaluate('document.querySelector("#view-motion").checked') is False
    # «Восстановить вид по умолчанию» resets panels, not the motion preference.
    c.click('#workspace-view-menu .workspace-view-content>button')
    assert evaluate('document.documentElement.dataset.motion') == 'off'
    key('Escape', 27)
    assert_still('after reload')

    # The same switch on the Windows settings page.
    url = evaluate('location.href')
    load(evaluate('new URL("/#settings",location.href).href'))
    wait_for(lambda: evaluate('!!document.querySelector("#setup-extra-tab")'), timeout=20)
    c.click('#setup-extra-tab')
    wait_for(lambda: evaluate('document.querySelector("#settings-motion").checkVisibility()'), timeout=5)
    assert evaluate('document.querySelector("#settings-motion").checked') is False
    settings_tabs = style('#desktop-settings-index', '::after')
    assert set(settings_tabs['transition'].split(', ')) == {'0s'}, settings_tabs
    c.click('#settings-motion')
    wait_for(lambda: evaluate('document.documentElement.dataset.motion') is None, timeout=5)
    assert json.loads(evaluate(f'localStorage.getItem({json.dumps(KEY)})')) == {'version': 1, 'enabled': True}
    settings_tabs = style('#desktop-settings-index', '::after')
    assert set(settings_tabs['transition'].split(', ')) == {'0.25s'}, settings_tabs
    frames()
    c.screenshot(out / 'motion-settings.png')

    # The OS setting wins over an enabled switch.
    load(url)
    wait_for(workspace_ready, timeout=35)
    c.call('Emulation.setEmulatedMedia', features=[{'name': 'prefers-reduced-motion', 'value': 'reduce'}])
    try:
        assert evaluate('document.documentElement.dataset.motion') is None
        assert_still('reduced motion')
        open_view_menu()
        assert evaluate('document.querySelector("#view-motion").checked') is True
        assert evaluate('document.querySelector("[data-motion-system-note]").hidden') is False
        key('Escape', 27)
    finally:
        c.call('Emulation.setEmulatedMedia', features=[])

    # Playback speed: a bordered control of one width, on one row with the player actions.
    c.click('#workspace-tab-transcript')
    for width in (1000, 1200):
        c.call('Emulation.setDeviceMetricsOverride', width=width, height=900, deviceScaleFactor=1, mobile=False)
        frames()
        row = evaluate('''(()=>{const b=document.querySelector('#playback-rate'),s=getComputedStyle(b),items=[...document.querySelector('#shared-player .player-actions').children].filter(e=>e.checkVisibility());
          return {border:s.borderTopStyle,width:b.offsetWidth,fits:b.scrollWidth<=b.clientWidth,rows:new Set(items.map(e=>Math.round(e.getBoundingClientRect().top+e.getBoundingClientRect().height/2))).size}})()''')
        assert row['border'] == 'solid' and row['fits'] and row['rows'] == 1, (width, row)
        while evaluate('document.querySelector("#playback-rate").textContent') != '1,75×':
            c.click('#playback-rate')
        wide = evaluate('[document.querySelector("#playback-rate").offsetWidth,document.querySelector("#playback-rate").scrollWidth<=document.querySelector("#playback-rate").clientWidth]')
        assert wide == [row['width'], True], (width, row, wide)
        c.screenshot(out / f'motion-speed-{width}.png')
        while evaluate('document.querySelector("#playback-rate").textContent') != '1×':
            c.click('#playback-rate')
    c.call('Emulation.setDeviceMetricsOverride', width=1920, height=1080, deviceScaleFactor=1, mobile=False)
    evaluate(f'localStorage.removeItem({json.dumps(KEY)});localStorage.removeItem("video-descriptor:ui:playback")')
    assert evaluate('window.uiErrors') == [], evaluate('window.uiErrors')
    print('PASS: motion tokens on menus, dialog, backdrop and tab indicator; «Анимации» off and reduced motion give no'
          ' animation or transition; switch persists across reload and settings, survives view reset; menus/dialog'
          ' open, close and return focus; speed button bordered, steady width, one row at 1000/1200', flush=True)
