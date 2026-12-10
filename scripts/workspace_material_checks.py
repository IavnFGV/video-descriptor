"""Unified production tabs: real editor/guards; media time is a fixture shim."""
import json


def run(c, wait_for, root, out, empty_article=False):
    evaluate = c.evaluate

    def visible(selector):
        return evaluate(f'document.querySelector({json.dumps(selector)}).checkVisibility()')

    def ready(name):
        wait_for(lambda: evaluate(f'''document.querySelector('#report-editor').contentDocument?.location.pathname.includes({json.dumps(name + '/report.html')}) &&
          !!document.querySelector('#report-editor').contentDocument.querySelector('.CodeMirror')'''), timeout=35)

    def key(name, code, modifiers=0):
        c.call('Input.dispatchKeyEvent', type='keyDown', key=name, code=name, windowsVirtualKeyCode=code, modifiers=modifiers)

    def version_control(kind, empty=False):
        select = '#recording-' + ('speech' if kind == 'transcript' else kind)
        button = '#delete-version' if kind == 'transcript' else '#delete-notes'
        trigger = f'.recording-version:has({button}) .vd-menu>summary'
        assert evaluate(f'!!document.querySelector({json.dumps(select)}+" option[value=__new__]")')
        assert evaluate(f'!!document.querySelector({json.dumps(select)}+\' option[value=""]\')') == empty
        if kind != 'transcript':
            assert not visible('#open-recording-' + kind)
            assert not visible('#create-recording-notes' if kind == 'notes' else '#construction-article')
        style = evaluate(f'''(()=>{{const select=document.querySelector({json.dumps(select)}),
          label=select.closest('label'),button=document.querySelector({json.dumps(trigger)}),
          row=select.closest('.recording-version'),s=getComputedStyle(select),l=getComputedStyle(label),
          a=select.getBoundingClientRect(),b=button.getBoundingClientRect();return {{
          font:s.fontSize,weight:l.fontWeight,label:l.fontSize,height:a.height,
          adjacent:row.contains(button)&&b.left>=a.right+7&&Math.abs(b.bottom-a.bottom)<1}};}})()''')
        # Compact version row: muted 13 px label, 32 px select, "⋯" menu 8 px to the right.
        assert style['font'] == '13px' and style['label'] == '13px' and style['weight'] == '400', style
        assert style['height'] == 32, style
        if empty:
            assert not visible(trigger)
            return
        assert visible(trigger) and style['adjacent'], style
        c.click(trigger)
        assert visible(button)
        c.click(button)
        assert evaluate('document.querySelector("#delete-version-dialog").open')
        assert evaluate('document.activeElement.id==="cancel-delete-version"')
        heading = c.visible_text('#delete-version-heading')
        assert {'transcript': 'расшифровки', 'notes': 'конспект', 'article': 'статью'}[kind] in heading, heading
        assert evaluate(f'document.querySelector("#delete-version-name").textContent.includes(document.querySelector({json.dumps(select)}).selectedOptions[0].textContent)')
        if kind == 'article':
            assert 'выбранная статья' in c.visible_text('#delete-version-description')
        c.click('#cancel-delete-version')

    evaluate('''workspaceView.reset();window.unifiedFixture={player:document.querySelector('#process-video'),
      frame:document.querySelector('#report-editor'),feed:document.querySelector('#speech-feed'),
      speech:document.querySelector('#recording-speech').value,history:history.length,
      storage:localStorage.getItem('video-descriptor:ui:workspace')};
      history.replaceState({sentinel:'tabs'},'',location.pathname+location.search+'#tabs');
      window.unifiedMutations=[];window.unifiedFetch=fetch;
      window.fetch=(url,options)=>{if(options?.method && options.method!=='GET')unifiedMutations.push(String(url));return unifiedFetch(url,options)}''')
    c.click('#workspace-tab-transcript')
    version_control('transcript')
    c.click('#workspace-tab-notes')
    assert visible('#material-notes-controls') and not visible('.material-tabs')
    assert not visible('#stage-speech') and visible('#stage-notes')
    assert evaluate('document.documentElement.dataset.workspaceTab==="notes"')
    c.fill('#recording-notes', '/output/notes-b/report.html')
    ready('notes-b')
    version_control('notes')
    # A newly completed opposite-kind result must not change the visible kind.
    evaluate('''window.beforeInventoryDoc=unifiedFixture.frame.contentDocument;window.unifiedInventorySeen=false;window.unifiedInventoryRestored=false;
      window.beforeInventoryFetch=fetch;window.fetch=async(url,options)=>{
        const response=await beforeInventoryFetch(url,options);
        if(String(url).startsWith('/api/recording?')){
          if(unifiedInventorySeen){unifiedInventoryRestored=true;return response;}
          const value=await response.clone().json(),report=value.reports.find(item=>item.result_kind!=='article');
          value.reports.unshift({...report,result_kind:'article',url:report.url+'?new-material=1'});
          unifiedInventorySeen=true;return new Response(JSON.stringify(value),{headers:{'Content-Type':'application/json'}});
        }return response;
      }''')
    wait_for(lambda: evaluate('unifiedInventorySeen'), timeout=20)
    assert evaluate('''document.documentElement.dataset.workspaceTab==='notes' &&
      document.querySelector('#material-tab-notes').getAttribute('aria-selected')==='true' &&
      unifiedFixture.frame.contentDocument===beforeInventoryDoc''')
    wait_for(lambda: evaluate('unifiedInventoryRestored'), timeout=20)
    evaluate('window.fetch=beforeInventoryFetch')
    evaluate('''window.notesDoc=unifiedFixture.frame.contentDocument;
      notesDoc.querySelector('[data-notes-view=edit]').click();notesDoc.querySelector('.CodeMirror textarea').focus()''')
    c.call('Input.insertText', text='Unified draft. ')
    assert evaluate('unifiedFixture.frame.contentWindow.notesEditorDirty()')
    # Hiding the same report preserves the document, draft and its undo history.
    c.click('#workspace-tab-details')
    assert visible('#source-details') and not visible('#stage-notes')
    c.click('#workspace-tab-processing')
    assert visible('#recording-processing-tab') and not visible('#stage-notes')
    c.click('#workspace-tab-transcript')
    c.click('#workspace-tab-notes')
    assert evaluate('unifiedFixture.frame.contentDocument===notesDoc && unifiedFixture.frame.contentWindow.notesEditorDirty()')
    blocked_url = evaluate('location.href')
    c.click('#workspace-tab-article')
    assert evaluate('document.activeElement.id==="workspace-tab-notes" && document.documentElement.dataset.workspaceTab==="notes"')
    assert evaluate('location.href') == blocked_url
    assert visible('#recording-status')
    evaluate('notesDoc.querySelector(".CodeMirror textarea").focus()')
    key('z', 90, 2)
    wait_for(lambda: not evaluate('unifiedFixture.frame.contentWindow.notesEditorDirty()'))
    key('Z', 90, 10)
    wait_for(lambda: evaluate('unifiedFixture.frame.contentWindow.notesEditorDirty()'))
    key('z', 90, 2)
    wait_for(lambda: not evaluate('unifiedFixture.frame.contentWindow.notesEditorDirty()'))
    evaluate('notesDoc.querySelector("[data-notes-view=read]").click()')
    # Real timestamp dispatch in the embedded preview reaches the same parent player.
    evaluate('''notesDoc.querySelector('button[data-time="60"]').click()''')
    assert evaluate('unifiedFixture.player.currentTime===60')
    c.click('#workspace-tab-article')
    if empty_article:
        assert evaluate('document.querySelector("#report-editor-card").hidden')
        assert 'Статья ещё не создана' in c.visible_text('#recording-notes-origin')
        assert not visible('#construction-article')
        assert evaluate('!!document.querySelector("#recording-article option[value=__new__]")')
        version_control('article', empty=True)
    else:
        ready('article-a')
        assert visible('#material-article-controls')
        version_control('article')
    c.click('#workspace-tab-notes')
    ready('notes-b')
    assert evaluate('document.querySelector("#recording-notes").value==="/output/notes-b/report.html"')
    # Keyboard uses the shared vd-tabs semantics, including wraparound.
    for name, code, target in [('ArrowRight', 39, 'article'), ('End', 35, 'processing'), ('Home', 36, 'transcript'), ('ArrowLeft', 37, 'processing')]:
        key(name, code)
        assert evaluate('document.activeElement.id') == 'workspace-tab-' + target
    assert evaluate('localStorage.getItem("video-descriptor:ui:workspace")===unifiedFixture.storage')
    c.click('#workspace-tab-transcript')
    # Only the selected material is visible; retired flags do not hide it.
    assert not visible('#stage-notes') and visible('#stage-speech')
    evaluate('workspaceView.setPanel("notes",true);workspaceView.setPanel("article",true)')
    assert not visible('.material-tabs') and visible('#stage-speech')
    c.click('#workspace-tab-notes')
    ready('notes-b')
    for width, height in [(1440, 900), (1200, 820), (1024, 768), (760, 560), (375, 820)]:
        c.call('Emulation.setDeviceMetricsOverride', width=width, height=height, deviceScaleFactor=1, mobile=False)
        geometry = evaluate('''(()=>{const rect=id=>{const r=document.getElementById(id).getBoundingClientRect();return {x:r.x,y:r.y,right:r.right,bottom:r.bottom,w:r.width}};
          return {video:rect('shared-player'),tabs:rect('workspace-tabs'),notes:rect('stage-notes'),overflow:document.documentElement.scrollWidth>innerWidth+1}})()''')
        assert not geometry['overflow'], (width, geometry)
        video, tabs, notes = (geometry[k] for k in ['video', 'tabs', 'notes'])
        if width > 1000:
            assert abs(video['y'] - tabs['y']) < 2 and tabs['x'] >= video['right'], geometry
        else:
            assert tabs['y'] >= video['bottom'] and abs(tabs['x'] - video['x']) < 2, geometry
        assert abs(notes['y'] - tabs['bottom'] - 16) < 2, geometry
        version_control('notes')
        evaluate('''document.querySelector('#report-editor').contentDocument.querySelector('button[data-time="60"]').click()''')
        assert evaluate('unifiedFixture.player.currentTime===60')
        c.screenshot(out / f'unified-tabs-{width}{"-empty" if empty_article else ""}.png')
    evaluate('workspaceView.setLayout("stacked")')
    c.call('Emulation.setDeviceMetricsOverride', width=1440, height=900, deviceScaleFactor=1, mobile=False)
    assert evaluate('document.querySelector("#workspace-tabs").getBoundingClientRect().top>=document.querySelector("#shared-player").getBoundingClientRect().bottom')
    evaluate('workspaceView.setLayout("side");workspaceView.setPanel("video",false);workspaceView.setPanel("transcript",false)')
    c.click('#workspace-tab-notes')
    assert not visible('#shared-player') and visible('#stage-notes')
    assert evaluate('document.querySelector(".stage-content").getBoundingClientRect().width>=document.querySelector(".studio-layout").getBoundingClientRect().width-2')
    evaluate('workspaceView.reset()')
    c.click('#workspace-tab-notes')
    key('Home', 36)
    assert evaluate('''Math.abs(document.querySelector('#stage-speech').getBoundingClientRect().top-
      document.querySelector('#workspace-tabs').getBoundingClientRect().bottom-16)<2''')
    assert evaluate('''(()=>{const strip=document.querySelector('#workspace-tabs'),style=getComputedStyle(document.activeElement);
      return strip.classList.contains('vd-tabs') &&
      document.activeElement.matches(':focus-visible') && style.outlineWidth==='3px' && style.outlineStyle==='solid' &&
      [...strip.querySelectorAll('[role=tab]')].filter(tab=>tab.tabIndex===0).length===1})()''')
    c.call('Emulation.setEmulatedMedia', features=[{'name': 'forced-colors', 'value': 'active'}])
    c.screenshot(out / 'unified-tabs-forced-colors.png')
    c.call('Emulation.setEmulatedMedia', features=[])
    assert evaluate('''unifiedFixture.player===document.querySelector('#process-video') && unifiedFixture.feed===document.querySelector('#speech-feed') &&
      unifiedFixture.frame===document.querySelector('#report-editor') && unifiedFixture.speech===document.querySelector('#recording-speech').value &&
      history.length===unifiedFixture.history && history.state.sentinel==='tabs' && location.hash==='#tabs' '''), evaluate('''({speech:document.querySelector('#recording-speech').value,original:unifiedFixture.speech,
        history:history.length,originalHistory:unifiedFixture.history,state:history.state,hash:location.hash,
        player:unifiedFixture.player===document.querySelector('#process-video'),feed:unifiedFixture.feed===document.querySelector('#speech-feed')})''')
    assert evaluate('unifiedMutations') == []
    assert len(list((root / 'output/jobs').glob('*/job.json'))) == 1
    assert evaluate('window.uiErrors') == [], evaluate('window.uiErrors')
    # Creation entries open the matching form; only the existing preview may run.
    for kind in ['notes', 'article']:
        c.click('#workspace-tab-' + kind)
        control = '#recording-' + kind
        previous = evaluate(f'document.querySelector({json.dumps(control)}).value')
        wait_for(lambda: evaluate('!document.querySelector("#construction-article").disabled'))
        before = evaluate('unifiedFixture.frame.contentDocument.URL')
        c.fill(control, '__new__')
        assert visible('#recording-notes-settings')
        assert evaluate('document.querySelector("#construction-heading").textContent') == ('Настройки новой статьи' if kind == 'article' else 'Настройки нового конспекта')
        assert evaluate(f'document.querySelector({json.dumps(control)}).value') == previous
        assert evaluate('unifiedFixture.frame.contentDocument.URL') == before
        if previous:
            c.fill(control, previous)
            assert not visible('#recording-notes-settings')
        else:
            c.click('#cancel-new-notes')
    assert evaluate('unifiedMutations.every(url=>url==="/api/construction-plan")'), evaluate('unifiedMutations')
    # Retired material flags no longer choose a tab or hide its content.
    for kind in ['notes', 'article']:
        saved = json.dumps({'version': 1, 'layout': 'side', 'panels': {
            'video': True, 'transcript': False, 'notes': kind == 'notes', 'article': kind == 'article'}})
        evaluate(f'''localStorage.setItem('video-descriptor:ui:workspace',{json.dumps(saved)});window.beforeMaterialReload=true''')
        c.call('Page.navigate', url=evaluate('location.origin') + '/create?folder=original')
        wait_for(lambda: evaluate('''!window.beforeMaterialReload && document.body?.classList.contains('has-recording') &&
          document.querySelector('#recording-notes')?.options.length>1'''), timeout=35)
        assert evaluate('document.documentElement.dataset.workspaceTab') == 'transcript'
        assert visible('#stage-speech')
        c.click('#workspace-tab-' + kind)
        assert evaluate(f'document.querySelector("#material-tab-{kind}").getAttribute("aria-selected")==="true"')
        assert visible('#material-' + kind + '-controls') and visible('#stage-notes')
        assert not visible('#stage-speech')
        assert evaluate('localStorage.getItem("video-descriptor:ui:workspace")') == saved
        assert evaluate('window.uiErrors') == [], evaluate('window.uiErrors')
    print('PASS: unified notes/article tabs, empty material, versions, dirty guard, hide/Undo/Redo, timestamps, keyboard, geometry, layout/video flags, forced colors; no generated work', flush=True)
