(() => {
  const stamp=s=>{s=Math.floor(s);return [Math.floor(s/3600),Math.floor(s/60)%60,s%60].map(n=>String(n).padStart(2,'0')).join(':');};
  const speechHistories=new Map(),historyBindings=new Map();
  let lastHistoryRoot=null;
  const historyFor=folder=>{if(!speechHistories.has(folder))speechHistories.set(folder,{undo:[],redo:[],revision:null,busy:false});return speechHistories.get(folder);};
  async function post(url,payload){
    let before=null;
    if(url==='/api/speech-edit'&&['edit','split','resolve','replace'].includes(payload.action)||payload.action==='merge_speakers'){
      const response=await fetch('/api/speech?'+new URLSearchParams({folder:payload.folder}),{cache:'no-store'}),data=await response.json();
      if(!response.ok)throw Error(data.error||'Не удалось проверить версию расшифровки');before=data.result;
      if(before.edit_revision!==payload.revision)throw Error('Реплики изменились. Обновите страницу перед сохранением');
    }
    const r=await fetch(url,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(payload)});const x=await r.json();if(!r.ok)throw Error(x.error||'Не удалось сохранить');
    if(before){const state=historyFor(payload.folder);if(state.revision&&state.revision!==before.edit_revision)state.undo=[];state.undo.push({before,after:x});if(state.undo.length>20)state.undo.shift();state.redo=[];state.revision=x.edit_revision;updateHistoryButtons();}
    return x;
  }
  function updateHistoryButtons(){for(const binding of historyBindings.values()){const state=historyFor(binding.folder);binding.undo.disabled=state.busy||editing||!state.undo.length;binding.redo.disabled=state.busy||editing||!state.redo.length;}}
  async function speechHistoryStep(binding,redo=false){
    const state=historyFor(binding.folder),stack=redo?state.redo:state.undo,item=stack.at(-1);if(!item||state.busy||editing)return;
    state.busy=true;editing=true;updateHistoryButtons();binding.feedback.textContent='Сохраняем '+(redo?'повтор':'отмену')+'…';
    try{const target=redo?item.after:item.before;const saved=await post('/api/speech-edit',{folder:binding.folder,revision:state.revision,action:'restore',segments:target.segments,translations:target.translations||{},hidden_speakers:target.hidden_speakers||[]});stack.pop();(redo?state.undo:state.redo).push(item);state.revision=saved.edit_revision;editing=false;binding.onSave(saved);binding.feedback.textContent=redo?'Действие повторено и сохранено.':'Действие отменено и сохранено.';}
    catch(error){binding.feedback.textContent=error.message+' Отмена не сохранена.';}finally{editing=false;state.busy=false;updateHistoryButtons();}
  }
  // Stable participant colour index 1..8 by sorted speaker id; 'unknown' has no colour.
  window.speakerTones=snapshot=>{
    const ids=[...new Set([...(snapshot?.speaker_options||[]),...(snapshot?.speech||snapshot?.segments||[]).map(row=>row.speaker)])]
      .filter(id=>id&&id!=='unknown').sort();
    return new Map(ids.map((id,index)=>[id,index%8+1]));
  };
  window.bindSpeechHistory=(root,folder,onSave)=>{
    let binding=historyBindings.get(root);
    if(!binding){const toolbar=document.createElement('div'),undo=document.createElement('button'),redo=document.createElement('button'),feedback=document.createElement('span');toolbar.className='subtitle-history vd-actions';undo.type=redo.type='button';undo.className=redo.className='vd-button vd-button--quiet vd-button--compact';undo.textContent='↶ Отменить';redo.textContent='↷ Повторить';undo.title='Ctrl+Z';redo.title='Ctrl+Shift+Z';feedback.setAttribute('role','status');toolbar.append(undo,redo,feedback);(root.querySelector('.subtitle-tools')||root).append(toolbar);binding={undo,redo,feedback};historyBindings.set(root,binding);undo.onclick=()=>speechHistoryStep(binding);redo.onclick=()=>speechHistoryStep(binding,true);}
    binding.folder=folder;binding.onSave=onSave;updateHistoryButtons();
    if(!root.dataset.historyBound){root.dataset.historyBound='true';root.addEventListener('focusin',()=>{lastHistoryRoot=root;});root.addEventListener('pointerdown',()=>{lastHistoryRoot=root;});}
  };
  document.addEventListener('keydown',event=>{
    if(!(event.ctrlKey||event.metaKey)||event.key.toLowerCase()!=='z'||event.target.closest('input,textarea,[contenteditable=true],.CodeMirror'))return;
    for(const [root,binding] of historyBindings){if(root.contains(event.target)||event.target===document.body&&root===lastHistoryRoot){event.preventDefault();speechHistoryStep(binding,event.shiftKey);break;}}
  });
  let discardDialog=null;
  window.confirmDiscard = message => {
    if(discardDialog)return Promise.resolve(false);
    return new Promise(resolve=>{
      const opener=document.activeElement,dialog=document.createElement('dialog');discardDialog=dialog;
      dialog.className='vd-dialog';dialog.setAttribute('aria-labelledby','discard-heading');
      dialog.innerHTML='<h2 id="discard-heading">Есть несохранённые изменения</h2><p></p><div class="vd-actions"><button type="button" class="vd-button" data-keep-editing>Продолжить редактирование</button><button type="button" class="vd-button vd-button--danger" data-discard>Закрыть без сохранения</button></div>';
      dialog.querySelector('p').textContent=message;
      let discard=false;
      dialog.querySelector('[data-keep-editing]').onclick=()=>dialog.close();
      dialog.querySelector('[data-discard]').onclick=()=>{discard=true;dialog.close();};
      dialog.onclose=()=>{discardDialog=null;dialog.remove();opener?.focus();resolve(discard);};
      document.body.append(dialog);dialog.showModal();dialog.querySelector('[data-keep-editing]').focus();
    });
  };
  let editing=false;
  window.speechReplyEditing=()=>editing;
  // In-place reply editing. Caret placement and the keyboard flow (Enter/Tab/arrows move between
  // replies, blur saves, Escape cancels) follow Vibe (MIT, github.com/thewh1teagle/vibe,
  // desktop/src/pages/main/components/segment-editor.tsx); see vibe-LICENSE.txt.
  let quickEdit=null,pendingOpen=null;
  const quickOpeners=new WeakMap(),quickRows=new WeakMap();
  window.mayLeaveQuickReply=async()=>{
    if(!quickEdit)return true;
    // A save started by leaving the field finishes first; a failed one keeps the editor and its text.
    const pending=quickEdit.pending();if(pending){await pending;return window.mayLeaveQuickReply();}
    return !quickEdit.dirty()||await window.confirmDiscard('Текст реплики ещё не сохранён. Закрыть без сохранения?');
  };
  window.closeQuickReplyEdit=()=>quickEdit?.close(false);
  const quickReplies=()=>[...document.querySelectorAll('[data-quick-reply]')].filter(node=>node.checkVisibility?.()!==false);
  function textOffset(element,container,offset){
    if(!container||!element.contains(container))return null;
    const measure=document.createRange();measure.selectNodeContents(element);
    try{measure.setEnd(container,offset);}catch(_error){return null;}
    return measure.toString().length;
  }
  // A drag-selection inside the reply carries into the field; a plain click puts the caret where it landed.
  function caretFromClick(element,event){
    const selection=document.getSelection();
    if(selection?.rangeCount&&!selection.isCollapsed){
      const range=selection.getRangeAt(0),start=textOffset(element,range.startContainer,range.startOffset),end=textOffset(element,range.endContainer,range.endOffset);
      if(start!=null&&end!=null)return {start,end};
    }
    let container=null,offset=0;
    if(document.caretRangeFromPoint){const range=document.caretRangeFromPoint(event.clientX,event.clientY);if(range){container=range.startContainer;offset=range.startOffset;}}
    else if(document.caretPositionFromPoint){const position=document.caretPositionFromPoint(event.clientX,event.clientY);if(position){container=position.offsetNode;offset=position.offset;}}
    const at=textOffset(element,container,offset);
    return at==null?'end':{start:at,end:at};
  }
  function openQuickReply(position,caret){
    const target=quickReplies()[position],opener=target&&quickOpeners.get(target);
    if(opener)opener(caret);
    return Boolean(opener);
  }
  window.enableQuickReplyEdit = function(text, original, index, onSave, play){
    const row=original.segments[index];
    text.dataset.quickReply='';text.tabIndex=0;
    text.title=play?'Щёлкните, чтобы исправить текст. Ctrl+щелчок — слушать с этой реплики':'Щёлкните, чтобы исправить текст';
    const open=(caret='end')=>{
      if(editing||!text.isConnected)return;
      window.recordingUI?.pauseLink();
      editing=true;
      const panel=document.createElement('div'),input=document.createElement('textarea'),actions=document.createElement('div');
      const save=document.createElement('button'),cancel=document.createElement('button'),feedback=document.createElement('p');
      panel.className='quick-reply-editor';panel.dataset.quickReply='';
      input.className='vd-textarea';input.rows=1;input.value=row.text;
      input.setAttribute('aria-label','Текст реплики '+stamp(row.start));
      input.title='Enter — сохранить и перейти к следующей, Shift+Enter — новая строка, Esc — отменить';
      actions.className='vd-actions';actions.hidden=true;
      save.type=cancel.type='button';save.className='vd-button vd-button--primary';cancel.className='vd-button';
      save.textContent='Сохранить';cancel.textContent='Отмена';feedback.setAttribute('role','status');feedback.className='vd-error';feedback.hidden=true;
      // settled: the edit already ended, so a following blur must not save again.
      let saving=null,settled=false,failed=false,localTouched=false;
      const grow=()=>{input.style.height='auto';input.style.height=input.scrollHeight+'px';};
      input.addEventListener('input',()=>{localTouched=true;grow();});
      const dirty=()=>input.value.trim()!==row.text.trim();
      const beforeUnload=e=>{if(dirty()){e.preventDefault();e.returnValue='';}};
      window.addEventListener('beforeunload',beforeUnload);
      const close=(focusText=true)=>{
        settled=true;editing=false;quickEdit=null;window.removeEventListener('beforeunload',beforeUnload);
        panel.replaceWith(text);if(focusText)text.focus({preventScroll:true});
      };
      quickEdit={close,dirty,pending:()=>saving};
      const position=()=>quickReplies().indexOf(panel);
      // direction: 1 next, -1 previous, 0 stay. Empty or unchanged text closes without saving.
      const commit=(direction=0,focusText=true,blurTarget=null)=>{
        if(settled||saving)return saving;
        const value=input.value.trim(),from=position();
        if(!value||value===row.text.trim()){
          close(focusText&&!direction);
          if(direction&&!openQuickReply(from+direction,direction>0?'start':'end'))text.focus({preventScroll:true});
          return null;
        }
        failed=false;input.readOnly=true;panel.setAttribute('aria-busy','true');feedback.hidden=true;
        saving=(async()=>{
          try{
            const saved=await post('/api/speech-edit',{folder:original.folder,revision:original.edit_revision,index,action:'edit',
              text:value,speaker:row.speaker,translation:original.translations?.[row.id||`s${index+1}`]||''});
            saving=null;close(false);onSave(saved);
            const next=pendingOpen;pendingOpen=null;
            if(next)openQuickReply(next.position,next.caret);
            else if(direction)openQuickReply(from+direction,direction>0?'start':'end');
            else if(blurTarget?.isConnected)blurTarget.focus({preventScroll:true});
            return true;
          }catch(e){
            // The typed text stays in the field; Enter or «Сохранить» retries, Escape discards.
            failed=true;pendingOpen=null;feedback.textContent=e.message;feedback.hidden=false;actions.hidden=false;
            return false;
          }finally{saving=null;input.readOnly=false;panel.removeAttribute('aria-busy');}
        })();
        return saving;
      };
      cancel.onclick=()=>{if(!saving)close();};
      save.onclick=()=>commit(0);
      // Leaving the field saves; switching windows or the discard question opening over it does not.
      input.onblur=e=>{if(!failed&&!discardDialog&&document.hasFocus())commit(0,false,e.relatedTarget);};
      input.onkeydown=e=>{
        if((e.ctrlKey||e.metaKey)&&e.key.toLowerCase()==='z'&&!localTouched&&!saving){
          const binding=[...historyBindings].find(([root])=>root.contains(panel))?.[1],state=binding&&historyFor(binding.folder);
          if(state&&(e.shiftKey?state.redo:state.undo).length){e.preventDefault();e.stopPropagation();close(false);speechHistoryStep(binding,e.shiftKey);return;}
        }
        if(e.isComposing)return;
        if(e.key==='Escape'){e.preventDefault();e.stopPropagation();if(!saving)close();return;}
        if(e.key==='Enter'&&!e.shiftKey){e.preventDefault();commit(e.ctrlKey||e.metaKey?0:1);return;}
        if(e.key==='Tab'&&!e.ctrlKey&&!e.altKey){e.preventDefault();commit(e.shiftKey?-1:1);return;}
        const atStart=input.selectionStart===0&&input.selectionEnd===0,atEnd=input.selectionStart===input.value.length&&input.selectionEnd===input.value.length;
        if(e.key==='ArrowUp'&&atStart&&!e.shiftKey){e.preventDefault();commit(-1);}
        else if(e.key==='ArrowDown'&&atEnd&&!e.shiftKey){e.preventDefault();commit(1);}
      };
      actions.append(save,cancel);panel.append(input,actions,feedback);text.replaceWith(panel);grow();
      const length=input.value.length,range=caret==='start'?{start:0,end:0}:caret==='end'?{start:length,end:length}:caret;
      input.focus({preventScroll:true});input.setSelectionRange(Math.min(range.start,length),Math.min(range.end,length));
      panel.scrollIntoView({block:'nearest'});
    };
    quickOpeners.set(text,open);quickRows.set(text,{original,index});
    text.onclick=e=>{
      if(e.button!==0)return;
      // With a modifier the click plays from the reply instead of editing it.
      if(e.ctrlKey||e.metaKey||e.altKey){e.preventDefault();play?.();return;}
      const caret=caretFromClick(text,e);
      // The previous reply is still saving after its blur: open this one once that save succeeds.
      if(quickEdit?.pending())pendingOpen={position:quickReplies().indexOf(text),caret};
      else open(caret);
    };
    text.onkeydown=e=>{if(e.key==='Enter'&&!e.shiftKey&&!e.altKey){e.preventDefault();open('end');}};
  };
  // Find and replace (find-replace.js) writes through here: the same post(), revision check and history.
  window.replyTextEditable=text=>quickRows.has(text);
  // A save started by leaving an inline field finishes first; false while any edit stays open.
  window.settleReplyEdit=async()=>{const pending=quickEdit?.pending();if(pending)await pending;return !editing;};
  // items: [{element, text}] — rendered reply texts and their new text. One request, one undo step;
  // ids, times, speakers and translations are not sent and stay as they are.
  window.replaceReplyTexts=async items=>{
    if(editing)throw Error('Сначала сохраните или отмените правку реплики. Замена не выполнена.');
    const sources=items.map(item=>quickRows.get(item.element)),original=sources[0]?.original;
    if(!original||sources.some((source,i)=>source?.original!==original||!items[i].element.isConnected
      ||items[i].element.textContent!==original.segments[source.index].text))throw Error('Реплики изменились. Повторите поиск.');
    const binding=[...historyBindings].find(([root])=>root.contains(items[0].element))?.[1];
    editing=true;updateHistoryButtons();
    try{
      const saved=await post('/api/speech-edit',{folder:original.folder,revision:original.edit_revision,action:'replace',
        changes:items.map((item,i)=>({index:sources[i].index,text:item.text}))});
      editing=false;binding?.onSave(saved);return saved;
    }finally{editing=false;updateHistoryButtons();}
  };
  // Merge: every reply of `source` moves to the chosen participant in one /api/speech-edit write
  // (one ↶/↷ step). Times, text, ids and translations are not touched. Resolves with the saved result or null.
  let mergeDialog=null;
  window.mergeSpeakers=async function(original,source,onSave){
    if(mergeDialog||editing)return null;
    if(!await window.mayLeaveQuickReply())return null;
    const name=id=>original.speaker_names?.[id]||(id==='unknown'?'Участник не указан':id);
    const targets=[...new Set([...(original.speaker_options||[]),...original.segments.map(row=>row.speaker),'unknown'])].filter(id=>id!==source);
    const count=original.segments.filter(row=>row.speaker===source).length;
    if(!targets.length||!count)return null;
    return new Promise(resolve=>{
      const opener=document.activeElement,dialog=document.createElement('dialog');mergeDialog=dialog;
      dialog.className='vd-dialog';dialog.setAttribute('aria-labelledby','merge-speakers-heading');
      dialog.innerHTML='<h2 id="merge-speakers-heading">Объединить участников</h2><p data-merge-text></p><label>Перенести реплики к участнику <select class="vd-select" data-merge-target></select></label><p class="vd-help">Время и текст реплик не меняются. Действие можно отменить кнопкой «Отменить».</p><p class="vd-help" role="status" data-merge-status></p><div class="vd-actions"><button type="button" class="vd-button" data-merge-cancel>Отмена</button><button type="button" class="vd-button vd-button--secondary" data-merge-confirm>Объединить</button></div>';
      dialog.querySelector('[data-merge-text]').textContent='Все реплики участника «'+name(source)+'» ('+count+') перейдут к выбранному участнику, а «'+name(source)+'» исчезнет из списка.';
      const select=dialog.querySelector('select'),status=dialog.querySelector('[data-merge-status]'),confirm=dialog.querySelector('[data-merge-confirm]'),cancel=dialog.querySelector('[data-merge-cancel]');
      select.replaceChildren(...targets.map(id=>option(id,name(id))));
      let saved=null,saving=false;
      cancel.onclick=()=>{if(!saving)dialog.close();};
      dialog.addEventListener('cancel',event=>{if(saving)event.preventDefault();});
      confirm.onclick=async()=>{
        saving=true;editing=true;confirm.disabled=cancel.disabled=select.disabled=true;status.textContent='Сохраняем…';
        try{saved=await post('/api/speech-edit',{folder:original.folder,revision:original.edit_revision,action:'merge_speakers',source,target:select.value});}
        catch(error){status.textContent=error.message;confirm.disabled=cancel.disabled=select.disabled=false;saving=false;editing=false;return;}
        saving=false;editing=false;dialog.close();
      };
      dialog.onclose=()=>{mergeDialog=null;dialog.remove();opener?.isConnected?opener.focus():null;if(saved)onSave(saved);resolve(saved);};
      document.body.append(dialog);dialog.showModal();cancel.focus();
    });
  };
  function speakerActionIcon(path){
    const svg=document.createElementNS('http://www.w3.org/2000/svg','svg');
    svg.setAttribute('viewBox','0 0 24 24');svg.setAttribute('width','16');svg.setAttribute('height','16');
    svg.setAttribute('fill','none');svg.setAttribute('stroke','currentColor');svg.setAttribute('stroke-width','1.8');
    svg.setAttribute('stroke-linecap','round');svg.setAttribute('stroke-linejoin','round');svg.setAttribute('aria-hidden','true');
    const shape=document.createElementNS('http://www.w3.org/2000/svg','path');shape.setAttribute('d',path);svg.append(shape);return svg;
  }
  window.createSpeakerName = function(original, speaker, onSave){
    const holder=document.createElement('span'), button=document.createElement('button');
    const input=document.createElement('input'), feedback=document.createElement('span');
    const label=original.speaker_names?.[speaker]||(speaker==='unknown'?'Участник не указан':speaker);
    button.type='button';button.className='vd-button vd-button--quiet vd-button--compact speaker-name';
    button.textContent=label;button.append(speakerActionIcon('M16 3a2.1 2.1 0 0 1 3 3L7 18l-4 1 1-4L16 3Z M14 5l3 3'));button.title='Изменить имя участника во всех его репликах';button.setAttribute('aria-label','Изменить имя участника '+label+' во всех его репликах');
    input.className='vd-input speaker-name-input';input.maxLength=100;input.hidden=true;
    input.setAttribute('aria-label','Имя участника '+label);feedback.className='vd-help';feedback.setAttribute('role','status');
    let active=false,saving=false;
    const close=()=>{active=false;editing=false;input.hidden=true;button.hidden=false;button.focus({preventScroll:true});};
    button.onclick=()=>{if(editing)return;editing=true;active=true;input.value=label;button.hidden=true;input.hidden=false;input.focus();input.select();};
    const save=async()=>{
      if(!active||saving)return;
      const name=input.value.trim();
      if(!name){feedback.textContent='Введите имя участника.';input.focus();return;}
      if(name===label){close();return;}
      saving=true;input.disabled=true;feedback.textContent='Сохраняем имя…';
      try{
        const names={...original.speaker_names,[speaker]:name};
        await post('/api/speech-names',{folder:original.folder,speaker_names:names});
        active=false;editing=false;onSave({...original,speaker_names:names});
      }catch(e){feedback.textContent=e.message;}
      finally{saving=false;input.disabled=false;}
    };
    input.onkeydown=e=>{if(e.key==='Enter'){e.preventDefault();save();}if(e.key==='Escape'&&!saving){e.preventDefault();feedback.textContent='';close();}};
    input.onblur=()=>{if(active&&!saving)save();};
    holder.append(button,input,feedback);return holder;
  };
  window.createSpeakerSelect = function(original, index, onSave, compact=false){
    const row=original.segments[index], holder=document.createElement('span');holder.className='speaker-controls';
    const select=document.createElement('select'), feedback=document.createElement('span');
    select.className='vd-select speaker-select';
    select.setAttribute('aria-label','Назначить участника только этой реплике '+stamp(row.start));
    select.title='Кто говорит в этой реплике?';
    const speakers=[...new Set([...(original.speaker_options||[]),...original.segments.map(s=>s.speaker),'unknown'])];
    select.replaceChildren(...speakers.map(s=>option(s,original.speaker_names?.[s]||(s==='unknown'?'Участник не указан':s))));
    if(compact)select.append(option('__new_speaker__','＋ Создать и назначить…'));
    select.value=row.speaker;
    feedback.className='vd-help';feedback.setAttribute('role','status');
    select.onchange=async()=>{
      if(editing){select.value=row.speaker;feedback.textContent='Сначала завершите текущую правку.';return;}
      if(compact&&select.value==='__new_speaker__'){select.value=row.speaker;add.click();return;}
      if(select.value===row.speaker)return;
      editing=true;select.disabled=true;select.setAttribute('aria-busy','true');feedback.textContent='Сохраняем…';
      try{
        const saved=await post('/api/speech-edit',{folder:original.folder,revision:original.edit_revision,index,
          action:'edit',text:row.text,speaker:select.value,translation:original.translations?.[row.id||`s${index+1}`]||''});
        feedback.textContent='';onSave(saved);
      }catch(e){select.value=row.speaker;feedback.textContent=e.message;}
      finally{editing=false;select.disabled=false;select.removeAttribute('aria-busy');}
    };
    const add=document.createElement('button'), name=document.createElement('input');
    add.type='button';add.className='vd-button vd-button--compact';add.title='Добавить нового участника в эту запись';
    add.setAttribute('aria-label','Добавить участника');
    add.innerHTML='<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true"><path d="M8 3a3 3 0 0 1 3 3v5a3 3 0 0 1-6 0V6a3 3 0 0 1 3-3Z M2 10v1a6 6 0 0 0 12 0v-1 M8 17v4 M5 21h6 M19 5v8 M15 9h8"/></svg>';
    name.className='vd-input speaker-name-input';name.maxLength=100;name.hidden=true;name.placeholder=compact?'Имя · Enter — создать и назначить':'Имя нового участника';name.setAttribute('aria-label','Имя нового участника');
    let adding=false,publishing=false;
    const cancel=()=>{adding=false;editing=false;name.hidden=true;add.hidden=compact;feedback.textContent='';(compact?select:add).focus();};
    add.onclick=()=>{if(editing)return;editing=true;adding=true;name.value='';name.hidden=false;add.hidden=true;name.focus();};
    const create=async()=>{
      if(!adding||publishing)return;
      const label=name.value.trim();if(!label){feedback.textContent='Введите имя нового участника.';return;}
      publishing=true;name.disabled=true;feedback.textContent='Добавляем…';
      try{
        const id='speaker_'+crypto.randomUUID().replaceAll('-',''),names={...original.speaker_names,[id]:label};
        await post('/api/speech-names',{folder:original.folder,speaker_names:names});
        if(compact){
          // Registration and assignment are separate existing API operations.
          // Keep the new speaker available if a concurrent edit blocks assignment.
          original={...original,speaker_names:names,speaker_options:[...speakers,id]};
          select.insertBefore(option(id,label),select.lastElementChild);
          const saved=await post('/api/speech-edit',{folder:original.folder,revision:original.edit_revision,index,
            action:'edit',text:row.text,speaker:id,translation:original.translations?.[row.id||`s${index+1}`]||''});
          adding=false;editing=false;onSave(saved);
        }else{adding=false;editing=false;onSave({...original,speaker_names:names,speaker_options:[...speakers,id]});}
      }catch(e){feedback.textContent=e.message;}
      finally{publishing=false;name.disabled=false;}
    };
    name.onkeydown=e=>{if(e.key==='Enter'){e.preventDefault();create();}if(e.key==='Escape'&&!publishing){e.preventDefault();cancel();}};
    name.onblur=()=>{if(adding&&!publishing){if(name.value.trim())create();else cancel();}};
    const assignment=document.createElement('label');assignment.className='speaker-assignment';assignment.title='Назначить участника только этой реплике';
    assignment.append(select);
    add.hidden=compact;
    holder.append(assignment,add,name,feedback);return holder;
  };
  window.editSpeechReply = function(original, index, video, onSave){
    openReplyEditor(original, original.segments[index], index, null, video, onSave);
  };
  window.editSpeechGap = function(original, gap, video, onSave){
    openReplyEditor(original, {id:gap.id, start:gap.start, end:gap.end, text:'', speaker:'unknown'},
                    null, gap, video, onSave);
  };
  function openReplyEditor(original, row, index, gap, video, onSave){
    if(editing)return;
    const dialog=document.createElement('dialog');dialog.className='reply-editor vd-dialog';dialog.setAttribute('aria-labelledby','reply-editor-title');
    dialog.innerHTML=`<form><div class="reply-editor-toolbar"><h2 id="reply-editor-title">Правка реплики</h2><div class="actions"><button class="vd-button vd-button--primary" type="submit">Сохранить</button><button type="button" class="vd-button cancel">Отмена</button></div></div><div class="reply-editor-body"><p class="bounds"></p><p>Исправьте текст и участника. Чтобы разделить реплику, поставьте курсор в тексте на границе второй части и нажмите «Разделить по курсору».</p><label>Текст первой части<textarea class="vd-textarea" name="left" required></textarea></label><label>Перевод первой части<textarea class="vd-textarea" name="translation"></textarea></label><label>Участник<select class="vd-select" name="speaker"></select></label><button type="button" class="vd-button vd-button--secondary split">Разделить по курсору</button><div class="second" hidden><h3>Вторая часть</h3><label>Текст второй части<textarea class="vd-textarea" name="right"></textarea></label><label>Перевод второй части<textarea class="vd-textarea" name="rightTranslation"></textarea></label><p>При разделении перевод остаётся в первой части. Перенесите нужный текст во вторую вручную.</p><label>Участник второй части<select class="vd-select" name="rightSpeaker"></select></label><p>Выберите момент смены участника внутри исходной реплики. Обе части сохранят её общий интервал.</p><label>Граница времени<input class="vd-input boundary" type="text" aria-label="Время разделения" placeholder="02:32:40"></label><input class="vd-range split-range" type="range" step="0.01" aria-label="Граница разделения внутри реплики"><button type="button" class="vd-button vd-button--secondary from-video">Взять позицию видео</button> <button type="button" class="vd-button vd-button--secondary preview">Послушать перед границей</button><p class="ranges"></p></div><p class="error" role="status"></p></div></form>`;
    const form=dialog.querySelector('form'), left=form.elements.left, right=form.elements.right;
    const firstSpeaker=form.elements.speaker, secondSpeaker=form.elements.rightSpeaker;
    const boundary=dialog.querySelector('.boundary'), range=dialog.querySelector('.split-range');
    const error=dialog.querySelector('.error');let splitting=false, saving=false;
    const times=document.createElement('div');times.innerHTML='<label>Начало, секунды<input class="vd-input" name="startTime" type="number" min="0" step="0.001" required></label><label>Конец, секунды<input class="vd-input" name="endTime" type="number" min="0" step="0.001" required></label>';
    dialog.querySelector('.bounds').after(times);form.elements.startTime.value=Number(row.start.toFixed(3));form.elements.endTime.value=Number(row.end.toFixed(3));
    // end=-1: the model gave no end. The field starts empty; left empty, the reply keeps no end.
    const openEnd=row.end<0,endField=form.elements.endTime;
    if(openEnd){endField.value='';endField.required=false;endField.placeholder='не определён';}
    const speakers=original.speaker_options||[...new Set(original.segments.map(s=>s.speaker))];
    for(const select of [firstSpeaker,secondSpeaker]){select.replaceChildren(...speakers.map(s=>option(s,original.speaker_names?.[s]||s)));select.value=row.speaker;}
    const addedNames={};
    for(const target of [firstSpeaker,secondSpeaker]){
      const controls=document.createElement('div'),add=document.createElement('button'),input=document.createElement('input');
      controls.className='dialog-speaker-controls';target.after(controls);controls.append(target);
      add.type='button';add.className='vd-button vd-button--compact';add.textContent='+ Участник';add.setAttribute('aria-label','Добавить участника');
      input.className='vd-input';input.name='newSpeaker_'+target.name;input.maxLength=100;input.placeholder='Имя нового участника';input.setAttribute('aria-label','Имя нового участника');input.hidden=true;
      const create=()=>{const name=input.value.trim();if(!name){error.textContent='Введите имя нового участника.';return;}const id='speaker_'+crypto.randomUUID().replaceAll('-','');addedNames[id]=name;for(const select of [firstSpeaker,secondSpeaker])select.append(option(id,name));target.value=id;input.value='';input.hidden=true;add.hidden=false;error.textContent='';target.focus();};
      add.onclick=()=>{if(input.hidden){input.hidden=false;input.focus();add.textContent='Добавить';}else{create();add.textContent='+ Участник';}};
      input.onkeydown=e=>{if(e.key==='Enter'){e.preventDefault();e.stopPropagation();create();add.textContent='+ Участник';}if(e.key==='Escape'){e.preventDefault();e.stopPropagation();input.value='';input.hidden=true;add.textContent='+ Участник';target.focus();}};
      controls.append(add,input);
    }
    left.value=row.text;
    form.elements.translation.value=original.translations?.[row.id || `s${index+1}`] || '';
    form.elements.translation.parentElement.hidden=true;
    form.elements.rightTranslation.parentElement.hidden=true;
    dialog.querySelector('.second p').hidden=true;
    if(gap){
      // A gap has no recognized text yet: the user supplies it and the interval becomes a real reply.
      dialog.querySelector('#reply-editor-title').textContent='Заполнение участка без таймкодов';
      dialog.querySelector('.reply-editor-body>p:nth-of-type(2)').textContent=
        'Модель не смогла определить время реплик на этом участке. Введите текст вручную — он станет обычной репликой с таймкодами.';
      dialog.querySelector('.bounds').textContent=`Участок без таймкодов: ${stamp(row.start)}–${stamp(row.end)}`;
      dialog.querySelector('.split').hidden=true;
    } else {
      dialog.querySelector('.bounds').textContent=openEnd?`Исходная реплика: с ${stamp(row.start)}, конец не определён. Укажите конец, если знаете его, или оставьте поле пустым.`:`Исходная реплика: ${stamp(row.start)}–${stamp(row.end)}`;
      // A split needs a boundary between two real times.
      dialog.querySelector('.split').hidden=openEnd;
      if(openEnd)dialog.querySelector('.reply-editor-body>p:nth-of-type(2)').textContent='Исправьте текст и участника. Разделить реплику можно после того, как указан и сохранён её конец.';
    }
    range.min=row.start;range.max=row.end;
    const current=video.currentTime;
    range.value=current>row.start&&current<row.end?current:(row.start+row.end)/2;
    const exactStamp=s=>{const seconds=Math.floor(s);return stamp(seconds)+(s-seconds>0.0001?(s-seconds).toFixed(2).slice(1):'');};
    function updateBoundary(){boundary.value=exactStamp(Number(range.value));dialog.querySelector('.ranges').textContent=`Первая: ${exactStamp(row.start)}–${boundary.value} · Вторая: ${boundary.value}–${exactStamp(row.end)}`;}
    updateBoundary();range.oninput=updateBoundary;
    boundary.onchange=()=>{const value=boundary.value.trim();const parts=value.split(':').map(Number);const at=/^\d{2,}:[0-5]\d:[0-5]\d(?:\.\d+)?$/.test(value)?parts[0]*3600+parts[1]*60+parts[2]:NaN;if(!Number.isFinite(at)||at<=row.start||at>=row.end){error.textContent='Укажите время ЧЧ:ММ:СС внутри исходной реплики';return;}range.value=at;error.textContent='';updateBoundary();};
    dialog.querySelector('.split').onclick=()=>{const pos=left.selectionStart;if(pos<=0||pos>=left.value.length){error.textContent='Поставьте курсор между текстами двух частей';left.focus();return;}right.value=left.value.slice(pos).trim();left.value=left.value.slice(0,pos).trim();splitting=true;right.required=true;dialog.querySelector('.second').hidden=false;dialog.querySelector('.split').hidden=true;error.textContent='';right.focus();};
    dialog.querySelector('.from-video').onclick=()=>{const at=video.currentTime;if(at<=row.start||at>=row.end){error.textContent='Позиция видео должна быть внутри исходной реплики';return;}range.value=at;updateBoundary();error.textContent='';};
    dialog.querySelector('.preview').onclick=()=>{video.currentTime=Math.max(row.start,Number(range.value)-2);video.play().catch(e=>error.textContent=e.message);};
    const initial=new URLSearchParams(new FormData(form)).toString();
    const opener=document.activeElement;
    const dirty=()=>splitting||Object.keys(addedNames).length>0||new URLSearchParams(new FormData(form)).toString()!==initial;
    const mayClose=async()=>!saving&&(!dirty()||await window.confirmDiscard('Правки реплики ещё не сохранены. Их можно сохранить, вернувшись к редактированию.'));
    dialog.querySelector('.cancel').onclick=async()=>{if(await mayClose())dialog.close();};
    dialog.addEventListener('cancel',async e=>{e.preventDefault();if(await mayClose())dialog.close();});
    const beforeUnload=e=>{if(dirty()){e.preventDefault();e.returnValue='';}};
    window.addEventListener('beforeunload',beforeUnload);
    dialog.addEventListener('close',()=>{editing=false;window.removeEventListener('beforeunload',beforeUnload);dialog.remove();opener?.focus();});
    form.onsubmit=async e=>{e.preventDefault();if(saving)return;const payload=gap?{folder:original.folder,revision:original.edit_revision,action:'resolve',unresolved_id:gap.id,text:left.value,speaker:firstSpeaker.value,translation:form.elements.translation.value,start:Number(form.elements.startTime.value),end:Number(form.elements.endTime.value)}:{folder:original.folder,revision:original.edit_revision,index,action:splitting?'split':'edit',text:left.value,speaker:firstSpeaker.value,translation:form.elements.translation.value};if(!splitting&&!gap){payload.start=Number(form.elements.startTime.value);payload.end=openEnd&&!endField.value?-1:Number(endField.value);if(openEnd&&payload.start===Number(row.start.toFixed(3)))payload.start=row.start;}if(splitting){boundary.onchange();if(error.textContent)return;payload.at=Number(range.value);payload.right_text=right.value;payload.right_speaker=secondSpeaker.value;payload.right_translation=form.elements.rightTranslation.value;}saving=true;dialog.setAttribute('aria-busy','true');form.querySelector('[type=submit]').disabled=true;error.textContent='Сохраняем…';try{if(Object.keys(addedNames).length)await post('/api/speech-names',{folder:original.folder,speaker_names:{...original.speaker_names,...addedNames}});const saved=await post('/api/speech-edit',payload);onSave(saved);dialog.close();}catch(e){error.textContent=e.message;}finally{saving=false;dialog.setAttribute('aria-busy','false');form.querySelector('[type=submit]').disabled=false;}};
    editing=true;document.body.append(dialog);dialog.showModal();left.focus();
  }
  function option(value,label){const o=document.createElement('option');o.value=value;o.textContent=label;return o;}
})();
