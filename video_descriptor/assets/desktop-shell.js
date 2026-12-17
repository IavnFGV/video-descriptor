/* Shared application commands and chrome; never owns jobs, media or editors. */
(() => {
  if(new URLSearchParams(location.search).get('embedded')==='1')return;
  if(window.desktopShellEnvironment)return;
  // One health snapshot for the shell and its existing page controllers.
  const listeners=new Set();
  let environment={kind:'pending',health:null}, request=null, confirmedKind=null;
  function notify(listener,value){try{listener(value);}catch(error){console.error('Desktop shell environment listener failed',error);}}
  function publish(value){
    environment=value;
    if(['windows','web','offline'].includes(value.kind))confirmedKind=value.kind;
    for(const listener of listeners)notify(listener,value);
    return value;
  }
  function readEnvironment(retry=false){
    if(request)return request;
    if(!retry&&environment.kind!=='pending')return Promise.resolve(environment);
    if(location.protocol==='file:')return Promise.resolve(publish({kind:'offline',health:null}));
    publish({kind:'pending',health:null});
    const controller=new AbortController(), timeout=setTimeout(()=>controller.abort(),10000);
    request=fetch('/health',{cache:'no-store',signal:controller.signal}).then(response=>{
      if(!response.ok)throw Error('health unavailable');
      return response.json();
    }).then(health=>{
      if(health?.app==='video-descriptor-windows'&&typeof health.instance==='string'&&health.instance)
        return publish({kind:'windows',health});
      if(health?.status==='ok'&&!health.app)return publish({kind:'web',health});
      throw Error('unknown health response');
    }).catch(()=>publish({kind:'unavailable',health:null})).finally(()=>{clearTimeout(timeout);request=null;});
    return request;
  }
  const shellEnvironment={read:readEnvironment,subscribe(listener){listeners.add(listener);notify(listener,environment);return()=>listeners.delete(listener);}};
  window.desktopShellEnvironment=shellEnvironment;
  readEnvironment();
  const menuDescriptions={file:'Файл',view:'Вид',tools:'Инструменты',help:'Справка'};
  const routeMaps={
    windows:{new:'/#new',records:'/#records',settings:'/#settings',diagnostics:'/#diagnostics',ollama:'/help/ollama',lmstudio:'/help/lmstudio'},
    web:{new:'/create',records:'/output/'},
    offline:{}
  };
  const route=command=>(routeMaps[confirmedKind]||routeMaps.web)[command];
  let mounted=false;
  function start(){
    if(mounted)return;
    const $=id=>document.getElementById(id), localNavigation=document.querySelector('.sidebar nav');
    const navigation=localNavigation||document.querySelector('.vd-global-nav');
    if(!navigation)return;
    mounted=true;
    document.body.classList.add('vd-desktop');
    const brand=document.querySelector('.brand>span:last-child');if(brand)brand.textContent='Video Descriptor';
    const existingHeader=document.querySelector('.topbar');
    const header=existingHeader||document.createElement('header');
    header.classList.add('desktop-header');
    if(!existingHeader){
      const skip=document.querySelector('body>.vd-skip,body>.skip');
      if(skip)skip.after(header);else document.body.prepend(header);
    }
    // Retain legacy IDs for their existing handlers, but no second navigation surface.
    if($('sidebar-toggle'))$('sidebar-toggle').hidden=true;
    // Brand mark on the left opens the record library, like a home link; the version lives in the caption and «О программе».
    // Without a library route (a saved file report) it stays a plain, non-interactive mark.
    const mark=document.createElement('button');mark.type='button';mark.className='desktop-brand';mark.title='Записи';mark.setAttribute('aria-label','Записи');
    mark.dataset.desktopCommand='records';mark.dataset.desktopNavigation='';
    mark.innerHTML='<svg viewBox="0 0 20 20" width="20" height="20"><rect width="20" height="20" rx="5"/><path d="M5 10v0M8 7v6M11 5v10M14 8v4" stroke-width="2" stroke-linecap="round"/></svg>';
    if(!header.querySelector('.desktop-brand'))header.prepend(mark);
    const bar=document.createElement('nav');bar.className='desktop-menu-bar';bar.setAttribute('aria-label','Команды приложения');header.append(bar);
    function menu(id,title){
      const details=document.createElement('details'),summary=document.createElement('summary'),body=document.createElement('div');
      details.id=id;details.className='desktop-menu';summary.textContent=title;body.className='desktop-menu-content';details.append(summary,body);bar.append(details);return {details,body};
    }
    function link(body,title,key,id){
      // In-app destinations are buttons: links would show the local URL in a WebView2 status bar.
      const a=id&&$(id)||document.createElement('button');a.textContent=title;if(a.tagName==='BUTTON')a.type='button';
      if(id)a.id=id;
      a.dataset.desktopCommand=key;a.dataset.desktopNavigation='';
      body.append(a);return a;
    }
    function command(body,title,run){const b=document.createElement('button');b.type='button';b.className='vd-button vd-button--quiet vd-button--compact';b.textContent=title;b.onclick=run;body.append(b);return b;}
    const file=menu('desktop-file-menu',menuDescriptions.file);
    link(file.body,'Новая запись…','new');
    link(file.body,'Записи','records','records-open');
    const view=menu('desktop-view-menu',menuDescriptions.view);
    view.details.hidden=true;
    const tools=menu('desktop-tools-menu',menuDescriptions.tools);
    link(tools.body,'Настройки AI и подключения…','settings','setup-open');
    link(tools.body,'Диагностика…','diagnostics','diagnostics-open');
    // The old recording-only dialog omits Ollama. All entry points use the shared form.
    if($('open-connections'))$('open-connections').hidden=true;
    const help=menu('desktop-help-menu',menuDescriptions.help);
    const about=document.createElement('dialog');about.id='desktop-help-dialog';about.className='vd-dialog';about.setAttribute('aria-labelledby','desktop-help-heading');
    about.innerHTML='<h2 id="desktop-help-heading">Video Descriptor</h2><p>Рабочее пространство записи</p><ol><li>Откройте или добавьте видео или аудио.</li><li>Расшифруйте речь и при необходимости разделите её по участникам.</li><li>Проверьте текст по видео. Нажмите на время для перехода, на текст реплики — для правки.</li><li>Скопируйте нужный текст или скачайте TXT, SRT либо VTT рядом с расшифровкой.</li></ol><p>В меню «Вид» включаются конспект, статья и технические сведения. Скрытие не останавливает обработку и не удаляет материалы.</p><p>Сочетания клавиш для воспроизведения, правки и поиска — в меню «Справка». Несохранённые изменения защищены при переходах.</p><p class="desktop-help-version vd-help"></p><div class="vd-actions"><button type="button" class="vd-button">Закрыть</button></div>';
    function openAbout(){
      about.querySelector('.desktop-help-version').textContent=versionLabel(environment.health)||'Video Descriptor';
      closeMenus();about.showModal();
    }
    command(help.body,'О приложении и работе с записью',openAbout);
    // One list of keyboard shortcuts; playback.js, speech-edit.js and find-replace.js own the behaviour described here.
    const keys=document.createElement('dialog');keys.id='desktop-shortcuts-dialog';keys.className='vd-dialog';keys.setAttribute('aria-labelledby','desktop-shortcuts-heading');
    const rows=list=>'<dl class="vd-shortcuts">'+list.map(([combo,text])=>'<dt>'+combo.split(' / ').map(item=>'<kbd>'+item+'</kbd>').join(' / ')+'</dt><dd>'+text+'</dd>').join('')+'</dl>';
    keys.innerHTML='<h2 id="desktop-shortcuts-heading">Сочетания клавиш</h2>'+
      '<h3>Воспроизведение</h3><p class="vd-help">Работают и во время набора текста — в реплике или в конспекте. Запятая и точка — это клавиши Б и Ю в русской раскладке.</p>'+
      rows([['Ctrl+Пробел','пауза или продолжить'],['Ctrl+,','назад на 5 секунд'],['Ctrl+.','вперёд на 5 секунд'],['Ctrl+Shift+Пробел','послушать текущую реплику с начала'],
        ['Ctrl+Shift+,','медленнее'],['Ctrl+Shift+.','быстрее']])+
      '<p class="vd-help">Скорость меняется и кнопкой «1×» над видео: от 0,75× до 2×, приложение её запомнит. После паузы видео продолжает на полторы секунды раньше, чтобы не пропустить последние слова.</p>'+
      '<h3>Правка реплики</h3>'+
      rows([['Щелчок по тексту','исправить реплику'],['Enter','сохранить и перейти к следующей'],['Shift+Enter','новая строка'],['Ctrl+Enter','сохранить и остаться'],
        ['Tab / Shift+Tab','следующая или предыдущая реплика'],['↑ / ↓','на краю текста — к соседней реплике'],['Esc','отменить правку'],
        ['Ctrl+щелчок / Alt+щелчок','слушать с этой реплики'],['Ctrl+Z / Ctrl+Shift+Z','отменить или вернуть сохранённую правку']])+
      '<h3>Поиск в расшифровке</h3>'+
      rows([['Ctrl+F','найти'],['Ctrl+H','найти и заменить'],['Enter / Shift+Enter','следующее или предыдущее совпадение'],['F3 / Shift+F3','то же, пока поиск открыт'],
        ['Enter в поле замены','заменить текущее совпадение'],['Esc','закрыть поиск']])+
      '<p class="vd-help">Без «Учитывать регистр» буквы ё и е считаются одинаковыми. «Заменить все» отменяется одним шагом — кнопкой «↶ Отменить».</p>'+
      '<h3>Проверка расшифровки</h3>'+
      rows([['F8 / Shift+F8','следующий или предыдущий сомнительный фрагмент: реплика без конца и участок без таймкодов']])+
      '<h3>Мои заметки</h3>'+
      rows([['F9','заметка к выделенному тексту, а без выделения — к реплике под курсором или к той, что звучит'],['Ctrl+Enter','сохранить заметку']])+
      '<h3>Шкала участников</h3>'+
      rows([['← / →','назад или вперёд на 5 секунд'],['PageDown / PageUp','назад или вперёд на 30 секунд'],['Home / End','к началу или концу записи']])+
      '<h3>Конспект и статья</h3>'+
      rows([['Ctrl+S','сохранить'],['Ctrl+Z / Ctrl+Shift+Z','отменить или вернуть']])+
      '<div class="vd-actions"><button type="button" class="vd-button">Закрыть</button></div>';
    function openShortcuts(){
      closeMenus();keys.showModal();
      // The list is read from the top; focus stays on «Закрыть», Escape closes too.
      keys.querySelector('button').focus({preventScroll:true});keys.scrollTop=0;
    }
    command(help.body,'Сочетания клавиш',openShortcuts).id='desktop-shortcuts-open';
    link(help.body,'Подключение Ollama','ollama');
    link(help.body,'Подключение LM Studio','lmstudio');
    const helpSummary=help.details.querySelector('summary');
    about.querySelector('button').onclick=()=>about.close();about.addEventListener('close',()=>helpSummary.focus());document.body.append(about);
    keys.querySelector('button').onclick=()=>keys.close();keys.addEventListener('close',()=>helpSummary.focus());document.body.append(keys);
    // The readiness summary speaks in the header only when something needs attention.
    const summary=document.querySelector('.sidebar .system-summary');if(summary)header.append(summary);
    const caption=document.createElement('span');caption.className='desktop-app-caption';header.append(caption);
    const feedback=document.createElement('p');feedback.className='desktop-command-status';feedback.setAttribute('role','status');header.after(feedback);
    const connection=document.createElement('p');connection.className='desktop-environment-status';connection.hidden=true;header.after(connection);
    const connectionText=document.createElement('span');connectionText.setAttribute('role','status');
    const retry=document.createElement('button');retry.type='button';retry.className='vd-button vd-button--quiet vd-button--compact';retry.textContent='Повторить';
    retry.addEventListener('click',()=>readEnvironment(true));connection.append(connectionText,retry);
    function versionLabel(health){
      return health?.version?'Video Descriptor '+health.version+(health.build==null?'':' · билд '+(health.build>=12?String(health.build).padStart(4,'0'):health.build)):'';
    }
    let updatesLoading=null, commandsMounted=false, stopping=false;
    function loadUpdates(){
      if(window.updatesUI)return Promise.resolve(window.updatesUI);
      if(updatesLoading)return updatesLoading;
      updatesLoading=new Promise((resolve,reject)=>{
        const script=document.createElement('script');script.src='/updates.js';
        script.onload=()=>window.updatesUI?resolve(window.updatesUI):reject(Error('updates controller unavailable'));
        script.onerror=()=>{script.remove();reject(Error('updates controller unavailable'));};
        document.head.append(script);
      }).catch(error=>{updatesLoading=null;throw error;});
      return updatesLoading;
    }
    function mountWindowsCommands(){
      if(commandsMounted)return;
      commandsMounted=true;
      const stop=command(file.body,'Завершить приложение',async()=>{
        if(stopping||environment.kind!=='windows')return;
        stopping=true;
        if(!await mayLeave(stop)||environment.kind!=='windows'){stopping=false;return;}
        stop.disabled=true;stop.setAttribute('aria-busy','true');feedback.textContent='Завершаем приложение…';
        try{
          const response=await fetch('/api/native/stop',{method:'POST',headers:{'X-App-Instance':environment.health.instance}});
          const result=await response.json();
          if(!response.ok)throw Error(result.error||'Не удалось завершить приложение.');
          window.desktopShellStopped=true;window.updatesUI?.suspend();closeMenus();file.details.querySelector('summary').focus();
          feedback.textContent='Приложение завершено. Эту вкладку можно закрыть.';
          window.dispatchEvent(new Event('desktop-application-stopped'));
        }catch(error){feedback.textContent=error.message;stop.disabled=false;restoreFocus(stop);}
        finally{stopping=false;stop.disabled=window.desktopShellStopped===true;stop.setAttribute('aria-busy','false');}
      });stop.id='stop';
      const check=command(help.body,'Проверить обновления',()=>{});check.id='updates-check';check.disabled=true;help.body.prepend(check);
      const badge=command(header,'Обновление',()=>{});badge.id='updates-badge';badge.hidden=true;badge.setAttribute('aria-label','Доступно обновление');
      const dialog=document.createElement('dialog');dialog.id='updates-dialog';dialog.className='vd-dialog';dialog.setAttribute('aria-labelledby','updates-heading');
      dialog.innerHTML='<h2 id="updates-heading">Обновления</h2><p id="updates-status" role="status" aria-live="polite"></p><p id="updates-installed"></p><p id="updates-available"></p><h3 id="updates-title"></h3><p id="updates-notes" class="vd-help"></p><div class="vd-actions"><button id="updates-download" type="button" class="vd-button vd-button--primary" hidden>Скачать установщик</button><button id="updates-open" type="button" class="vd-button" hidden>Открыть страницу релиза</button><button id="updates-later" type="button" class="vd-button">Позже</button></div>';
      document.body.append(dialog);
      let returnTo=help.details.querySelector('summary');
      check.addEventListener('click',()=>{returnTo=help.details.querySelector('summary');closeMenus();});
      badge.addEventListener('click',()=>{returnTo=badge;closeMenus();});
      dialog.addEventListener('close',()=>{(returnTo.checkVisibility()?returnTo:help.details.querySelector('summary')).focus();});
      // Contact the developer: one local zip (problem, question or idea); a release build can also send it on request.
      const report=command(help.body,'Связаться с разработчиком…',()=>{
        closeMenus();reportStatus.textContent='';reportStatus.className='';reportReveal.hidden=true;reportPath=reportArchive='';
        const sendable=environment.health?.report_send===true;
        reportSend.hidden=!sendable;$('support-send-help').hidden=!sendable;$('support-save-help').hidden=sendable;
        reportSend.textContent='Отправить разработчику';
        reportCreate.className=sendable?'vd-button':'vd-button vd-button--primary';
        const newer=window.updatesUI?.available?.();
        $('support-update').hidden=!newer;
        if(newer)$('support-update-text').textContent='У вас '+newer.installed+', доступна '+newer.latest+'. Возможно, проблема уже исправлена. Сообщение можно отправить и без обновления.';
        reportDialog.showModal();reportText.focus();
      });report.id='support-report-open';check.after(report);
      const reportDialog=document.createElement('dialog');reportDialog.id='support-dialog';reportDialog.className='vd-dialog';reportDialog.setAttribute('aria-labelledby','support-heading');
      reportDialog.innerHTML='<h2 id="support-heading">Связаться с разработчиком</h2>'+
        '<p id="support-help" class="vd-help">Опишите проблему, вопрос или идею. Если что-то пошло не так, расскажите, что вы делали и что случилось. В отчёт войдут это описание, журналы заданий и приложения, версия приложения и сведения о системе. Имена видеофайлов и пути к папкам могут встречаться в журналах. Видео, расшифровки, конспекты, запросы к моделям и ключи в отчёт не попадают.</p>'+
        '<p id="support-send-help" class="vd-help" hidden>«Отправить разработчику» передаст этот архив на сервер отчётов автора приложения. Отправка происходит только по этой кнопке; копия архива остаётся на рабочем столе. Если в журналах нет ошибок, текст сообщения придёт автору в личный чат Telegram.</p>'+
        '<p id="support-save-help" class="vd-help">Приложение сохранит архив на рабочий стол. Отправьте его разработчикам.</p>'+
        '<div id="support-update" hidden><p id="support-update-text" class="vd-help"></p><div class="vd-actions"><button id="support-update-open" type="button" class="vd-button">Посмотреть обновление</button></div></div>'+
        '<label class="vd-field" for="support-description">Сообщение<textarea id="support-description" class="vd-textarea" rows="6" maxlength="5000" required aria-describedby="support-help support-status"></textarea></label>'+
        '<p id="support-status" role="status" aria-live="polite"></p>'+
        '<div class="vd-actions"><button id="support-send" type="button" class="vd-button vd-button--primary" hidden>Отправить разработчику</button><button id="support-create" type="button" class="vd-button vd-button--primary">Сохранить на диск</button><button id="support-reveal" type="button" class="vd-button" hidden>Показать файл</button><button id="support-close" type="button" class="vd-button">Закрыть</button></div>';
      document.body.append(reportDialog);
      const reportText=$('support-description'),reportStatus=$('support-status'),reportCreate=$('support-create'),reportSend=$('support-send'),reportReveal=$('support-reveal');
      let reporting=false,reportPath='',reportArchive='';
      reportText.addEventListener('input',()=>{if(reportPath&&!reportSend.hidden){reportPath='';reportSend.textContent='Отправить разработчику';}});
      async function postReport(url,payload){
        const response=await fetch(url,{method:'POST',headers:{'Content-Type':'application/json','X-App-Instance':environment.health.instance},body:JSON.stringify(payload)});
        const result=await response.json().catch(()=>({}));
        if(!response.ok)throw Error(result.error||'Не удалось собрать отчёт.');
        return result;
      }
      async function runReport(button,busyText,statusText,work){
        if(reporting)return;
        if(!reportPath&&!reportText.value.trim()){
          reportText.setAttribute('aria-invalid','true');reportStatus.className='vd-error';
          reportStatus.textContent='Опишите проблему, вопрос или идею в нескольких словах.';reportText.focus();return;
        }
        if(environment.kind!=='windows'){reportStatus.className='vd-error';reportStatus.textContent='Приложение недоступно. Повторите после подключения.';return;}
        const label=button.textContent;
        reporting=true;reportText.removeAttribute('aria-invalid');
        for(const control of [reportSend,reportCreate,reportReveal])control.disabled=true;
        button.setAttribute('aria-busy','true');button.textContent=busyText;
        reportStatus.className='';reportStatus.textContent=statusText;
        try{await work();}
        catch(error){reportStatus.className='vd-error';reportStatus.textContent=error.message;}
        finally{
          reporting=false;for(const control of [reportSend,reportCreate,reportReveal])control.disabled=false;
          button.setAttribute('aria-busy','false');if(button.textContent===busyText)button.textContent=label;
        }
      }
      reportCreate.addEventListener('click',()=>runReport(reportCreate,'Собираем…','Собираем журналы и состояние задач…',async()=>{
        const result=await postReport('/api/support/report',{description:reportText.value});
        reportText.value='';reportPath='';reportSend.textContent='Отправить разработчику';reportReveal.hidden=true;
        reportStatus.textContent='Готово. Архив сохранён: '+result.path+'. Папка открыта в Проводнике — отправьте этот файл разработчикам.';
      }));
      reportSend.addEventListener('click',()=>runReport(reportSend,'Отправляем…','Собираем отчёт и отправляем разработчику. Это может занять до двух минут…',async()=>{
        const result=reportPath?await postReport('/api/support/send',{path:reportPath}):await postReport('/api/support/report',{description:reportText.value,send:true});
        reportPath=reportArchive=result.path;reportReveal.hidden=false;
        if(result.sent){
          reportText.value='';reportPath='';reportSend.textContent='Отправить разработчику';
          reportStatus.textContent='Отправлено, спасибо. Копия архива: '+result.path+'.';
        }else{
          reportSend.textContent='Повторить отправку';reportStatus.className='vd-error';
          reportStatus.textContent='Не отправлено: '+(result.send_error?.message||'ошибка отправки.')+' Архив сохранён: '+result.path+' — его можно прислать вручную.';
        }
      }));
      reportReveal.addEventListener('click',async()=>{
        if(!reportArchive||reporting)return;
        try{await postReport('/api/support/reveal',{path:reportArchive});}
        catch(error){reportStatus.className='vd-error';reportStatus.textContent=error.message;}
      });
      // The typed message stays in the field, so the user can come back to it.
      $('support-update-open').addEventListener('click',()=>{reportDialog.close();returnTo=help.details.querySelector('summary');dialog.showModal();});
      $('support-close').addEventListener('click',()=>reportDialog.close());
      reportDialog.addEventListener('close',()=>{help.details.querySelector('summary').focus();});
    }
    shellEnvironment.subscribe(value=>{
      if(value.kind!=='unavailable'&&connection.contains(document.activeElement))file.details.querySelector('summary').focus();
      connection.hidden=value.kind!=='unavailable';retry.disabled=value.kind==='pending';
      connectionText.textContent=value.kind==='unavailable'?'Приложение недоступно.':'';
      bar.hidden=value.kind==='offline';
      caption.textContent=value.health?.version?'v'+value.health.version:'';caption.title=versionLabel(value.health)||'Video Descriptor';
      for(const a of document.querySelectorAll('[data-desktop-command]')){
        const href=route(a.dataset.desktopCommand);
        if(a===mark){a.disabled=!href;a.tabIndex=href?0:-1;if(href)a.dataset.href=href;continue;}
        a.hidden=!href;if(href){if(a.tagName==='A')a.href=href;else a.dataset.href=href;}
      }
      tools.details.hidden=![...tools.body.querySelectorAll('[data-desktop-command]')].some(a=>!a.hidden);
      if(value.kind==='windows'){
        mountWindowsCommands();$('stop').disabled=stopping||window.desktopShellStopped===true;
        loadUpdates().then(ui=>{
          if(environment.kind==='windows'&&!window.desktopShellStopped){ui.init(environment.health.instance);feedback.textContent='';}
        }).catch(()=>{feedback.textContent='Не удалось загрузить обновления. Повторите проверку подключения.';connection.hidden=false;retry.disabled=false;});
      }else{
        window.updatesUI?.suspend();
        if(commandsMounted){$('stop').disabled=true;$('updates-check').disabled=true;}
      }
      if(commandsMounted){for(const id of ['stop','updates-check','support-report-open'])$(id).hidden=confirmedKind!=='windows';}
      if(help.details.contains(document.activeElement)&&!document.activeElement.checkVisibility())help.details.querySelector('summary').focus();
    });
    window.addEventListener('pageshow',event=>{if(event.persisted)readEnvironment(true);});
    // One View controller and one persisted preference structure, not a second menu.
    let viewAdopted=false;
    function adoptView(){
      if(viewAdopted)return;
      const existing=$('workspace-view-menu');if(!existing)return;
      viewAdopted=true;
      view.details.replaceWith(existing);existing.classList.add('desktop-menu');
      const workspace=$('workspace');
      const sync=()=>{existing.hidden=!workspace||workspace.hidden;if(existing.hidden)existing.open=false;};
      sync();
      if(workspace)new MutationObserver(sync).observe(workspace,{attributes:true,attributeFilter:['hidden']});
    }
    adoptView();document.addEventListener('workspace-view-ready',adoptView);
    function closeMenus(except){for(const item of bar.querySelectorAll('details'))if(item!==except)item.open=false;}
    bar.addEventListener('toggle',event=>{if(event.target.open)closeMenus(event.target);},true);
    bar.addEventListener('keydown',event=>{
      if(event.key==='Escape'){const active=event.target.closest('details');if(active){active.open=false;active.querySelector('summary').focus();event.preventDefault();}}
      if(['ArrowLeft','ArrowRight'].includes(event.key)&&event.target.tagName==='SUMMARY'){
        const entries=[...bar.querySelectorAll(':scope>details:not([hidden])>summary')],i=entries.indexOf(event.target),next=entries[(i+(event.key==='ArrowRight'?1:entries.length-1))%entries.length];
        closeMenus();next.focus();event.preventDefault();
      }
    });
    document.addEventListener('click',event=>{if(!bar.contains(event.target))closeMenus();});
    function restoreFocus(target){
      const menu=target?.closest('details');if(menu)menu.open=true;
      target?.focus();
    }
    async function mayLeave(target){
      try{
        const frame=$('report-editor');
        if(frame?.contentWindow?.notesEditorDirty?.()||window.notesEditorDirty?.()){
          const status=$('recording-status')||$('editor-status');
          feedback.textContent='Сохраните правки материала перед переходом.';
          if(status)status.textContent=feedback.textContent;
          restoreFocus(target);return false;
        }
        if(window.mayLeaveQuickReply&&!await window.mayLeaveQuickReply()){restoreFocus(target);return false;}
        if(window.fragmentNotes&&!await window.fragmentNotes.mayLeave())return false;
        return true;
      }catch(_error){
        feedback.textContent='Не удалось проверить несохранённые правки. Завершите редактирование и повторите.';
        restoreFocus(target);return false;
      }
    }
    // New menu links and shared navigation retain the existing dirty owners.
    let navigating=false;
    window.desktopOpenRecording=async job=>{
      if(navigating||!(/^[0-9a-f]{32}$/).test(job))return;
      navigating=true;
      try{
        if((await readEnvironment()).kind!=='windows'||!await mayLeave())return;
        closeMenus();location.assign('/create?job='+job);
      }finally{navigating=false;}
    };
    const notifyCompletion=$('notify-completion');
    if(notifyCompletion){
      const notice=$('notify-completion-status');
      let saved=true,saving=false;
      shellEnvironment.subscribe(({kind,health})=>{
        if(saving)return;
        saved=health?.notify_completion!==false;
        notifyCompletion.checked=saved;
        notifyCompletion.disabled=kind!=='windows';
      });
      notifyCompletion.onchange=async()=>{
        if(saving||environment.kind!=='windows')return;
        saving=true;notifyCompletion.disabled=true;notice.hidden=true;
        try{
          const response=await fetch('/api/native/notification-settings',{method:'POST',headers:{
            'Content-Type':'application/json','X-App-Instance':environment.health.instance
          },body:JSON.stringify({notify_completion:notifyCompletion.checked})});
          if(!response.ok)throw Error('save failed');
          saved=(await response.json()).notify_completion;
        }catch(_error){notice.textContent='Не удалось сохранить настройку. Попробуйте ещё раз.';notice.hidden=false;}
        finally{saving=false;notifyCompletion.checked=saved;notifyCompletion.disabled=environment.kind!=='windows';}
      };
    }
    async function navigateFromShell(event){
      const a=event.target.closest('[data-desktop-navigation]');
      if(!a||event.button||event.ctrlKey||event.metaKey||event.shiftKey||event.altKey)return;
      event.preventDefault();event.stopImmediatePropagation();
      if(navigating)return;
      navigating=true;
      try{
        if(environment.kind==='pending')await readEnvironment();
        if(a.hidden||a.disabled||!await mayLeave(a))return;
        // Global destinations are canonical and never inherit the previous job.
        feedback.textContent='';window.dispatchEvent(new CustomEvent('desktop-navigation',{detail:{command:a.dataset.desktopCommand}}));
        closeMenus();location.assign(a.dataset.href||a.href);
      }finally{navigating=false;}
    }
    document.addEventListener('click',navigateFromShell,true);
    // Simple in-page destinations (hash views) declared on buttons.
    document.addEventListener('click',event=>{
      const target=event.target.closest('button[data-route]:not([data-desktop-navigation])');
      if(target&&!target.disabled){closeMenus();location.assign(target.dataset.route);}
    });
    if($('new-record-open')){
      const button=$('new-record-open');button.dataset.desktopCommand='new';button.dataset.desktopNavigation='';
      if(button.tagName==='A')button.href=route('new')||'/create';else button.dataset.href=route('new')||'/create';
    }
    if(!localNavigation){
      navigation.classList.add('desktop-navigation');
      for(const a of navigation.querySelectorAll('a'))a.classList.add('desktop-nav-item');
    }
    const sourceHeading=document.querySelector('.studio-header h1');
    if(sourceHeading&&!new URLSearchParams(location.search).has('job')&&!new URLSearchParams(location.search).has('folder'))sourceHeading.textContent='Новая запись';
    for(const tab of document.querySelectorAll('.stage-tabs [data-stage]'))tab.addEventListener('click',()=>{
      if(tab.dataset.stage==='notes')window.workspaceView?.setPanel('notes',true);
      if(tab.dataset.stage==='speech')window.workspaceView?.setPanel('transcript',true);
    });
    // A local settings index opens existing disclosures without introducing routes/state.
    const wizard=$('setup-wizard');
    if(wizard){
      const card=wizard.querySelector(':scope>section'),preparation=$('desktop-preparation');
      preparation.hidden=false;preparation.open=true;
      const preserve=new Set([preparation,card.querySelector('h2'),$('ai-summary'),$('preparation-status'),card.querySelector('[data-route="#diagnostics"]')]);
      for(const node of [...card.children])if(!preserve.has(node))preparation.append(node);
      card.querySelector('h2').textContent='Функции и подготовка';
      card.append(preparation);card.insertBefore($('prepare-selected-stop'),preparation);
      card.insertBefore($('ai-summary'),card.querySelector('h2').nextSibling);
      preparation.open=$('setup-callout').dataset.complete!=='true';
      // Every settings section is one tab: preparation first, then the existing disclosures.
      const panels=[card,...wizard.querySelectorAll(':scope>details')];
      const index=document.createElement('nav');index.className='desktop-settings-index vd-tabs';index.id='desktop-settings-index';index.setAttribute('role','tablist');index.setAttribute('aria-label','Разделы настроек');index.setAttribute('aria-orientation','vertical');
      const tabs=[];
      for(const [i,panel] of panels.entries()){
        if(!panel.id)panel.id='desktop-settings-'+i;
        const label=(panel.querySelector(':scope>summary')||panel.querySelector(':scope>h2'))?.textContent.trim()||'Настройки';
        const button=document.createElement('button');button.type='button';button.id=panel.id+'-tab';
        button.setAttribute('role','tab');button.setAttribute('aria-controls',panel.id);
        button.textContent=label;button.tabIndex=-1;
        button.dataset.settingsTab=panel.id;
        index.append(button);tabs.push(button);
        panel.setAttribute('role','tabpanel');panel.setAttribute('aria-labelledby',button.id);
        // The tab names the section; a disclosure summary would only collapse the open panel.
        const summary=panel.querySelector(':scope>summary');
        if(summary){summary.hidden=true;const title=document.createElement('h2');title.className='settings-panel-title';title.textContent=label;summary.after(title);}
      }
      wizard.prepend(index);
      // One section at a time: the tab owns the panel, the panel keeps its own ids.
      let active=-1;
      function activate(next,focus=false){
        if(next<0||next>=panels.length)return;
        active=next;
        panels.forEach((panel,i)=>{
          const selected=i===active;
          tabs[i].setAttribute('aria-selected',String(selected));
          tabs[i].tabIndex=selected?0:-1;
          panel.hidden=!selected;
          if(selected&&panel.tagName==='DETAILS')panel.open=true;
        });
        if(focus)tabs[active].focus();
      }
      tabs.forEach((tab,i)=>tab.addEventListener('click',()=>activate(i)));
      index.addEventListener('keydown',event=>{
        const current=tabs.indexOf(document.activeElement);
        if(current<0)return;
        let next=current;
        if(['ArrowDown','ArrowRight'].includes(event.key))next=(current+1)%tabs.length;
        else if(['ArrowUp','ArrowLeft'].includes(event.key))next=(current+tabs.length-1)%tabs.length;
        else if(event.key==='Home')next=0;
        else if(event.key==='End')next=tabs.length-1;
        else return;
        event.preventDefault();
        activate(next,true);
      });
      activate(0);
      // Preparation progress stays visible on its own tab instead of a card above the strip.
      const status=$('preparation-status'),stop=$('prepare-selected-stop');
      if(status&&tabs[0]){
        const badge=document.createElement('span');badge.className='vd-status';badge.hidden=true;
        tabs[0].append(badge);
        const update=()=>{
          const failed=status.dataset.tone==='danger';
          const running=!!stop&&!stop.hidden;
          badge.hidden=!(failed||running);
          badge.textContent=failed?'ошибка':'подготовка';
          badge.dataset.tone=failed?'danger':'info';
          tabs[0].title=(failed||running)?status.textContent.trim():'';
        };
        const observer=new MutationObserver(update);
        observer.observe(status,{childList:true,characterData:true,subtree:true,attributes:true});
        if(stop)observer.observe(stop,{attributes:true,attributeFilter:['hidden']});
        update();
      }
      // A field of a hidden panel becomes visible before it takes the focus.
      window.desktopSettingsShow=target=>{
        if(!target)return false;
        const panel=panels.find(item=>item.contains(target));
        if(!panel)return false;
        activate(panels.indexOf(panel));
        const details=target.closest('details');
        if(details)details.open=true;
        return true;
      };
    }
    const feed=$('speech-feed');
    if(feed){
      const exports=document.querySelector('.transcript-export-tools');
      if(exports){
        const message=document.createElement('span');message.className='vd-help';message.setAttribute('role','status');
        const copy=command(exports,'Копировать текст',async()=>{
          if(window.speechReplyEditing?.()){message.textContent='Сначала завершите правку реплики.';return;}
          const text=[...feed.querySelectorAll('.utterance .subtitle-original')].map(node=>node.textContent.trim()).filter(Boolean).join('\n\n');
          if(!text){message.textContent='В выбранной версии пока нет текста.';return;}
          try{await navigator.clipboard.writeText(text);message.textContent='Расшифровка скопирована.';}
          catch(_error){message.textContent='Буфер обмена недоступен. Выделите текст или скачайте TXT.';}
        });copy.id='desktop-copy-transcript';copy.className='';(exports.closest('.vd-menu')||exports).after(message);
        // The same server text as «Скачать для ИИ (.md)»: header, explanation and compact paragraphs of the selected version.
        const copyAi=command(exports,'Скопировать для ИИ',async()=>{
          if(window.speechReplyEditing?.()){message.textContent='Сначала завершите правку реплики.';return;}
          const link=$('download-ai');
          if(!link||link.hidden){message.textContent='В выбранной версии пока нет текста.';return;}
          let text;
          try{
            const url=new URL(link.href);url.searchParams.delete('download');
            const response=await fetch(url,{cache:'no-store'});
            if(!response.ok)throw new Error(String(response.status));
            text=await response.text();
          }catch(_error){message.textContent='Не удалось подготовить текст для ИИ.';return;}
          try{await navigator.clipboard.writeText(text);message.textContent='Текст для ИИ скопирован.';}
          catch(_error){message.textContent='Буфер обмена недоступен. Скачайте «Для ИИ (.md)».';}
        });copyAi.id='desktop-copy-ai';copyAi.className='';
      }
      // Size the existing scroller, never replace its contents or reset scroll position.
      const fit=()=>{
        if(!feed.checkVisibility())return;
        const top=feed.getBoundingClientRect().top+window.scrollY;
        const value=Math.max(240,window.innerHeight-top-24)+'px';
        if(feed.style.getPropertyValue('--desktop-feed-height')!==value)feed.style.setProperty('--desktop-feed-height',value);
      };
      // Resizing the feed can resize the observed workspace. Write on the next
      // frame, outside ResizeObserver delivery, and coalesce repeated snapshots.
      let fitFrame=null;
      const scheduleFit=()=>{if(fitFrame===null)fitFrame=requestAnimationFrame(()=>{fitFrame=null;fit();});};
      const observer=new ResizeObserver(scheduleFit);
      for(const node of [$('workspace'),feed.closest('section')?.querySelector('.subtitle-tools')])if(node)observer.observe(node);
      window.addEventListener('resize',scheduleFit);document.addEventListener('recording-snapshot',scheduleFit);scheduleFit();
      // The other record tabs reach the bottom of the window too, like the transcript: only a minimum height,
      // so longer content still grows and scrolls with the page.
      const fillPanels=()=>{
        for(const id of ['report-editor-card','source-details','recording-processing-tab']){
          const panel=$(id);if(!panel)continue;
          if(!panel.checkVisibility()){panel.style.removeProperty('--desktop-panel-fill');continue;}
          const top=panel.getBoundingClientRect().top+window.scrollY,value=Math.max(240,window.innerHeight-top-24)+'px';
          if(panel.style.getPropertyValue('--desktop-panel-fill')!==value)panel.style.setProperty('--desktop-panel-fill',value);
        }
      };
      let fillFrame=null;
      const scheduleFill=()=>{if(fillFrame===null)fillFrame=requestAnimationFrame(()=>{fillFrame=null;fillPanels();});};
      new MutationObserver(scheduleFill).observe(document.documentElement,{attributes:true,attributeFilter:['data-workspace-tab','data-workspace-layout','data-view-video']});
      const fillObserver=new ResizeObserver(scheduleFill);for(const node of [$('workspace'),document.querySelector('#shared-player')])if(node)fillObserver.observe(node);
      window.addEventListener('resize',scheduleFill);document.addEventListener('recording-snapshot',scheduleFill);scheduleFill();
    }
    document.dispatchEvent(new Event('desktop-shell-ready'));
  }
  if(document.readyState==='loading')document.addEventListener('DOMContentLoaded',start);else start();
})();
