/* «Мои заметки»: the user's notes and bookmarks attached to transcript fragments (#25).
   Not the generated «Конспект»: separate file, API and list. The module reads the selection, never changes
   reply nodes, and keeps quotes and note text out of storage and logs. Contract: design-system/CONTRACTS.md. */
(() => {
  const feed=document.getElementById('speech-feed');
  if(!feed||window.fragmentNotes)return;
  const tools=document.querySelector('#stage-speech .subtitle-tools');
  const KEY='F9';
  const clock=s=>{s=Math.max(0,Math.floor(s));return [Math.floor(s/3600),Math.floor(s/60)%60,s%60].map(n=>String(n).padStart(2,'0')).join(':');};
  const make=(tag,className,text)=>{const node=document.createElement(tag);if(className)node.className=className;if(text!==undefined)node.textContent=text;return node;};
  const button=(text,className='')=>{const node=make('button','vd-button '+className,text);node.type='button';return node;};

  let snapshot=null,state=null,loadedKey='',request=0,editor=null,confirming=false,pointerDown=false,frame=0;

  // Icon and count keep the toolbar on one line; the name and tooltip say what it is.
  const toggle=button('','vd-button--quiet vd-button--compact fragment-notes-open'),total=make('span');
  const svg=document.createElementNS('http://www.w3.org/2000/svg','svg'),shape=document.createElementNS('http://www.w3.org/2000/svg','path');
  for(const [name,value] of Object.entries({viewBox:'0 0 24 24',width:16,height:16,fill:'none',stroke:'currentColor','stroke-width':2,'stroke-linejoin':'round','aria-hidden':'true'}))svg.setAttribute(name,value);
  shape.setAttribute('d','M6 3h12v18l-6-4.5L6 21Z');svg.append(shape);toggle.append(svg,total);
  toggle.id='fragment-notes-open';toggle.hidden=true;toggle.title='Мои заметки и закладки к этой записи';
  toggle.setAttribute('aria-expanded','false');toggle.setAttribute('aria-controls','fragment-notes');
  const feedback=make('span','vd-help');feedback.id='fragment-notes-feedback';feedback.setAttribute('role','status');
  const panel=make('section','fragment-notes');panel.id='fragment-notes';panel.hidden=true;panel.setAttribute('aria-labelledby','fragment-notes-heading');
  const head=make('div','fragment-notes-head'),heading=make('h3','','Мои заметки'),close=button('Закрыть','vd-button--quiet vd-button--compact');
  heading.id='fragment-notes-heading';close.id='fragment-notes-close';head.append(heading,close);
  const problem=make('p','vd-error');problem.setAttribute('role','alert');problem.hidden=true;
  const empty=make('p','hint'),list=make('ul','fragment-notes-list');
  panel.append(head,problem,empty,list);
  if(tools){tools.append(toggle,feedback);tools.after(panel);}else feed.before(toggle,feedback,panel);
  // The action floats beside a selection; a reply's click-to-edit keeps working under it.
  const action=button('Заметка','vd-button--compact fragment-note-action');
  action.id='fragment-note-action';action.hidden=true;action.title='Добавить заметку к выделенному тексту ('+KEY+')';
  action.setAttribute('aria-keyshortcuts',KEY);feed.after(action);

  const ready=()=>Boolean(snapshot?.has_ready_transcript);
  function modalOpen(){try{return Boolean(document.querySelector('dialog:modal'));}catch(_error){return Boolean(document.querySelector('dialog[open]'));}}
  const rowIndex=node=>Number(node.closest('[data-speech-index]')?.dataset.speechIndex);

  async function api(url,options){
    const response=await fetch(url,{...options,cache:'no-store'}),value=await response.json().catch(()=>({}));
    if(!response.ok)throw Object.assign(Error(value.error||'Не удалось выполнить действие с заметкой'),{status:response.status});
    return value;
  }
  const fetchState=folder=>api('/api/fragment-notes?'+new URLSearchParams({folder}));
  async function load(){
    const folder=snapshot?.folder,mine=++request;
    if(!folder)return;
    try{const value=await fetchState(folder);if(mine===request&&snapshot?.folder===folder)apply(value);}
    catch(_error){if(mine===request){loadedKey='';problem.textContent='Не удалось загрузить заметки. Закройте и снова откройте список.';problem.hidden=false;}}
  }
  function apply(value){
    // A reply about another version must not replace the list of the shown one.
    if(value.folder!==snapshot?.folder)return;
    request++;state=value;paint();
  }

  function paint(){
    const notes=state?.notes||[];
    toggle.hidden=!ready()&&!notes.length;
    total.textContent=notes.length||'';toggle.setAttribute('aria-label','Мои заметки'+(notes.length?': '+notes.length:''));
    problem.hidden=!state?.damaged.length;
    if(!problem.hidden)problem.textContent='Файл заметок одной из версий расшифровки повреждён и не показан. Он сохранён без изменений.';
    empty.hidden=Boolean(notes.length);
    empty.textContent='Выделите текст в расшифровке и нажмите «Заметка» или '+KEY+'. Заметки хранятся вместе с записью и не меняют расшифровку и конспект.';
    const focused=list.contains(document.activeElement)?document.activeElement.dataset.key:null;
    list.replaceChildren(...notes.map(row));
    if(focused)(list.querySelector('[data-key="'+focused+'"]')||toggle).focus({preventScroll:true});
  }
  function row(note){
    const item=make('li','fragment-note'),time=clock(note.time);item.dataset.noteId=note.id;
    const jump=button('','vd-button--quiet fragment-note-jump');jump.dataset.key='jump-'+note.id;jump.title='Перейти к '+time;
    jump.append(make('span','fragment-note-time',time),make('span','fragment-note-quote',note.quote));
    jump.onclick=()=>{feedback.textContent='';window.recordingUI?.showReply(note.reply,note.time);};
    const body=make('div','fragment-note-body');
    body.append(note.text?make('p','fragment-note-text',note.text):make('p','vd-help','Закладка'));
    const mark=note.outdated?make('p','fragment-note-outdated'):null;
    if(mark){
      const badge=make('span','vd-status','Устарела');badge.dataset.tone='warning';
      mark.append(badge,make('span','vd-help','В показанной расшифровке этой цитаты на прежнем месте нет. Переход — по сохранённому времени.'));
    }
    const actions=make('div','vd-actions'),edit=button(note.text?'Изменить':'Добавить текст','vd-button--quiet vd-button--compact'),remove=button('Удалить','vd-button--quiet vd-button--compact');
    edit.dataset.key='edit-'+note.id;remove.dataset.key='delete-'+note.id;
    edit.setAttribute('aria-label',(note.text?'Изменить заметку ':'Добавить текст к закладке ')+time);remove.setAttribute('aria-label',(note.text?'Удалить заметку ':'Удалить закладку ')+time);
    edit.onclick=()=>openEditor({note});remove.onclick=()=>confirmDelete(note);
    actions.append(edit,remove);body.append(actions);if(mark)body.append(mark);item.append(jump,body);return item;
  }
  function show(open){
    panel.hidden=!open;toggle.setAttribute('aria-expanded',String(open));
    if(open){void load();close.focus({preventScroll:true});}else toggle.focus({preventScroll:true});
    dispatchEvent(new Event('resize')); // The shell fits the reply list to the window.
  }
  toggle.onclick=()=>show(panel.hidden);close.onclick=()=>show(false);
  panel.addEventListener('keydown',event=>{if(event.key==='Escape'){event.preventDefault();event.stopPropagation();show(false);}});

  // Selected original text, reply by reply; speaker names, times and translations never enter a quote.
  function selection(){
    const field=document.activeElement;
    if(field?.matches?.('.quick-reply-editor textarea')&&feed.contains(field))
      return {field,parts:field.selectionEnd>field.selectionStart&&field.value.slice(field.selectionStart,field.selectionEnd).trim()
        ?[{index:rowIndex(field),quote:field.value.slice(field.selectionStart,field.selectionEnd).trim()}]:[]};
    const chosen=document.getSelection(),parts=[];
    if(!chosen?.rangeCount||chosen.isCollapsed)return {parts};
    const range=chosen.getRangeAt(0);
    if(!range.intersectsNode(feed))return {parts};
    for(const node of feed.querySelectorAll('[data-speech-index] .subtitle-original')){
      if(!range.intersectsNode(node)||node.checkVisibility?.()===false)continue;
      const part=document.createRange();part.selectNodeContents(node);
      if(part.compareBoundaryPoints(Range.START_TO_START,range)<0)part.setStart(range.startContainer,range.startOffset);
      if(part.compareBoundaryPoints(Range.END_TO_END,range)>0)part.setEnd(range.endContainer,range.endOffset);
      const quote=part.toString().trim();if(quote)parts.push({index:rowIndex(node),quote});
    }
    return {parts:parts.sort((a,b)=>a.index-b.index),range};
  }
  function place(){
    frame=0;
    const picked=!ready()||pointerDown||modalOpen()||!feed.checkVisibility?.()?{parts:[]}:selection();
    if(!picked.parts.length){action.hidden=true;return;}
    const box=feed.getBoundingClientRect();
    const rects=picked.field?[picked.field.closest('.quick-reply-editor').getBoundingClientRect()]
      :[...picked.range.getClientRects()].filter(rect=>rect.width&&rect.bottom>box.top&&rect.top<box.bottom);
    const anchor=rects.at(-1);
    if(!anchor||anchor.bottom<box.top||anchor.top>box.bottom){action.hidden=true;return;}
    action.hidden=false;
    const size=action.getBoundingClientRect(),gap=4,below=anchor.bottom+gap;
    action.style.left=Math.max(gap,Math.min(anchor.right-(picked.field?size.width:0),innerWidth-size.width-2*gap))+'px';
    action.style.top=Math.max(gap,below+size.height>innerHeight?anchor.top-size.height-gap:below)+'px';
  }
  const schedule=()=>{if(!frame)frame=requestAnimationFrame(place);};
  for(const type of ['selectionchange','select','keyup','focusin','focusout'])document.addEventListener(type,schedule);
  document.addEventListener('pointerdown',event=>{if(event.target!==action){pointerDown=true;schedule();}},true);
  for(const type of ['pointerup','pointercancel'])document.addEventListener(type,()=>{pointerDown=false;setTimeout(schedule);},true);
  document.addEventListener('scroll',schedule,{capture:true,passive:true});window.addEventListener('resize',schedule);
  new MutationObserver(schedule).observe(feed,{childList:true,subtree:true});
  // Keep the selection and the open reply field until the click has read them.
  action.addEventListener('pointerdown',event=>event.preventDefault());action.addEventListener('mousedown',event=>event.preventDefault());

  async function start(){
    if(editor||!ready())return;
    let {parts,field}=selection();
    feedback.textContent='';
    const index=parts.length?null:field?rowIndex(field):document.activeElement?.closest?.('#speech-feed [data-speech-index]')
      ?rowIndex(document.activeElement):window.recordingUI?.replyIndexAt(document.getElementById('process-video').currentTime);
    // An edited reply is saved first, as when its field loses focus: a note quotes stored text only.
    if(field){field.blur();}
    if(window.settleReplyEdit&&!await window.settleReplyEdit()){feedback.textContent='Сначала сохраните или отмените правку реплики.';return;}
    if(!parts.length&&index>=0&&snapshot?.speech[index])parts=[{index,quote:snapshot.speech[index].text}];
    const replies=parts.map(part=>({id:snapshot?.speech[part.index]?.id,quote:part.quote}));
    if(!replies.length||replies.some(part=>!part.id)){feedback.textContent='Выделите текст расшифровки.';return;}
    openEditor({replies,time:snapshot.speech[parts[0].index].start,index:parts[0].index});
  }
  action.onclick=()=>void start();

  function openEditor({note=null,replies=null,time=note?.time,index=null}){
    if(editor)return;
    const folder=snapshot.folder,quote=note?note.quote:replies.map(part=>part.quote).join('\n'),opener=document.activeElement;
    const dialog=make('dialog','vd-dialog fragment-note-dialog');dialog.setAttribute('aria-labelledby','fragment-note-heading');
    const form=make('form'),title=make('h2','',note?'Заметка':'Новая заметка'),cite=make('blockquote','fragment-note-cite',quote);title.id='fragment-note-heading';
    const label=make('label','vd-field','Текст заметки'),input=make('textarea','vd-textarea'),hint=make('p','vd-help','Без текста получится закладка.');
    input.rows=4;input.maxLength=20000;input.value=note?.text||'';hint.id='fragment-note-hint';input.setAttribute('aria-describedby',hint.id);label.append(input);
    const error=make('p','vd-error');error.setAttribute('role','alert');
    const actions=make('div','vd-actions'),save=button('Сохранить','vd-button--primary'),cancel=button('Отмена');save.type='submit';actions.append(save,cancel);
    form.append(title,make('p','fragment-note-time',clock(time)),cite,label,hint,error,actions);dialog.append(form);
    let saving=false,saved=false,original=input.value;
    const dirty=()=>!saved&&input.value.trim()!==original.trim();
    const leave=async()=>{
      if(saving)return false;
      if(dirty()&&!await window.confirmDiscard('Текст заметки ещё не сохранён. Закрыть без сохранения?'))return false;
      dialog.close();return true;
    };
    const unload=event=>{if(dirty()){event.preventDefault();event.returnValue='';}};
    window.addEventListener('beforeunload',unload);
    editor={dirty,leave};
    dialog.oncancel=event=>{event.preventDefault();void leave();};cancel.onclick=()=>void leave();
    input.onkeydown=event=>{if(event.key==='Enter'&&(event.ctrlKey||event.metaKey)&&!event.isComposing){event.preventDefault();form.requestSubmit();}};
    dialog.onclose=()=>{
      editor=null;window.removeEventListener('beforeunload',unload);dialog.remove();
      const target=note?list.querySelector('[data-key="edit-'+note.id+'"]'):feed.querySelector('[data-speech-index="'+index+'"] .subtitle-original[tabindex]');
      (target||(opener?.isConnected&&opener!==document.body&&opener!==action?opener:toggle)).focus({preventScroll:true});
    };
    form.onsubmit=async event=>{
      event.preventDefault();if(saving)return;
      saving=true;save.disabled=cancel.disabled=true;input.readOnly=true;error.textContent='';dialog.setAttribute('aria-busy','true');
      try{
        if(state?.folder!==folder)state=await fetchState(folder);
        const value=await api('/api/fragment-notes',{method:'POST',headers:{'Content-Type':'application/json'},
          body:JSON.stringify({folder,revision:state.revision,text:input.value,...(note?{action:'edit',id:note.id}:{action:'create',replies})})});
        saved=true;apply(value);dialog.close();
        feedback.textContent=note?'Заметка сохранена.':input.value.trim()?'Заметка добавлена.':'Закладка добавлена.';
      }catch(exc){error.textContent=exc.status===409?await conflict():exc.message;}
      finally{saving=false;save.disabled=cancel.disabled=false;input.readOnly=false;dialog.removeAttribute('aria-busy');}
    };
    // The typed text stays; the next «Сохранить» uses the refreshed revision after the user has seen what changed.
    async function conflict(){
      try{
        const value=await fetchState(folder);
        state=value;if(value.folder===snapshot?.folder)paint();
        if(!note)return 'Заметки изменились в другом окне. Список обновлён — нажмите «Сохранить» ещё раз.';
        const current=value.notes.find(item=>item.id===note.id);
        if(!current)return 'Эта заметка удалена в другом окне. Скопируйте текст, если он нужен.';
        if(current.text===original)return 'Другие заметки изменились в другом окне. Нажмите «Сохранить» ещё раз.';
        original=current.text;
        return 'Эту заметку изменили в другом окне. Сейчас в ней: «'+(current.text||'без текста')+'». «Сохранить» заменит этот текст вашим.';
      }catch(_error){return 'Заметки изменились в другом окне, а обновить список не удалось. Текст не потерян — попробуйте сохранить ещё раз.';}
    }
    document.body.append(dialog);dialog.showModal();input.focus();input.setSelectionRange(input.value.length,input.value.length);
  }
  function confirmDelete(note){
    if(confirming||editor)return;
    confirming=true;
    const dialog=make('dialog','vd-dialog'),title=make('h2','',note.text?'Удалить заметку?':'Удалить закладку?');title.id='fragment-note-delete-heading';dialog.setAttribute('aria-labelledby',title.id);
    const actions=make('div','vd-actions'),cancel=button('Отмена'),remove=button('Удалить','vd-button--danger'),error=make('p','vd-error');error.setAttribute('role','alert');
    actions.append(cancel,remove);
    dialog.append(title,make('p','fragment-note-time',clock(note.time)),make('p','fragment-note-cite',note.text||note.quote),make('p','vd-help','Расшифровка не изменится. Отменить удаление нельзя.'),error,actions);
    let folder=snapshot.folder,busy=false;
    cancel.onclick=()=>{if(!busy)dialog.close();};dialog.oncancel=event=>{if(busy)event.preventDefault();};
    dialog.onclose=()=>{confirming=false;dialog.remove();(list.querySelector('[data-key="delete-'+note.id+'"]')||close).focus({preventScroll:true});};
    remove.onclick=async()=>{
      busy=true;cancel.disabled=remove.disabled=true;error.textContent='';
      try{
        apply(await api('/api/fragment-notes',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({action:'delete',folder,revision:state.revision,id:note.id})}));
        busy=false;dialog.close();feedback.textContent=note.text?'Заметка удалена.':'Закладка удалена.';
      }catch(exc){
        error.textContent=exc.message;
        if(exc.status===409){await load();const current=state?.notes.find(item=>item.id===note.id);
          error.textContent=current?'Заметки изменились в другом окне. Сейчас в этой: «'+(current.text||'без текста')+'». Удалить можно повторным нажатием.':'Эта заметка уже удалена в другом окне.';}
      }finally{busy=false;cancel.disabled=remove.disabled=false;}
    };
    document.body.append(dialog);dialog.showModal();cancel.focus();
  }

  document.addEventListener('recording-snapshot',event=>{
    snapshot=event.detail.snapshot;
    // A saved reply edit or another version can make a quote outdated, or bring it back.
    const key=[snapshot.folder,snapshot.speech_edit_revision,Boolean(snapshot.has_ready_transcript)].join('|');
    if(key===loadedKey)return;
    loadedKey=key;if(state&&state.folder!==snapshot.folder)state=null;
    paint();void load();
  });
  document.addEventListener('recording-selection',()=>{
    snapshot=null;state=null;loadedKey='';request++;action.hidden=true;feedback.textContent='';paint();
    if(editor&&!editor.dirty())void editor.leave();
  });
  // A function key is free in both layouts and works inside the reply field, where Tab moves between replies.
  window.addEventListener('keydown',event=>{
    if(event.key!==KEY||event.ctrlKey||event.altKey||event.metaKey||event.shiftKey||event.repeat||event.isComposing||modalOpen())return;
    if(!ready()||feed.checkVisibility?.()===false)return;
    event.preventDefault();event.stopPropagation();void start();
  },true);
  window.fragmentNotes={dirty:()=>Boolean(editor?.dirty()),mayLeave:async()=>!editor||await editor.leave(),start,state:()=>state};
})();
