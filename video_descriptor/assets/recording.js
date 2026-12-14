/* One recording, one media element; results remain immutable selectable versions. */
(() => {
  const $ = id => document.getElementById(id), player=$('process-video'), layout=document.querySelector('.studio-layout');
  const speech=$('stage-speech'), notes=$('stage-notes'), left=document.createElement('div');
  left.className='recording-left'; layout.prepend(left); left.append($('shared-player'));
  $('record-versions').hidden=true;
  // Dropdown on <details>: existing controls move in with their ids and handlers.
  // Choosing an item closes the menu and leaves focus on its trigger for dialogs.
  function menu(className,trigger,label){
    const details=document.createElement('details'),summary=document.createElement('summary'),list=document.createElement('div');
    details.className='vd-menu '+className;summary.className='vd-button vd-button--quiet vd-button--compact';summary.innerHTML=trigger;
    if(label){summary.setAttribute('aria-label',label);summary.title=label;}
    list.className='vd-menu-list';details.append(summary,list);
    list.addEventListener('click',event=>{if(event.target.closest('a,button')){details.open=false;summary.focus();}},true);
    return {details,list};
  }
  document.addEventListener('click',event=>{for(const open of document.querySelectorAll('details.vd-menu[open]'))if(!open.contains(event.target))open.open=false;});
  document.addEventListener('keydown',event=>{if(event.key!=='Escape')return;const open=event.target.closest?.('details.vd-menu[open]');if(open){open.open=false;open.querySelector('summary').focus();}});
  const more='<svg viewBox="0 0 24 24" aria-hidden="true"><circle cx="5" cy="12" r="1.6"/><circle cx="12" cy="12" r="1.6"/><circle cx="19" cy="12" r="1.6"/></svg>';
  const versionMenu=menu('version-menu',more,'Действия с версией расшифровки');
  $('delete-version').className='vd-menu-danger';$('delete-version').textContent='Удалить версию…';
  versionMenu.list.append($('delete-version'));$('record-menu').append(versionMenu.details);
  const notesMenu$=menu('version-menu',more,'Действия с версией материала');
  $('delete-notes').className='vd-menu-danger';$('delete-notes').before(notesMenu$.details);notesMenu$.list.append($('delete-notes'));
  const exportTools=document.querySelector('.transcript-export-tools');
  if(exportTools){
    const exportMenu=menu('export-menu','Экспорт');
    exportTools.before(exportMenu.details);exportMenu.details.append(exportTools);exportMenu.list.remove();
    exportTools.classList.add('vd-menu-list');
    for(const link of exportTools.querySelectorAll('a'))link.className='';
    exportTools.addEventListener('click',event=>{if(event.target.closest('a,button')){exportMenu.details.open=false;exportMenu.details.querySelector('summary').focus();}},true);
  }
  // The reply count joins the transcript toolbar instead of taking its own row.
  document.querySelector('#stage-speech .subtitle-tools')?.append($('speech-count'));
  const speechHeading=document.createElement('div');speechHeading.className='recording-speech-heading';
  const label=document.createElement('label'); label.textContent='Версия расшифровки';
  const speechVersion=document.createElement('div');speechVersion.className='recording-version vd-control-group';
  const speechSelect=document.createElement('select');speechSelect.id='recording-speech';speechSelect.className='vd-select';label.append(speechSelect);speechVersion.append(label,$('record-menu'));speechHeading.append(speechVersion);speech.prepend(speechHeading);
  const actions=document.createElement('div');actions.className='recording-actions';
  actions.innerHTML='<button class="vd-button vd-button--secondary vd-button--compact" id="recording-diarize" type="button" hidden>Разделить по участникам</button><button class="vd-button vd-button--secondary vd-button--compact" id="recording-translate" type="button" hidden>Перевести на русский</button><button class="vd-button vd-button--secondary vd-button--compact" id="recording-stop" type="button" hidden>Остановить обработку</button>';
  speechHeading.append(actions);
  const translationPanel=$('translation-settings-panel');
  translationPanel.insertBefore($('recording-translate'),$('translation-settings-form'));
  const transcriptSection=$('speech-feed').closest('section');
  const coverageNotice=document.createElement('p');coverageNotice.id='source-coverage-notice';coverageNotice.className='feedback';coverageNotice.setAttribute('role','status');coverageNotice.hidden=true;speech.insertBefore(coverageNotice,transcriptSection);
  const transcriptDisclosure=document.createElement('details');transcriptDisclosure.id='transcript-disclosure';transcriptDisclosure.open=true;
  const transcriptSummary=document.createElement('summary');transcriptSummary.textContent='Текст расшифровки';
  transcriptDisclosure.append(transcriptSummary);
  while(transcriptSection.firstChild)transcriptDisclosure.append(transcriptSection.firstChild);
  transcriptSection.append(transcriptDisclosure);
  const notice=document.createElement('p');notice.id='recording-status';notice.className='hint';notice.setAttribute('role','status');speechHeading.append(notice);
  const actionNotice=document.createElement('p');actionNotice.id='recording-action-status';actionNotice.className='feedback';actionNotice.setAttribute('role','status');actionNotice.setAttribute('aria-live','polite');speechHeading.append(actionNotice);
  let actionPending=false;
  const newNotes=$('notes-settings').closest('section');newNotes.id='recording-notes-settings';
  if(location.search.includes('folder=')||location.search.includes('job='))newNotes.hidden=true;
  const notesMenu=document.createElement('div');notesMenu.className='vd-actions';$('material-panel').append(notesMenu);
  notesMenu.id='recording-notes-actions';
  const originalResponse=document.createElement('button');originalResponse.id='recording-original-response';originalResponse.type='button';originalResponse.textContent='Оригинальный ответ модели';originalResponse.disabled=true;originalResponse.setAttribute('aria-controls','report-editor');
  // «Действия с версией материала» (⋯) holds it next to deletion, per the notes contract; the row below stays empty.
  notesMenu$.list.prepend(originalResponse);notesMenu.hidden=true;
  originalResponse.onclick=()=>{
    const frame=$('report-editor'),button=frame.contentDocument?.querySelector('[data-notes-view="model"]');
    if(!button)return;
    button.click();frame.scrollIntoView({block:'start'});
    frame.contentDocument.querySelector('[data-notes-view="read"]')?.focus();
  };
  const originalReports=$('notes-variant-label');originalReports.hidden=true;
  // Hidden compatibility container for retired translation-only details, not another disclosure.
  const detail=document.createElement('div');detail.id='recording-processing';detail.hidden=true;
  const workspace=$('workspace');
  // Version controls belong to the transcript; shared guards and stop span tabs.
  workspace.append(notice,$('recording-stop'));
  const speechSettings=$('speech-settings').closest('section');speechSettings.id='recording-speech-settings';
  const translationSection=translationPanel.closest('section');translationSection.id='recording-translation-panel';layout.append(translationSection);
  const fileDetails=document.createElement('div');fileDetails.id='recording-details';fileDetails.setAttribute('role','region');fileDetails.setAttribute('aria-labelledby','workspace-tab-details');
  $('source-details').open=true;fileDetails.append($('source-details'));document.querySelector('.stage-content').append(fileDetails);
  const processingPanel=document.createElement('div');processingPanel.id='recording-processing-tab';processingPanel.setAttribute('role','region');processingPanel.setAttribute('aria-labelledby','workspace-tab-processing');processingPanel.tabIndex=-1;
  const processingEmpty=document.createElement('p');processingEmpty.className='hint processing-empty';processingEmpty.textContent='Для этой версии пока нет подробных данных обработки.';processingEmpty.tabIndex=-1;
  processingPanel.append(processingEmpty,$('diagnostics'),detail);document.querySelector('.stage-content').append(processingPanel);
  workspace.append($('errors-card'));
  speechHeading.after($('speaker-notice'));
  const jobError=document.createElement('p');jobError.id='recording-job-error';jobError.className='feedback vd-error';jobError.setAttribute('role','alert');jobError.hidden=true;workspace.insertBefore(jobError,$('stage-progress'));
  const openLog=document.createElement('button');openLog.id='recording-open-log';openLog.type='button';openLog.className='vd-button vd-button--secondary';openLog.textContent='Открыть журнал';openLog.hidden=true;jobError.after(openLog);
  openLog.onclick=()=>{$('workspace-tab-processing').click();const log=$('processing-log');if($('diagnostics').hidden||log.hidden){const target=processingEmpty.hidden?processingPanel:processingEmpty;target.focus();target.scrollIntoView({block:'center'});}else{log.open=true;log.querySelector('summary').focus();log.scrollIntoView({block:'center'});}};
  function updateLogAction(value){
    openLog.hidden=value?.status!=='error';
  }
  document.addEventListener('recording-job-status',event=>updateLogAction(event.detail));
  const retryJob=document.createElement('button');retryJob.id='recording-retry';retryJob.type='button';retryJob.className='vd-button';retryJob.textContent='Продолжить с сохранёнными ответами';retryJob.hidden=true;workspace.insertBefore(retryJob,$('stage-progress'));
  const repairNotes=document.createElement('button');repairNotes.type='button';repairNotes.className='vd-button';repairNotes.textContent='Исправить конспект вручную';repairNotes.hidden=true;workspace.insertBefore(repairNotes,$('stage-progress'));
  async function recoveryPost(value){
    const response=await fetch('/api/construction-recovery',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(value)}),data=await response.json();
    if(!response.ok)throw Error(data.error||'Не удалось сохранить конспект');return data;
  }
  repairNotes.onclick=async()=>{
    if(actionPending||!snapshot)return;
    if(window.speechReplyEditing?.()||$('report-editor').contentWindow?.notesEditorDirty?.()){jobError.textContent='Сначала сохраните или отмените текущие правки.';return;}
    const folder=snapshot.folder;repairNotes.disabled=true;
    try{
      const state=await recoveryPost({folder});if(snapshot?.folder!==folder)return;
      const dialog=document.createElement('dialog');dialog.className='vd-dialog construction-recovery';dialog.setAttribute('aria-labelledby','recovery-title');
      dialog.innerHTML='<form><h2 id="recovery-title">Проверить и исправить конспект</h2><p>Ответ модели сохранён. Проверка нужна для переходов от тем к видео: метки должны совпадать с началами реплик, а оглавление — идти по времени. Новый запрос к модели не нужен.</p><p data-summary role="status" aria-live="polite"></p><button class="vd-button" type="button" data-fix-all>Исправить все метки</button><ul class="recovery-issues" data-issues aria-label="Места, требующие исправления"></ul><label>Текст конспекта<textarea class="vd-textarea" rows="12" required aria-describedby="recovery-help"></textarea></label><p id="recovery-help" class="hint">«Исправить все метки» выбирает ближайшие подтверждённые начала реплик. Проверьте замены по смыслу, затем нажмите «Проверить всё».</p><details><summary>Выбрать другую реплику</summary><label>Подтверждённые начала реплик<select class="vd-select" data-anchors><option value="">Выберите реплику…</option></select></label><p class="hint">Сначала выделите только метку времени в тексте, затем выберите реплику.</p></details><p role="alert" data-error></p><div class="vd-actions"><button class="vd-button" type="button" data-check>Проверить всё</button><button class="vd-button vd-button--primary" type="submit">Сохранить и завершить конспект</button><button class="vd-button" type="button" data-cancel>Отмена</button></div></form>';
      const text=dialog.querySelector('textarea'),anchors=dialog.querySelector('[data-anchors]'),error=dialog.querySelector('[data-error]'),save=dialog.querySelector('[type=submit]'),check=dialog.querySelector('[data-check]'),summary=dialog.querySelector('[data-summary]'),issueList=dialog.querySelector('[data-issues]'),fixAll=dialog.querySelector('[data-fix-all]');text.value=state.text;
      const clock=t=>[Math.floor(t/3600),Math.floor(t/60)%60,t%60].map(x=>String(x).padStart(2,'0')).join(':');
      for(const anchor of state.anchors){const item=document.createElement('option');item.value=clock(anchor.time);item.textContent=item.value+' · '+anchor.text.slice(0,160);anchors.append(item);}
      let saving=false,saved=false,checking=false,checkedText=state.text,currentIssues=state.issues||[],manualChanged=false;
      const replacements=new Map();
      const dirty=()=>!saved&&text.value!==state.text;
      function jump(issue){
        text.focus();text.setSelectionRange(issue.start,issue.end);
        const measure=text.cloneNode();measure.className='recovery-measure';measure.removeAttribute('required');measure.removeAttribute('aria-describedby');measure.setAttribute('aria-hidden','true');measure.tabIndex=-1;measure.style.width=text.getBoundingClientRect().width+'px';measure.value=text.value.slice(0,issue.start);text.parentElement.append(measure);
        text.scrollTop=Math.max(0,measure.scrollHeight-text.clientHeight/3);measure.remove();
      }
      function changed(){
        error.textContent='';manualChanged=true;fixAll.disabled=true;
        summary.textContent='Текст изменён вручную. Список оставлен до общей проверки; нажмите «Проверить всё», когда закончите.';
        issueList.querySelectorAll('[data-candidate]').forEach(button=>{button.disabled=true;});
      }
      function position(issue){
        let shift=0;for(const [index,value] of replacements){const previous=currentIssues[index];if(previous.start<issue.start)shift+=value.length-(previous.end-previous.start);}
        const index=currentIssues.indexOf(issue),value=replacements.get(index);
        return {...issue,start:issue.start+shift,end:issue.start+shift+(value?.length??(issue.end-issue.start))};
      }
      function applyReplacements(){
        let value=checkedText;
        for(const [index,replacement] of [...replacements].sort((a,b)=>currentIssues[b[0]].start-currentIssues[a[0]].start)){
          const issue=currentIssues[index];value=value.slice(0,issue.start)+replacement+value.slice(issue.end);
        }
        text.value=value;error.textContent='';
        summary.textContent='Заменено меток: '+replacements.size+' из '+currentIssues.length+'. Список сохранён. Нажмите «Проверить всё» после завершения правок.';
        for(const [index,replacement] of replacements){const row=issueList.children[index];if(row)row.querySelector('[data-resolution]').textContent='Исправлено на '+replacement+' · ожидает проверки';}
      }
      text.oninput=changed;
      fixAll.onclick=()=>{
        if(saving||checking||manualChanged)return;
        currentIssues.forEach((issue,index)=>{if(issue.code==='unknown_time'&&issue.candidates.length&&!replacements.has(index))replacements.set(index,issue.candidates[0].time);});
        applyReplacements();
      };
      async function validateCurrent(){
        const input=text.value;checking=true;check.disabled=true;
        try{const result=await recoveryPost({folder,revision:state.revision,text:input,action:'validate'});
          if(text.value!==input){changed();return false;}
          checkedText=input;currentIssues=result.issues;manualChanged=false;replacements.clear();renderIssues();return result.valid;
        }finally{checking=false;check.disabled=saving;}
      }
      function renderIssues(){
        issueList.replaceChildren();summary.textContent=currentIssues.length?'Найдено мест для исправления: '+currentIssues.length+'. Исходный текст сохранён.':'Проверка пройдена. Можно сохранить и завершить конспект.';
        fixAll.disabled=!currentIssues.some(issue=>issue.code==='unknown_time'&&issue.candidates.length);
        for(const [index,issue] of currentIssues.entries()){
          const item=document.createElement('li'),title=document.createElement('strong'),description=document.createElement('p'),show=document.createElement('button');
          title.textContent=[issue.section,'строка '+issue.line,issue.value?'['+issue.value+']':''].filter(Boolean).join(' · ');description.textContent=issue.message;
          show.type='button';show.className='vd-button vd-button--quiet vd-button--compact';show.textContent='Показать в тексте';show.onclick=()=>{if(!manualChanged)jump(position(issue));else error.textContent='Позиции изменились после ручной правки. Нажмите «Проверить всё», чтобы обновить их.';};const resolution=document.createElement('p');resolution.className='hint';resolution.dataset.resolution='';item.append(title,description,show,resolution);
          for(const candidate of issue.candidates){
            const context=document.createElement('p'),replace=document.createElement('button');replace.className='vd-button vd-button--quiet vd-button--compact';context.className='hint';context.textContent=candidate.time+' · '+candidate.text.slice(0,240);
            replace.type='button';replace.textContent='Заменить на '+candidate.time;replace.dataset.candidate=candidate.time;
            replace.onclick=()=>{if(saving||checking||manualChanged)return;replacements.set(index,candidate.time);applyReplacements();jump(position(issue));};
            item.append(context,replace);
          }
          issueList.append(item);
        }
      }
      anchors.onchange=()=>{if(!anchors.value||saving)return;const selected=text.value.slice(text.selectionStart,text.selectionEnd);if(!/^\d{2,}:\d{2}:\d{2}$/.test(selected)){error.textContent='Выделите в тексте только метку ЧЧ:ММ:СС, которую нужно заменить.';anchors.value='';return;}text.setRangeText(anchors.value,text.selectionStart,text.selectionEnd,'select');text.focus();anchors.value='';changed();};
      check.onclick=async()=>{if(saving||checking)return;error.textContent='Проверяем…';try{await validateCurrent();error.textContent='';}catch(exc){error.textContent=exc.message;}};
      const close=async()=>{if(saving)return;if(!dirty()||await window.confirmDiscard('Исправленный конспект ещё не сохранён. Закрыть без сохранения?'))dialog.close();};
      dialog.oncancel=e=>{e.preventDefault();close();};dialog.querySelector('[data-cancel]').onclick=close;
      const unload=e=>{if(dirty()){e.preventDefault();e.returnValue='';}};window.addEventListener('beforeunload',unload);
      dialog.onclose=()=>{window.removeEventListener('beforeunload',unload);dialog.remove();repairNotes.focus();};
      dialog.querySelector('form').onsubmit=async e=>{
        e.preventDefault();if(saving||checking)return;saving=true;save.disabled=true;check.disabled=true;text.readOnly=true;anchors.disabled=true;error.textContent='Проверяем…';
        try{if(!await validateCurrent()){error.textContent='Остались ошибки. Исправьте отмеченные места; текст не сохранён.';if(currentIssues.length)jump(currentIssues[0]);return;}
          error.textContent='Сохраняем исправленный ответ и завершаем конспект…';
          const value=await recoveryPost({folder,revision:state.revision,text:text.value});saved=true;dialog.close();document.dispatchEvent(new CustomEvent('construction-started',{detail:value.job}));
        }catch(exc){error.textContent=exc.message;}
        finally{saving=false;save.disabled=false;check.disabled=false;text.readOnly=false;anchors.disabled=false;}
      };
      document.body.append(dialog);dialog.showModal();renderIssues();if(currentIssues.length)dialog.querySelector('[data-issues] button')?.focus();else text.focus();text.setSelectionRange(0,0);text.scrollTop=0;
    }catch(error){jobError.textContent=error.message;}finally{repairNotes.disabled=false;}
  };
  retryJob.onclick=async()=>{
    if(!job?.id||actionPending)return;
    if(window.speechReplyEditing?.()||$('report-editor').contentWindow?.notesEditorDirty?.()){jobError.textContent='Сначала сохраните или отмените текущие правки.';return;}
    actionPending=true;retryJob.disabled=true;retryJob.setAttribute('aria-busy','true');
    try{
      const response=await fetch('/api/retry?'+new URLSearchParams({id:job.id}),{method:'POST',headers:{'X-App-Instance':window.recordingUI.instance}}),value=await response.json();
      if(!response.ok)throw Error(value.error||'Не удалось продолжить обработку');
      document.dispatchEvent(new CustomEvent('construction-started',{detail:value}));
    }catch(error){jobError.textContent=error.message;}
    finally{actionPending=false;retryJob.disabled=false;retryJob.removeAttribute('aria-busy');paint();}
  };

  const diarizationProgress=document.createElement('div');diarizationProgress.id='diarization-progress';diarizationProgress.className='diarization-progress';diarizationProgress.hidden=true;
  diarizationProgress.innerHTML='<span class="diarization-ring" role="progressbar" aria-label="Разделение по участникам"><svg viewBox="0 0 32 32" aria-hidden="true"><circle class="diarization-ring-track" cx="16" cy="16" r="13"/><circle class="diarization-ring-value" cx="16" cy="16" r="13" pathLength="100"/></svg></span><div><p class="diarization-progress-label" role="status"></p><p class="diarization-progress-time"></p></div>';
  workspace.insertBefore(diarizationProgress,$('stage-progress'));
  function renderDiarizationProgress(){
    const value=snapshot?.diarization_progress,active=job?.task==='diarize'&&['queued','running'].includes(job.status);
    diarizationProgress.hidden=!active;
    $('stage-progress').hidden=active;
    if(!active)return;
    $('stage-label').textContent='Разделение по участникам';
    const queued=job.status==='queued',label=queued?'Участники: ожидаем запуска':value?.label||'Разделяем реплики по участникам',ring=diarizationProgress.querySelector('.diarization-ring');
    const measured=!queued&&Number.isFinite(value?.completed)&&Number.isFinite(value?.total)&&value.total>0&&value.completed>=0&&value.completed<=value.total;
    const percent=measured?Math.floor(value.completed/value.total*100):null;
    ring.classList.toggle('indeterminate',!measured);ring.setAttribute('aria-label',label);
    ring.setAttribute('aria-valuemin','0');ring.setAttribute('aria-valuemax','100');
    if(measured)ring.setAttribute('aria-valuenow',String(percent));else ring.removeAttribute('aria-valuenow');
    ring.setAttribute('aria-valuetext',measured?percent+'%':'Выполняется, процент недоступен');
    const arc=ring.querySelector('.diarization-ring-value');arc.setAttribute('stroke-dasharray',measured?'100':'24 76');arc.setAttribute('stroke-dashoffset',measured?String(100-percent):'0');
    const title=diarizationProgress.querySelector('.diarization-progress-label'),message=label+(measured?' · '+percent+'%':'');
    if(title.textContent!==message)title.textContent=message;
    const now=Date.now()/1000,elapsed=Number.isFinite(value?.stage_started_at)?Math.max(0,Math.floor(now-value.stage_started_at)):null;
    const age=Number.isFinite(value?.updated_at)?Math.max(0,Math.floor(now-value.updated_at)):null;
    diarizationProgress.querySelector('.diarization-progress-time').textContent=[measured?value.completed+' из '+value.total:null,elapsed!==null?'На этапе: '+Math.floor(elapsed/60)+':'+String(elapsed%60).padStart(2,'0'):null,age>=60?'Новых данных от модели нет '+age+' с':null].filter(Boolean).join(' · ');
  }
  setInterval(renderDiarizationProgress,1000);
  const requestRow=document.createElement('div');requestRow.className='recording-request-bar';workspace.insertBefore(requestRow,$('stage-progress'));
  const requestState=document.createElement('div');requestState.className='recording-request-state';requestState.hidden=true;
  const requestStatus=document.createElement('span');requestStatus.id='recording-request-status';requestStatus.className='hint';requestStatus.setAttribute('role','status');
  const requestActions=document.createElement('div');requestActions.className='recording-request-actions vd-actions';
  const retryClock=document.createElement('span');retryClock.className='diarization-ring';retryClock.hidden=true;retryClock.setAttribute('role','timer');
  retryClock.innerHTML='<svg viewBox="0 0 32 32" aria-hidden="true"><circle class="diarization-ring-track" cx="16" cy="16" r="13"/><circle class="diarization-ring-value" cx="16" cy="16" r="13" pathLength="100" stroke-dasharray="100"/><text x="16" y="16" text-anchor="middle" dominant-baseline="central" fill="currentColor" transform="rotate(90 16 16)"></text></svg>';
  const retryNumber=retryClock.querySelector('text'),retryArc=retryClock.querySelector('.diarization-ring-value');
  const geminiTools=document.createElement('div');geminiTools.className='recording-gemini-controls vd-actions';geminiTools.hidden=true;
  geminiTools.setAttribute('role','group');geminiTools.setAttribute('aria-label','Настройки текущего запроса Gemini');
  geminiTools.innerHTML='<label class="recording-gemini-repeat"><input id="gemini-run-repeat" name="gemini-run-repeat" type="checkbox" class="vd-check"> Повторять 503 до остановки</label><div class="recording-gemini-model"><label for="gemini-run-model">Следующая модель</label><select id="gemini-run-model" name="gemini-run-model" class="vd-select vd-select--compact" aria-describedby="gemini-run-feedback"></select></div>';
  const geminiFeedback=document.createElement('div');geminiFeedback.id='gemini-run-feedback';geminiFeedback.className='recording-request-feedback hint';geminiFeedback.setAttribute('role','status');geminiFeedback.hidden=true;
  requestState.append(retryClock,requestStatus);
  requestActions.append(geminiTools,$('recording-stop'));
  requestRow.append(requestState,requestActions,geminiFeedback);
  for(const id of ['translation-summary','translation-blocks-panel'])detail.append($(id));
  let snapshot=null, job=null, data=null, loading=false, requested=false,epoch=0;
  const geminiRepeat=$('gemini-run-repeat'),geminiModel=$('gemini-run-model');
  function showGeminiFeedback(message){geminiFeedback.textContent=message;geminiFeedback.hidden=!message;}
  let geminiRunKey='',geminiModels=[],geminiLoading=false,geminiSaving=false,geminiInventoryError='';
  function currentGemini(){return window.recordingUI.native?snapshot?.gemini_run:null;}
  function renderGeminiRetry(){
    const wait=currentGemini()&&snapshot.status?.gemini_retry_wait;
    const left=Number.isFinite(wait?.until)&&Number.isFinite(wait?.seconds)&&wait.seconds>0
      ?Math.min(wait.seconds,Math.ceil(wait.until-Date.now()/1000)):0;
    retryClock.hidden=left<=0;
    requestState.classList.toggle('is-retry-wait',left>0);
    if(retryClock.hidden)return;
    const arc=String(100*(1-left/wait.seconds));
    if(retryNumber.textContent===String(left)&&retryArc.getAttribute('stroke-dashoffset')===arc)return;
    retryNumber.textContent=String(left);
    retryClock.setAttribute('aria-label',`До следующей попытки Gemini: ${left} сек.`);
    retryClock.title=`До следующей попытки: ${left} сек.`;
    retryArc.setAttribute('stroke-dashoffset',arc);
  }
  setInterval(renderGeminiRetry,1000);
  async function loadGeminiModels(key){
    if(geminiLoading)return;
    geminiLoading=true;
    if(geminiFeedback.textContent===geminiInventoryError)showGeminiFeedback('');
    geminiInventoryError='';paintGemini();
    try{
      const response=await fetch('/api/gemini-models',{cache:'no-store'}),rows=await response.json();
      if(!response.ok)throw Error(rows.error);
      if(geminiRunKey===key)geminiModels=rows.map(row=>row.id);
    }catch(error){if(geminiRunKey===key)geminiInventoryError='Список моделей недоступен. Повторите, открыв поле снова.';}
    finally{if(geminiRunKey===key){geminiLoading=false;paintGemini();}}
  }
  function paintGemini(){
    const run=currentGemini(),key=run?`${run.id}:${run.started}`:'';
    geminiTools.hidden=!run;
    renderGeminiRetry();
    if(key!==geminiRunKey){
      geminiRunKey=key;geminiModels=[];geminiLoading=false;geminiSaving=false;geminiInventoryError='';showGeminiFeedback('');
      if(run)void loadGeminiModels(key);
    }
    if(!run)return;
    const ids=['',...new Set([...geminiModels,...(run.model?[run.model]:[])])];
    if(JSON.stringify(Array.from(geminiModel.options,o=>o.value))!==JSON.stringify(ids)){
      geminiModel.replaceChildren(...ids.map(id=>new Option(id||'Исходная модель задания',id)));
    }
    if(!geminiSaving){geminiRepeat.checked=run.repeat;geminiModel.value=run.model;}
    geminiRepeat.disabled=geminiSaving;
    geminiModel.disabled=geminiSaving||geminiLoading;
    geminiModel.title=geminiInventoryError||'Выбор не прерывает уже отправленный запрос';
    if(geminiInventoryError&&!geminiFeedback.textContent)showGeminiFeedback(geminiInventoryError);
  }
  async function saveGeminiRun(){
    const run=currentGemini(),key=geminiRunKey;
    if(!run||geminiSaving)return;
    geminiSaving=true;showGeminiFeedback('');paintGemini();
    try{
      const response=await fetch('/api/native/gemini-run',{method:'POST',headers:{'Content-Type':'application/json','X-App-Instance':window.recordingUI.instance},
        body:JSON.stringify({folder:snapshot.folder,id:run.id,started:run.started,model:geminiModel.value,repeat:geminiRepeat.checked})});
      const value=await response.json();if(!response.ok)throw Error(value.error);
      if(geminiRunKey===key&&currentGemini())snapshot.gemini_run=value;
    }catch(error){if(geminiRunKey===key)showGeminiFeedback(error.message);}
    finally{if(geminiRunKey===key){geminiSaving=false;paintGemini();}}
  }
  geminiModel.addEventListener('focus',()=>{if(geminiInventoryError)void loadGeminiModels(geminiRunKey);});
  geminiModel.addEventListener('change',saveGeminiRun);geminiRepeat.addEventListener('change',saveGeminiRun);
  function initialMaterialKind(){
    const kind=new URLSearchParams(location.search).get('material');
    if(['notes','article'].includes(kind))return kind;
    return 'notes';
  }
  let selectedReports={notes:null,article:null}, activeReportKind=initialMaterialKind(), recordingSource=null;
  function paintMaterialTabs(){
    for(const kind of ['notes','article']){
      const active=kind===activeReportKind,tab=$('material-tab-'+kind);
      tab.setAttribute('aria-selected',String(active));tab.tabIndex=active?0:-1;
      $('material-'+kind+'-controls').hidden=!active;
    }
    $('material-panel').setAttribute('aria-labelledby','material-tab-'+activeReportKind);
    const versionRow=$('material-'+activeReportKind+'-controls').querySelector('.recording-version');
    const deleteNotes=$('delete-notes').closest('.vd-menu')||$('delete-notes');
    if(deleteNotes.parentElement!==versionRow)versionRow.append(deleteNotes);
    $('article-status').hidden=activeReportKind!=='article';
    window.workspaceView?.refresh();
  }
  function selectMaterial(kind,updateUrl=true){
    if(kind===activeReportKind){
      if(updateUrl){const params=new URLSearchParams(location.search);params.set('material',kind);
        history.replaceState(history.state,'','/create?'+params+location.hash);document.dispatchEvent(new Event('workspace-route-written'));}return true;
    }
    if($('report-editor').contentWindow?.notesEditorDirty?.()){
      notice.textContent='Сохраните правки перед переходом на другую вкладку.';
      const materialTab=$('material-tab-'+activeReportKind),workspaceTab=$('workspace-tab-'+document.documentElement.dataset.workspaceTab);
      (materialTab.checkVisibility()?materialTab:workspaceTab)?.focus();return false;
    }
    activeReportKind=kind;newNotes.hidden=true;
    if(updateUrl){const params=new URLSearchParams(location.search);params.set('material',kind);params.delete('report');
      history.replaceState(history.state,'','/create?'+params+location.hash);document.dispatchEvent(new Event('workspace-route-written'));}
    notice.textContent='';paintMaterialTabs();paint();return true;
  }
  for(const kind of ['notes','article']){
    const tab=$('material-tab-'+kind);tab.onclick=()=>selectMaterial(kind);
    tab.onkeydown=event=>{
      const available=['notes','article'];
      const next=event.key==='Home'?available[0]:event.key==='End'?available.at(-1):['ArrowLeft','ArrowRight'].includes(event.key)?available[(available.indexOf(kind)+1)%available.length]:null;
      if(!next)return;event.preventDefault();if(selectMaterial(next))$('material-tab-'+next).focus();
    };
  }
  paintMaterialTabs();
  let paused=false, currentTimeKey='', libraryKey='', statusKey='';
  const link=$('playback-link'),resume=$('resume-playback-link');
  $('expand-player').onclick=()=>window.workspaceView.setLayout(document.documentElement.dataset.workspaceLayout==='stacked'?'side':'stacked');
  // «Вернуться к текущему моменту»: only while playing, after following was paused by hand, and only while the
  // current reply is out of view. Scrolling the list back to it hides the button and resumes following.
  let currentIndex=-1;
  function currentReplyVisible(){
    const feed=$('speech-feed'),row=feed.querySelector('[data-speech-index="'+currentIndex+'"]');
    if(!row||!feed.checkVisibility())return null;
    const a=feed.getBoundingClientRect(),b=row.getBoundingClientRect();
    return b.bottom>a.top+8&&b.top<a.bottom-8;
  }
  function updateResume(){
    resume.hidden=!paused||currentReplyVisible()===true||player.paused||player.ended;
  }
  function pauseLink(){if(link.checked){paused=true;updateResume();}}
  $('speech-feed').addEventListener('wheel',pauseLink,{passive:true});
  $('speech-feed').addEventListener('touchmove',pauseLink,{passive:true});
  // Dragging the scrollbar is a manual scroll too; the scroll event alone cannot tell it from following.
  $('speech-feed').addEventListener('pointerdown',event=>{const feed=$('speech-feed');if(event.target===feed&&event.offsetX>feed.clientWidth)pauseLink();});
  $('speech-feed').addEventListener('scroll',()=>{if(paused&&currentReplyVisible()===true)paused=false;updateResume();},{passive:true});
  for(const type of ['play','pause','ended'])player.addEventListener(type,updateResume);
  $('speech-feed').addEventListener('keydown',event=>{if(['PageDown','PageUp','ArrowDown','ArrowUp','Home','End',' '].includes(event.key))pauseLink();});
  link.onchange=()=>{paused=false;resume.hidden=true;try{localStorage.setItem('vd-recording-link',String(link.checked));}catch(_error){}currentTimeKey='';sync(true);};
  try{if(localStorage.getItem('vd-recording-link')==='false')link.checked=false;}catch(_error){}
  resume.onclick=()=>{paused=false;resume.hidden=true;currentTimeKey='';sync(true);};
  function scrollInside(container,node){const a=container.getBoundingClientRect(),b=node.getBoundingClientRect();container.scrollTop+=b.top-a.top-24;}
  let searchAnchor=null;
  function replyAt(time){return snapshot?snapshot.speech.findIndex((row,i)=>row.start<=time&&(row.end>=time||row.end<0&&(snapshot.speech[i+1]?.start??Infinity)>time)):-1;}
  // Between replies the playhead belongs to the reply that started last.
  function replyIndexAt(time){
    const index=replyAt(time);if(index>=0||!snapshot)return index;
    let last=-1;snapshot.speech.forEach((row,i)=>{if(row.start>=0&&row.start<=time&&(last<0||row.start>=snapshot.speech[last].start))last=i;});
    return last;
  }
  function sync(force=false){
    if(!snapshot)return;
    const time=player.currentTime;
    const anchorIndex=searchAnchor?.folder===snapshot.folder&&Math.abs(searchAnchor.time-time)<0.001
      ?snapshot.speech.findIndex(row=>row.id===searchAnchor.reply&&row.start===searchAnchor.time):-1;
    const index=anchorIndex>=0?anchorIndex:replyAt(time);
    const frame=$('report-editor'),doc=frame.contentDocument;
    let target=null;
    if(doc){for(const heading of doc.querySelectorAll('#personal-preview [data-note-time]')){if(Number(heading.dataset.noteTime)<=time&&(!target||Number(heading.dataset.noteTime)>=Number(target.dataset.noteTime)))target=heading;}}
    const key=index+'|'+target?.id+'|'+doc?.URL;
    currentIndex=index;
    if(!force&&key===currentTimeKey)return;currentTimeKey=key;
    // Unresolved intervals are interleaved, so replies are located by their own index.
    for(const row of $('speech-feed').querySelectorAll('[data-speech-index]'))row.classList.toggle('active',Number(row.dataset.speechIndex)===index);
    doc?.querySelectorAll('.current-note').forEach(node=>node.classList.remove('current-note'));
    target?.classList.add('current-note');
    updateResume();
    if(!link.checked||paused)return;
    const row=$('speech-feed').querySelector('[data-speech-index="'+index+'"]');if(row)scrollInside($('speech-feed'),row);
    if(target){const fold=target.closest('details');if(fold)fold.open=true;const preview=doc.getElementById('personal-preview');if(preview)scrollInside(preview,target);}
  }
  function seek(time, afterSeek){
    if(!Number.isFinite(time)||time<0)return;
    $('follow').checked=false;paused=false;resume.hidden=true;currentTimeKey='';
    const source=player.getAttribute('src');
    const move=()=>{if(player.getAttribute('src')!==source)return;player.currentTime=Math.min(time,Number.isFinite(player.duration)?player.duration:time);sync(true);afterSeek?.();};
    if(!player.readyState){player.addEventListener('loadedmetadata',move,{once:true});player.preload='auto';player.load();}else move();
  }
  player.addEventListener('timeupdate',()=>sync());
  // Speaker timeline under the video: one lane per participant, the playhead, click or keys to seek.
  // Lanes keep many speakers readable instead of one striped bar. Only genuine model times are drawn;
  // a reply without a valid end is a thin tick at its start. Touching replies of one speaker merge visually.
  const timeline=document.createElement('div');timeline.id='speaker-timeline';timeline.className='speaker-timeline';timeline.hidden=true;
  timeline.setAttribute('role','slider');timeline.tabIndex=0;timeline.setAttribute('aria-label','Шкала участников: перейти к моменту записи');
  timeline.setAttribute('aria-valuemin','0');
  const svgNS='http://www.w3.org/2000/svg',names=document.createElement('div'),track=document.createElement('div'),head=document.createElement('span');
  names.className='speaker-timeline-names';names.setAttribute('aria-hidden','true');
  track.className='speaker-timeline-track';track.setAttribute('aria-hidden','true');
  head.className='speaker-timeline-head';head.setAttribute('aria-hidden','true');
  timeline.append(names,track);player.after(timeline);
  let timelineKey='',timelineLength=0;
  const clockText=s=>{s=Math.max(0,Math.floor(s));return [Math.floor(s/3600),Math.floor(s/60)%60,s%60].map(n=>String(n).padStart(2,'0')).join(':');};
  function timelineDuration(){
    // The media length is the seek range; transcript times are only a fallback before metadata loads.
    if(Number.isFinite(player.duration)&&player.duration>0)return player.duration;
    const rows=snapshot?.speech||[];
    return Math.max(snapshot?.duration||0,...rows.map(row=>Math.max(row.start||0,row.end>0?row.end:0)));
  }
  function laneBands(rows,scale){
    // Merge only what would be visually adjacent anyway (under a pixel-sized gap); ticks stay ticks.
    const out=[];
    for(const row of rows){
      const valid=Number.isFinite(row.end)&&row.end>row.start,x=row.start*scale,w=Math.max(valid?(row.end-row.start)*scale:0,1.5),last=out[out.length-1];
      if(last&&x-(last.x+last.w)<1)last.w=Math.max(last.w,x+w-last.x);else out.push({x,w});
    }
    return out;
  }
  function paintTimeline(){
    const rows=(snapshot?.speech||[]).filter(row=>Number.isFinite(row.start)&&row.start>=0),length=timelineDuration();
    const speakerNames=snapshot?.speaker_names||{};
    const key=JSON.stringify([rows.map(row=>[row.start,row.end,row.speaker]),speakerNames,length]);
    if(key===timelineKey)return paintHead();timelineKey=key;timelineLength=length;
    timeline.hidden=!rows.length||!(length>0);
    if(timeline.hidden)return;
    const tones=window.speakerTones(snapshot),scale=1000/length;
    const spoken=new Set(rows.map(row=>tones.has(row.speaker)?row.speaker:''));
    const lanes=[...tones.keys()].filter(id=>spoken.has(id)).map(id=>({id,tone:tones.get(id),label:speakerNames[id]||id}));
    if(spoken.has(''))lanes.push({id:'',tone:0,label:lanes.length?'Без участника':''});
    timeline.classList.toggle('single-lane',lanes.length<2);
    names.replaceChildren(...lanes.map(lane=>{const item=document.createElement('span');item.className='tone-'+lane.tone;item.textContent=lane.label;item.title=lane.label;return item;}));
    track.replaceChildren(...lanes.map(lane=>{
      const svg=document.createElementNS(svgNS,'svg'),bands=document.createElementNS(svgNS,'g');
      svg.setAttribute('viewBox','0 0 1000 1');svg.setAttribute('preserveAspectRatio','none');svg.append(bands);
      const own=rows.filter(row=>(tones.has(row.speaker)?row.speaker:'')===lane.id).sort((a,b)=>a.start-b.start);
      bands.replaceChildren(...laneBands(own,scale).map(band=>{
        const rect=document.createElementNS(svgNS,'rect');
        rect.setAttribute('x',String(band.x));rect.setAttribute('y','0');rect.setAttribute('height','1');rect.setAttribute('width',String(band.w));
        rect.setAttribute('class','tone-'+lane.tone);return rect;
      }));
      return svg;
    }),head);
    timeline.setAttribute('aria-valuemax',String(Math.round(length)));
    paintHead();
  }
  function paintHead(){
    if(timeline.hidden||!(timelineLength>0))return;
    const time=Math.min(player.currentTime||0,timelineLength);
    head.style.left=(100*time/timelineLength)+'%';
    timeline.setAttribute('aria-valuenow',String(Math.round(time)));timeline.setAttribute('aria-valuetext',clockText(time));
  }
  timeline.addEventListener('click',event=>{
    const box=track.getBoundingClientRect();if(event.clientX<box.left)return;if(!(timelineLength>0)||!box.width)return;
    seek(Math.max(0,Math.min(1,(event.clientX-box.left)/box.width))*timelineLength);
  });
  timeline.addEventListener('keydown',event=>{
    const step={ArrowLeft:-5,ArrowRight:5,PageDown:-30,PageUp:30}[event.key];
    if(step!==undefined){event.preventDefault();seek(Math.max(0,Math.min(timelineLength,(player.currentTime||0)+step)));}
    else if(event.key==='Home'){event.preventDefault();seek(0);}
    else if(event.key==='End'){event.preventDefault();seek(timelineLength);}
  });
  // Hover tooltip: the time and, for video, the nearest cached frame (one sprite, no decoding per move).
  // Tile i is the frame at i*step s, so the picture can be up to step/2 s off the hovered moment.
  const tip=document.createElement('div');tip.className='speaker-timeline-tip';tip.hidden=true;tip.setAttribute('aria-hidden','true');
  const tipFrame=document.createElement('span'),tipTime=document.createElement('span');tipFrame.className='speaker-timeline-tip-frame';tipFrame.hidden=true;tipTime.className='speaker-timeline-tip-time';
  tip.append(tipFrame,tipTime);document.body.append(tip);
  let frames=null,framesFolder='',framesTimer=0;
  function loadFrames(){
    const folder=snapshot?.folder;if(!folder||framesFolder===folder)return;
    framesFolder=folder;frames=null;clearTimeout(framesTimer);
    const poll=async()=>{
      if(snapshot?.folder!==folder)return;
      try{
        const value=await (await fetch('/api/preview-frames?'+new URLSearchParams({folder}))).json();
        if(snapshot?.folder!==folder)return;
        if(value.state==='ready'){
          const image=new Image();image.onload=()=>{if(snapshot?.folder===folder)frames={...value,url:'/api/preview-frames?'+new URLSearchParams({folder,sprite:'1',v:value.version})};};image.src='/api/preview-frames?'+new URLSearchParams({folder,sprite:'1',v:value.version});
        }else if(value.state==='pending')framesTimer=setTimeout(poll,3000);
      }catch{}
    };
    poll();
  }
  function showTip(time,x){
    if(timeline.hidden||!(timelineLength>0))return;
    time=Math.max(0,Math.min(timelineLength,time));loadFrames();
    tipTime.textContent=clockText(time);
    if(frames){
      const index=Math.min(frames.count-1,Math.round(time/frames.step));
      tipFrame.style.width=frames.width+'px';tipFrame.style.height=frames.height+'px';tipFrame.style.backgroundImage='url("'+frames.url+'")';
      tipFrame.style.backgroundPosition=(-(index%frames.columns)*frames.width)+'px '+(-Math.floor(index/frames.columns)*frames.height)+'px';
      tipFrame.hidden=false;
    }else tipFrame.hidden=true;
    tip.hidden=false;
    const box=track.getBoundingClientRect(),width=tip.offsetWidth,margin=8;
    tip.style.left=Math.max(margin,Math.min(innerWidth-width-margin,x-width/2))+'px';
    tip.style.top=Math.max(margin,box.top-tip.offsetHeight-8)+'px';
  }
  const hideTip=()=>{tip.hidden=true;};
  timeline.addEventListener('pointermove',event=>{
    if(event.pointerType==='touch')return hideTip();
    const box=track.getBoundingClientRect();if(!box.width||event.clientX<box.left)return hideTip();
    const fraction=Math.max(0,Math.min(1,(event.clientX-box.left)/box.width));
    showTip(fraction*timelineLength,box.left+fraction*box.width);
  });
  timeline.addEventListener('pointerleave',hideTip);timeline.addEventListener('pointerdown',event=>{if(event.pointerType==='touch')hideTip();});
  timeline.addEventListener('blur',hideTip);
  timeline.addEventListener('focus',()=>{if(timeline.matches(':focus-visible'))showHeadTip();});
  timeline.addEventListener('keydown',()=>setTimeout(()=>{if(document.activeElement===timeline)showHeadTip();},0));
  function showHeadTip(){const box=track.getBoundingClientRect(),time=Math.min(player.currentTime||0,timelineLength);showTip(time,box.left+box.width*time/timelineLength);}
  addEventListener('scroll',hideTip,{passive:true});addEventListener('resize',hideTip);
  player.addEventListener('timeupdate',paintHead);
  player.addEventListener('loadedmetadata',()=>{timelineKey='';paintTimeline();});
  player.addEventListener('seeked',paintHead);
  let previewObserver=null;
  $('report-editor').addEventListener('load',()=>{
    previewObserver?.disconnect();currentTimeKey='';sync(true);
    const doc=$('report-editor').contentDocument;
    originalResponse.disabled=!doc?.querySelector('[data-notes-view="model"]');
    if(doc){previewObserver=new MutationObserver(()=>{currentTimeKey='';sync(true);});previewObserver.observe(doc.body,{childList:true,subtree:true});}
  });
  function option(value,text){const node=document.createElement('option');node.value=value;node.textContent=text;return node;}
  const when=seconds=>new Date(seconds*1000).toLocaleString('ru-RU');
  function speechName(item){const kind=(item.result_kind==='article'?'Снимок для статьи':null)||{notes:'Снимок для конспекта',translate:'Перевод',diarize:'С участниками'}[item.task]||({'whisper-local':'Локальное распознавание','whisper-npu':'Локальное распознавание','whisper':'Локальное распознавание','gemini':'Google · распознавание'}[item.engine])||item.engine||'Распознавание';return kind+' · '+when(item.created)+(item.status==='running'?' · Обработка':item.status==='queued'?' · В очереди':item.status==='error'?(item.cancelled?' · Остановлено':' · Ошибка'):'');}
  function paint(){
    if(!data)return;
    const key=JSON.stringify([data.speech,data.reports]);
    if(key!==libraryKey){libraryKey=key;speechSelect.replaceChildren(...data.speech.filter(item=>!item.internal_snapshot).map(item=>option(item.folder,speechName(item))),option('__new__','＋ Создать новую расшифровку…'));
      for(const kind of ['notes','article']){
        const control=$(kind==='notes'?'recording-notes':'recording-article');
        const reports=data.reports.filter(item=>(item.result_kind||'notes')===kind);
        if(!reports.some(item=>item.url===selectedReports[kind]))selectedReports[kind]=reports[0]?.url||null;
        control.replaceChildren(...(reports.length?[]:[option('',kind==='notes'?'Конспект ещё не создан':'Статья ещё не создана')]),...reports.map((item,index)=>option(item.url,'Версия '+(reports.length-index)+' · '+when(item.created))),option('__new__',kind==='notes'?'＋ Создать новый конспект…':'＋ Создать новую статью…'));
      }
    }
    speechSelect.value=snapshot?.folder||data.folder;
    // A transcript opened through an internal snapshot is still the one on screen: name it.
    if(!speechSelect.value&&(snapshot?.folder||data.folder)){
      const folder=snapshot?.folder||data.folder,item=data.speech.find(entry=>entry.folder===folder);
      speechSelect.prepend(option(folder,item?speechName(item):folder));speechSelect.value=folder;
    }
    for(const kind of ['notes','article'])$(kind==='notes'?'recording-notes':'recording-article').value=selectedReports[kind]||'';
    paintMaterialTabs();
    for(const kind of ['notes','article'])$('open-recording-'+kind).disabled=!selectedReports[kind];
    const requestedReport=new URLSearchParams(location.search).get('report');
    const explicitReport=requestedReport?data.reports.find(item=>item.name===requestedReport&&
      item.folder===(snapshot?.folder||data.folder)&&(item.result_kind||'notes')===activeReportKind):null;
    if(explicitReport){selectedReports[activeReportKind]=explicitReport.url;$(activeReportKind==='notes'?'recording-notes':'recording-article').value=explicitReport.url;}
    else if(requestedReport)$(activeReportKind==='notes'?'recording-notes':'recording-article').value='';
    const own=requestedReport?explicitReport:data.reports.find(item=>item.url===selectedReports[activeReportKind]);
    if(requestedReport)$('open-recording-'+activeReportKind).disabled=!own;
    if(window.studioUI.chooseIndependentReport(own||null)===false)return;
    if(activeReportKind==='article')$('notes-card').hidden=true;
    $('delete-notes').textContent='Удалить версию…';
    $('delete-notes').setAttribute('aria-label',activeReportKind==='article'?'Удалить выбранную версию статьи':'Удалить выбранную версию конспекта');
    $('report-editor').title=activeReportKind==='article'?'Чтение и редактирование статьи':'Чтение и редактирование конспекта';
    $('recording-notes-origin').textContent=own?(activeReportKind==='article'?'Открыта статья':'Открыт конспект')+' · '+when(own.created):requestedReport?'Указанный вариант материала недоступен или относится к другому типу.':(activeReportKind==='article'?'Статья ещё не создана. Выберите «Создать новую статью…» в списке выше.':'Конспект ещё не создан. Выберите «Создать новый конспект…» в списке выше.');
    const empty=$('notes-feed').querySelector('.empty');if(empty)empty.textContent=activeReportKind==='article'?'Статья ещё не создана. Выберите «Создать новую статью…» в списке выше.':'Конспект ещё не создан. Выберите «Создать новый конспект…» в списке выше.';
    $('recording-stop').hidden=!window.recordingUI.native||!(data.active_job||['queued','running'].includes(job?.status));
    for(const id of ['recording-diarize','recording-translate'])$(id).disabled=actionPending||!snapshot?.has_ready_transcript||Boolean(data.active_job)||['queued','running'].includes(job?.status);
  }
  async function library(){
    if(loading){requested=true;return;}loading=true;
    const version=epoch;
    const query=snapshot?new URLSearchParams({folder:snapshot.folder}):new URLSearchParams(location.search);
    try{
      const response=await fetch('/api/recording?'+query,{cache:'no-store'}),value=await response.json();
      if(!response.ok)throw Error(value.error);
      if(version!==epoch){requested=true;return;}
      if(snapshot&&query.get('folder')!==snapshot.folder){requested=true;return;}
      if(recordingSource!==value.video_url){recordingSource=value.video_url;selectedReports={notes:null,article:null};activeReportKind=initialMaterialKind();libraryKey='';window.studioUI.chooseIndependentReport(null);}
      if(data&&data.video_url===value.video_url){
        const added=value.reports.find(item=>!data.reports.some(old=>old.url===item.url));
        if(added&&!$('report-editor').contentWindow?.notesEditorDirty?.()){
          const kind=added.result_kind||'notes',tab=document.documentElement.dataset.workspaceTab;
          selectedReports[kind]=added.url;
          // A background result must not show an article under a selected Notes tab.
          if(!['notes','article'].includes(tab)||tab===kind)activeReportKind=kind;
        }
      }
      data=value;paintProject(value);
      const route=new URLSearchParams(location.search),report=route.get('report'),material=route.get('material');
      if(report&&!['notes','article'].includes(material)&&!$('report-editor').contentWindow?.notesEditorDirty?.()){
        const match=value.reports.find(item=>item.name===report&&item.folder===(snapshot?.folder||value.folder));
        if(match)activeReportKind=match.result_kind==='article'?'article':'notes';
      }
      paint();
      if(report&&!['notes','article'].includes(material)&&document.documentElement.dataset.workspaceTarget&&document.documentElement.dataset.workspaceTarget!==activeReportKind)window.workspaceView?.route(route);
      const current=value.speech.find(item=>item.folder===snapshot?.folder);
      if(current?.internal_snapshot&&!['queued','running'].includes(current.status)&&current.status!=='error'){const source=value.speech.find(item=>item.folder===current.source_folder&&!item.internal_snapshot)||value.speech.find(item=>!item.internal_snapshot);if(source)window.recordingSelection.select({folder:source.folder});}
      if(!snapshot){$('stage-source').hidden=true;speech.hidden=false;notes.hidden=false;$('run-title').textContent=value.filename;}
      if(value.active_job){$('recording-stop').hidden=!window.recordingUI.native;notice.textContent='Новый вариант '+(value.active_job.result_kind==='article'?'статьи':({notes:'конспекта',translate:'перевода',diarize:'с участниками'}[value.active_job.task]||'расшифровки'))+(value.active_job.status==='queued'?' в очереди.':' обрабатывается.')+' Готовые варианты доступны в списках.';}
      if(value.video_url&&player.getAttribute('src')!==value.video_url)player.src=value.video_url;
      $('shared-player').hidden=false;
      jumpToSearchResult();
    }catch(error){notice.textContent=error.message;}finally{loading=false;if(requested){requested=false;library();}}
  }
  // Project membership: a link to the project, neighbouring parts and «Добавить в проект…».
  function paintProject(value){
    const project=value.project;
    $('recording-project').hidden=!project;$('source-project').hidden=false;
    $('source-project-add').hidden=!!project;
    if(!project){$('source-project-text').textContent='Запись не входит в проект. Объедините в проект части одной лекции, записанные в разные файлы.';return;}
    const href='/project?'+new URLSearchParams({id:project.id});
    $('recording-project-link').textContent='Проект «'+project.title+'»';$('recording-project-link').dataset.href=href;
    $('recording-project-position').textContent='часть '+project.index+' из '+project.count;
    for(const [id,part,label] of [['recording-project-previous',project.previous,'Предыдущая часть'],['recording-project-next',project.next,'Следующая часть']]){
      $(id).hidden=!part;if(part){$(id).dataset.href=part.url;$(id).title=label+': '+part.name;}
    }
    $('source-project-text').textContent='Часть '+project.index+' из '+project.count+' проекта «'+project.title+'». Порядок частей меняется на странице проекта.';
  }
  const projectDialog=$('recording-project-dialog'),projectChoice=$('recording-project-choice');
  const projectTitleField=()=>{$('recording-project-title-field').hidden=projectChoice.value!=='__new__';};
  projectChoice.onchange=projectTitleField;
  $('source-project-add').onclick=()=>{
    if(!data)return;
    projectChoice.replaceChildren(...data.projects.map(item=>new Option(item.title,item.id)),new Option('Новый проект…','__new__'));
    $('recording-project-title').value=$('run-title').textContent||data.filename;
    $('recording-project-error').textContent='';projectTitleField();projectDialog.showModal();projectChoice.focus();
  };
  $('recording-project-cancel').onclick=()=>projectDialog.close();
  projectDialog.addEventListener('close',()=>{if(!$('source-project-add').hidden)$('source-project-add').focus();});
  $('recording-project-form').addEventListener('submit',async event=>{
    event.preventDefault();
    const body=projectChoice.value==='__new__'?{action:'create',title:$('recording-project-title').value,videos:[data.source]}:{action:'add',id:projectChoice.value,videos:[data.source]};
    try{
      const response=await fetch('/api/projects',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({...body,revision:data.project_revision})});
      const value=await response.json().catch(()=>({}));
      if(response.status===409)library();
      if(!response.ok)throw Error(response.status===409?'Проекты изменились в другом окне. Список обновлён, повторите выбор.':value.error||'Не удалось добавить запись в проект');
      projectDialog.close();libraryKey='';await library();$('recording-project-link').focus();
    }catch(error){$('recording-project-error').textContent=error.message;}
  });
  function showNewNotes(){if(!selectMaterial('notes'))return;window.constructionUI?.openSettings('notes');newNotes.hidden=false;$('notes-settings').open=true;$('construction-model').focus();}
  $('new-notes').addEventListener('click',showNewNotes);
  $('create-recording-notes').onclick=showNewNotes;
  $('cancel-new-notes').onclick=()=>{newNotes.hidden=true;};
  speechSelect.onchange=()=>{
    if(speechSelect.value==='__new__'){speechSelect.value=snapshot?.folder||'';if(window.recordingUI.native){$('rerun-speech').click();return;}window.workspaceView.setPanel('technical',true);$('speech-settings').open=true;$('speech-engine').focus();return;}
    window.recordingSelection.select({folder:speechSelect.value});paint();
  };
  for(const kind of ['notes','article'])$(kind==='notes'?'recording-notes':'recording-article').onchange=()=>{
    const value=$(kind==='notes'?'recording-notes':'recording-article').value;
    if(value==='__new__'){paint();if(kind==='article')$('construction-article').click();else showNewNotes();return;}
    const report=data?.reports.find(item=>item.url===value);if(!report){paint();return;}
    if($('report-editor').contentWindow?.notesEditorDirty?.()){notice.textContent='Сохраните правки перед выбором другого материала.';paint();return;}
    newNotes.hidden=true;
    selectedReports[kind]=value;activeReportKind=kind;
    const params=new URLSearchParams(location.search);
    if(params.has('report')){params.delete('report');history.replaceState(history.state,'','/create?'+params+location.hash);document.dispatchEvent(new Event('workspace-route-written'));}
    paint();
  };
  for(const kind of ['notes','article'])$('open-recording-'+kind).onclick=()=>$(kind==='notes'?'recording-notes':'recording-article').onchange();
  document.addEventListener('recording-report-deleted',()=>{selectedReports[activeReportKind]=null;libraryKey='';library();});
  const initialRoute=new URLSearchParams(location.search);
  const routeTime=initialRoute.get('t'), routeReply=initialRoute.get('reply');
  let pendingJump=Boolean(routeTime?.trim())&&Number.isFinite(Number(routeTime))&&Number(routeTime)>=0;
  function jumpToSearchResult(){
    if(!pendingJump||!snapshot?.has_ready_transcript||snapshot.folder!==initialRoute.get('folder')||!player.getAttribute('src'))return;
    pendingJump=false;
    const index=snapshot.speech.findIndex(row=>row.id===routeReply);
    showReply(routeReply,index<0?Number(routeTime):snapshot.speech[index].start);
  }
  // Moves the player to a real start without playing and brings the reply into view.
  function showReply(reply,time){
    const folder=snapshot?.folder,index=snapshot?snapshot.speech.findIndex(row=>row.id===reply):-1;
    if(index>=0)searchAnchor={folder,reply,time};
    const scroll=()=>{
      if(snapshot?.folder!==folder||index<0)return;
      const feed=$('speech-feed'),row=feed.querySelector('[data-speech-index="'+index+'"]');
      if(row)scrollInside(feed,row);
    };
    $('transcript-disclosure').open=true;
    seek(time,scroll);
    requestAnimationFrame(scroll);
  }
  document.addEventListener('recording-snapshot',event=>{
    const changed=snapshot?.folder!==event.detail.snapshot.folder;snapshot=event.detail.snapshot;job=event.detail.job;paintTimeline();
    if(speechSettings.parentElement!==workspace)workspace.append(speechSettings);
    document.body.dataset.workspaceSpeechReady=String(Boolean(snapshot.has_ready_transcript));
    jobError.hidden=job?.status!=='error';
    retryJob.hidden=jobError.hidden||!window.recordingUI.native;
    repairNotes.hidden=jobError.hidden||!snapshot.construction_answer_saved||job.cancelled||job.stage!=='notes';
    retryJob.textContent=snapshot.construction_answer_saved?'Повторить обработку сохранённого ответа':'Повторить обработку';
    retryJob.title=snapshot.construction_answer_saved?'Если ошибка связана с текстом или метками, сначала откройте «Исправить конспект вручную». Повтор без правок вернёт ту же ошибку.':'';
    if(!jobError.hidden){const message=(job.cancelled?'Обработка остановлена. ':'Ошибка обработки. ')+((!job.cancelled&&job.stage==='notes'&&snapshot.construction_error)||job.error||snapshot.status?.message||'Откройте подробности обработки.');if(jobError.textContent!==message)jobError.textContent=message;}
    if(changed){newNotes.hidden=true;$('speech-settings').open=false;currentTimeKey='';library();}
    $('construction-cloud-label').hidden=$('construction-provider').value!=='gemini';
    const state=JSON.stringify([snapshot.report_variants,job?.status,snapshot.speech_count]);if(state!==statusKey){statusKey=state;library();}
    if(!snapshot.has_ready_transcript&&!snapshot.running&&!['queued','running'].includes(job?.status))$('speech-settings').open=true;
    if(!snapshot.report_variants?.length)$('notes-feed').querySelector('.empty')?.replaceChildren(document.createTextNode('Конспект ещё не создан. Выберите «Создать новый конспект…» в списке выше.'));
    $('recording-stop').hidden=!window.recordingUI.native||!['queued','running'].includes(job?.status);
    for(const id of ['recording-diarize','recording-translate'])$(id).disabled=actionPending||!snapshot.has_ready_transcript||snapshot.running||['queued','running'].includes(job?.status);
    updateLogAction(job);
    processingEmpty.hidden=Boolean(snapshot.running||snapshot.processing?.request_available||snapshot.thinking||snapshot.response||snapshot.log?.length);
    const stateInfo=snapshot.status||{},active=snapshot.running||['queued','running'].includes(job?.status);
    const statusText=active?[snapshot.gemini_run?stateInfo.model:null,stateInfo.request_state,stateInfo.total>0?'Готово '+(stateInfo.completed||0)+' из '+stateInfo.total:null,stateInfo.received?'Получено '+stateInfo.received+' символов':null,!stateInfo.gemini_retry_wait&&stateInfo.request_seconds?'Текущий запрос: '+Math.round(stateInfo.request_seconds)+' с':null].filter(Boolean).join(' · '):'';
    requestState.hidden=!statusText;
    if(requestStatus.textContent!==statusText)requestStatus.textContent=statusText;
    paintGemini();
    renderDiarizationProgress();paint();sync();jumpToSearchResult();
  });
  document.addEventListener('recording-selection',()=>{epoch++;snapshot=null;requestState.hidden=true;paintGemini();currentTimeKey='';jobError.hidden=true;openLog.hidden=true;processingEmpty.hidden=false;retryJob.hidden=true;repairNotes.hidden=true;renderDiarizationProgress();library();});
  async function postprocess(task,extra={}){
    const response=await fetch('/api/native/postprocess',{method:'POST',headers:{'Content-Type':'application/json','X-App-Instance':window.recordingUI.instance},body:JSON.stringify({folder:snapshot?.folder,task,...extra})});
    const value=await response.json();if(!response.ok)throw Error(value.error);return value;
  }
  async function action(task){
    if(actionPending)return;
    const folder=snapshot?.folder,button=$(task==='diarize'?'recording-diarize':'recording-translate'),label=button.textContent;
    actionPending=true;paint();button.setAttribute('aria-busy','true');button.textContent='Запускаем…';
    actionNotice.classList.remove('vd-error');actionNotice.textContent=task==='diarize'?'Запускаем разделение по участникам… Проверяем запись и готовим задание.':'Запускаем перевод…';
    try{
      const value=await postprocess(task);
      actionNotice.textContent='Задание добавлено в очередь. Прогресс появится в новом варианте записи.';
      if(snapshot?.folder===folder)document.dispatchEvent(new CustomEvent('construction-started',{detail:value}));
      await library();
    }catch(error){
      actionNotice.classList.add('vd-error');actionNotice.textContent='Не удалось запустить: '+error.message;
    }finally{actionPending=false;button.removeAttribute('aria-busy');button.textContent=label;paint();}
  }
  $('recording-diarize').onclick=()=>action('diarize');$('recording-translate').onclick=()=>action('translate');
  $('recording-stop').onclick=async()=>{try{const response=await fetch('/api/native/cancel?id='+encodeURIComponent(data?.active_job?.id||job.id),{method:'POST',headers:{'X-App-Instance':window.recordingUI.instance}});const value=await response.json();if(!response.ok)throw Error(value.error);notice.textContent='Останавливаем. Готовые результаты сохранятся.';window.recordingSelection.refresh();library();}catch(error){notice.textContent=error.message;}};
  window.recordingUI={seek,showReply,sync,replyIndexAt,replyStart:index=>snapshot?.speech?.[index]?.start,selectMaterial,linked:()=>link.checked&&!paused,pauseLink,restoreChoices:paint,postprocess,native:false,instance:null,
    applyRoute(params){const kind=params.get('material');if(['notes','article'].includes(kind))selectMaterial(kind,false);paint();if(params.get('report'))library();}};
  let nativeEnvironmentApplied=false;
  window.desktopShellEnvironment.subscribe(({kind,health:value})=>{
    if(kind!=='windows')return;
    window.recordingUI.native=true;window.recordingUI.instance=value.instance;
    if(nativeEnvironmentApplied)return;
    nativeEnvironmentApplied=true;
    if(value.development){const notice=document.createElement('p');notice.className='feedback';notice.textContent='Локальная версия '+value.version+' · '+(value.source_commit||'').slice(0,12)+' · общие записи с установленным приложением';workspace.prepend(notice);document.title='Локальная версия '+value.version+' · Video Descriptor';}
    $('construction-input').value='speech';$('construction-input').closest('label').hidden=true;
    const engine=$('speech-engine');engine.replaceChildren(option('whisper-local','Локальное распознавание · устройство из настроек AI'));engine.value='whisper-local';
    // Retain hidden engine/legacy IDs for shared upload handlers, not a Windows settings form.
    speechSettings.hidden=true;
    const rerun=$('rerun-speech');rerun.hidden=true;rerun.title='Использовать модель и устройство из настроек AI. Предыдущая расшифровка сохранится.';
    const status=$('speech-settings-status');status.textContent='';speechHeading.after(status);
    libraryKey='';paint();
    for(const id of ['recording-diarize','recording-translate'])$(id).hidden=false;
  });
  if(location.search.includes('folder=')||location.search.includes('job='))library();
  setInterval(()=>{if(!document.hidden&&document.body.classList.contains('has-recording'))library();},10000);
})();
