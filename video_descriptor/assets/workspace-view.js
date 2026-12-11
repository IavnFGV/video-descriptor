/* Presentation preferences only. Never owns recordings, jobs or editor state. */
(() => {
  // Motion: the OS setting (prefers-reduced-motion) or the in-app «Анимации» switch turns it off everywhere.
  // CSS reads data-motion=off on the root; scripts ask vdMotion.allowed() before animating or smooth scrolling.
  // Kept apart from the workspace preferences: «Восстановить вид по умолчанию» does not touch it.
  const MOTION_KEY='video-descriptor:ui:motion', reduce=window.matchMedia?.('(prefers-reduced-motion: reduce)');
  function motionEnabled(){
    try{return JSON.parse(localStorage.getItem(MOTION_KEY))?.enabled!==false;}
    catch(_error){return true;/* Unavailable storage or invalid JSON: motion on, the OS setting still applies. */}
  }
  function applyMotion(){
    const enabled=motionEnabled();
    if(enabled)delete document.documentElement.dataset.motion;else document.documentElement.dataset.motion='off';
    for(const input of document.querySelectorAll('input[data-motion-toggle]'))input.checked=enabled;
    for(const note of document.querySelectorAll('[data-motion-system-note]'))note.hidden=!reduce?.matches;
  }
  if(!window.vdMotion){
    window.vdMotion={
      enabled:motionEnabled,
      allowed:()=>motionEnabled()&&!reduce?.matches,
      set(enabled){
        try{localStorage.setItem(MOTION_KEY,JSON.stringify({version:1,enabled:Boolean(enabled)}));}catch(_error){}
        applyMotion();
      }
    };
    applyMotion();
    window.addEventListener('storage',event=>{if(event.key===MOTION_KEY||event.key===null)applyMotion();});
    reduce?.addEventListener?.('change',applyMotion);
    document.addEventListener('DOMContentLoaded',()=>{
      applyMotion();
      document.addEventListener('change',event=>{if(event.target.matches?.('input[data-motion-toggle]'))window.vdMotion.set(event.target.checked);});
    });
  }
  if(new URLSearchParams(location.search).get('embedded')==='1')return;
  // Page transitions: transitions.css opts full shell pages in; here they are skipped without motion, and the clicked
  // record's thumbnail and the recording's video share the name vd-media (one element per page, only while navigating).
  // A recording loads after its first frame, so a video that is not shown yet grows from the thumbnail once it appears.
  const MORPH_KEY='video-descriptor:ui:morph';
  let morphNamed=null;
  function recordingJob(url){try{const target=new URL(url,location.href);return target.pathname==='/create'?target.searchParams.get('job'):null;}catch(_error){return null;}}
  // The recording page rewrites ?job= to its folder after loading; the job it was opened for is kept here.
  const openedJob=recordingJob(location.href);
  function morphTarget(job){
    if(!job)return null;
    const element=location.pathname==='/create'?(openedJob===job?document.getElementById('process-video'):null)
      :document.querySelector('.job[data-job="'+CSS.escape(job)+'"] .job-thumb');
    const box=element?.checkVisibility()&&element.getBoundingClientRect();
    return box&&box.width&&box.height&&box.bottom>0&&box.top<innerHeight?element:null;
  }
  function nameMorph(element,transition){
    morphNamed=element;element.style.viewTransitionName='vd-media';
    transition.finished.finally(()=>{if(morphNamed===element){element.style.viewTransitionName='';morphNamed=null;}});
  }
  function growFrom(element,from){
    const to=element.getBoundingClientRect(), style=getComputedStyle(document.documentElement);
    const value=style.getPropertyValue('--vd-duration-slow').trim(), duration=parseFloat(value)*(value.endsWith('ms')?1:1000);
    if(!window.vdMotion.allowed()||!duration||!to.width||!to.height)return;
    const start=`translate(${from[0]-to.left}px,${from[1]-to.top}px) scale(${from[2]/to.width},${from[3]/to.height})`;
    element.animate([{transformOrigin:'0 0',transform:start},{transformOrigin:'0 0',transform:'none'}],{duration,easing:style.getPropertyValue('--vd-ease-standard').trim()});
  }
  window.addEventListener('pageswap',event=>{
    const transition=event.viewTransition;if(!transition)return;
    if(!window.vdMotion.allowed()){transition.skipTransition();return;}
    const destination=event.activation?.entry?.url, here=location.pathname==='/create'?openedJob:null, there=destination&&recordingJob(destination);
    const library=destination&&['/','/output/'].includes(new URL(destination).pathname);
    const job=there&&!here?there:here&&library?here:null, element=morphTarget(job);
    if(!element)return;
    const box=element.getBoundingClientRect();
    nameMorph(element,transition);
    try{sessionStorage.setItem(MORPH_KEY,JSON.stringify({job,from:[box.left,box.top,box.width,box.height]}));}catch(_error){}
  });
  window.addEventListener('pagereveal',event=>{
    if(morphNamed){morphNamed.style.viewTransitionName='';morphNamed=null;}
    let saved=null;
    try{saved=JSON.parse(sessionStorage.getItem(MORPH_KEY));sessionStorage.removeItem(MORPH_KEY);}catch(_error){}
    const transition=event.viewTransition;if(!transition)return;
    if(!window.vdMotion.allowed()){transition.skipTransition();return;}
    if(!saved?.job||!Array.isArray(saved.from))return;
    const element=morphTarget(saved.job);
    if(element){nameMorph(element,transition);return;}
    const deadline=performance.now()+1000;
    const wait=()=>{const found=morphTarget(saved.job);if(found)growFrom(found,saved.from);else if(performance.now()<deadline)requestAnimationFrame(wait);};
    requestAnimationFrame(wait);
  });
  const KEY='video-descriptor:ui:workspace', root=document.documentElement;
  const defaults=()=>({version:1,layout:'side',display:'replies',textSize:'normal',panels:{video:true,transcript:true,speakers:true,translation:false,notes:false,article:false,technical:false}});
  function read(){
    const value=defaults();
    try{
      const saved=JSON.parse(localStorage.getItem(KEY));
      if(saved?.version!==1)return value;
      if(['side','stacked'].includes(saved.layout))value.layout=saved.layout;
      if(['replies','paragraphs'].includes(saved.display))value.display=saved.display;
      if(['normal','large'].includes(saved.textSize))value.textSize=saved.textSize;
      for(const key of Object.keys(value.panels))if(typeof saved.panels?.[key]==='boolean')value.panels[key]=saved.panels[key];
    }catch(_error){/* Unavailable storage or invalid JSON: safe in-memory defaults. */}
    return value;
  }
  let state=read(), pendingState=null, menu, content, summary, rail, tablist;
  function selectTab(value,keepTarget=false){
    // Legacy multi-panel requests fall back to the transcript tab.
    if(value==='all')value='transcript';
    if(!keepTarget)delete root.dataset.workspaceTarget;
    root.dataset.workspaceTab=value;
    if(!tablist)return;
    for(const tab of tablist.querySelectorAll('[role="tab"]')){
      const selected=tab.id==='workspace-tab-'+value;
      tab.setAttribute('aria-selected',String(selected));tab.tabIndex=selected?0:-1;
    }
    document.getElementById('workspace-tab-panel').setAttribute('aria-labelledby','workspace-tab-'+value);
  }
  function apply(){
    root.dataset.workspaceLayout=state.layout;root.dataset.transcriptDisplay=state.display;root.dataset.transcriptSize=state.textSize;
    for(const [key,value] of Object.entries(state.panels))root.setAttribute('data-view-'+key,String(value));
    if(menu){
      for(const input of menu.querySelectorAll('[data-panel]'))input.checked=state.panels[input.dataset.panel];
      for(const input of menu.querySelectorAll('[name="workspace-layout"]'))input.checked=input.value===state.layout;
      for(const input of menu.querySelectorAll('[name="transcript-display"]'))input.checked=input.value===state.display;
      for(const input of menu.querySelectorAll('[name="transcript-size"]'))input.checked=input.value===state.textSize;
    }
    const expand=document.getElementById('expand-player');
    if(expand){expand.textContent=state.layout==='stacked'?'Вернуть сбоку':'Развернуть наверх';expand.setAttribute('aria-pressed',String(state.layout==='stacked'));}
    const tabs=['notes','article'].map(kind=>document.getElementById('material-tab-'+kind)).filter(Boolean);
    const selected=tabs.find(tab=>tab.getAttribute('aria-selected')==='true');
    const focusable=selected||tabs[0];
    for(const tab of tabs)tab.tabIndex=tab===focusable?0:-1;
  }
  function save(){pendingState=null;try{localStorage.setItem(KEY,JSON.stringify(state));}catch(_error){}apply();}
  function route(params){
    const material=params.get('material'),stage=params.get('stage');
    const current=document.getElementById('material-tab-article')?.getAttribute('aria-selected')==='true'?'article':'notes';
    const target=['notes','article'].includes(material)?material:params.get('report')||stage==='notes'?current:null;
    if(target){root.dataset.workspaceTarget=target;selectTab(target,true);}
    else if(stage==='speech')selectTab('transcript');
    else selectTab('transcript');
    apply();
  }
  function reset(){state.layout='side';state.display='replies';state.textSize='normal';state.panels.video=true;state.panels.speakers=true;save();}
  // One controller on all full pages; preferences apply when a recording is opened.
  function place(){
    if(!menu||!menu.open)return;
    const rect=summary.getBoundingClientRect(),railRect=menu.parentElement.getBoundingClientRect();
    const width=content.offsetWidth||320;
    // A narrow vertical rail opens the panel beside it; a wide row opens it below.
    const vertical=menu.parentElement.classList.contains('vd-global-nav')&&railRect.width<=280&&railRect.height>railRect.width;
    let left=vertical?railRect.right+8:rect.left, top=rect.bottom+4;
    const viewportWidth=document.documentElement.clientWidth;
    if(left+width>viewportWidth-8)left=Math.max(8,viewportWidth-width-8);
    content.style.left=left+'px';
    content.style.top=Math.max(8,top)+'px';
    const height=content.offsetHeight;
    if(top+height>window.innerHeight-8)content.style.top=Math.max(8,window.innerHeight-height-8)+'px';
    content.style.visibility='visible';
  }
  function track(){window.addEventListener('resize',place);window.addEventListener('scroll',place,true);}
  function untrack(){window.removeEventListener('resize',place);window.removeEventListener('scroll',place,true);}
  function syncOpen(){
    if(menu.open){place();track();}else untrack();
  }
  // Runs in the head, before stylesheet/DOM rendering: no secondary-panel flash.
  apply();
  window.workspaceView={reset,refresh:apply,route,setPanel(key,value){if(key in state.panels&&typeof value==='boolean'){state.panels[key]=value;save();}},setLayout(value){if(['side','stacked'].includes(value)){state.layout=value;save();}},
    setDisplay(value){if(['replies','paragraphs'].includes(value)){state.display=value;save();}},setTextSize(value){if(['normal','large'].includes(value)){state.textSize=value;save();}}};
  function focusedWorkspace(){return document.getElementById('workspace-tab-panel')?.contains(document.activeElement)&&!tablist?.contains(document.activeElement);}
  window.addEventListener('storage',event=>{if(event.key===KEY||event.key===null){
    const next=read();if(focusedWorkspace()){pendingState=next;return;}pendingState=null;state=next;apply();
  }});
  document.addEventListener('focusout',()=>{if(pendingState)setTimeout(()=>{
    if(pendingState&&!focusedWorkspace()){state=pendingState;pendingState=null;apply();}
  },0);});
  document.addEventListener('DOMContentLoaded',()=>{
    menu=document.createElement('details');menu.id='workspace-view-menu';menu.className='workspace-view-menu';
    summary=document.createElement('summary');summary.textContent='Вид';menu.append(summary);
    content=document.createElement('div');content.className='workspace-view-content';menu.append(content);
    content.style.left='8px';content.style.top='8px';content.style.visibility='hidden';
    const panels=document.createElement('fieldset'),legend=document.createElement('legend');legend.textContent='Показывать';panels.append(legend);
    // Retired panel flags remain in v1 storage/API, but materials are always available through tabs.
    const labels={video:'Видео',speakers:'Участники'};
    for(const [key,title] of Object.entries(labels)){
      const label=document.createElement('label'),input=document.createElement('input');input.type='checkbox';input.dataset.panel=key;
      input.addEventListener('change',()=>window.workspaceView.setPanel(key,input.checked));
      label.append(input,document.createTextNode(title));panels.append(label);
    }
    const layouts=document.createElement('fieldset'),layoutLegend=document.createElement('legend');layoutLegend.textContent='Расположение видео';layouts.append(layoutLegend);
    for(const [value,title] of [['side','Слева от материала'],['stacked','Над материалом']]){
      const label=document.createElement('label'),input=document.createElement('input');input.type='radio';input.name='workspace-layout';input.value=value;
      input.addEventListener('change',()=>{if(input.checked)window.workspaceView.setLayout(value);});
      label.append(input,document.createTextNode(title));layouts.append(label);
    }
    // Presentation of the transcript only: replies stay separate elements for editing, highlights and find.
    const reading=(legendText,name,items,set)=>{
      const group=document.createElement('fieldset'),title=document.createElement('legend');title.textContent=legendText;group.append(title);
      for(const [value,label] of items){
        const row=document.createElement('label'),input=document.createElement('input');input.type='radio';input.name=name;input.value=value;
        input.addEventListener('change',()=>{if(input.checked)set(value);});
        row.append(input,document.createTextNode(label));group.append(row);
      }
      return group;
    };
    const display=reading('Показ','transcript-display',[['replies','Реплики'],['paragraphs','Абзацы']],value=>window.workspaceView.setDisplay(value));
    const size=reading('Размер текста','transcript-size',[['normal','Обычный'],['large','Крупный']],value=>window.workspaceView.setTextSize(value));
    const motion=document.createElement('fieldset'),motionLegend=document.createElement('legend');motionLegend.textContent='Интерфейс';motion.append(motionLegend);
    const motionLabel=document.createElement('label'),motionInput=document.createElement('input');motionInput.type='checkbox';motionInput.id='view-motion';motionInput.dataset.motionToggle='';
    motionLabel.append(motionInput,document.createTextNode('Анимации'));
    const motionNote=document.createElement('p');motionNote.className='vd-help';motionNote.dataset.motionSystemNote='';motionNote.textContent='Анимации отключены в настройках системы.';
    motion.append(motionLabel,motionNote);
    const restore=document.createElement('button');restore.type='button';restore.className='vd-button vd-button--quiet';restore.textContent='Восстановить вид по умолчанию';restore.onclick=reset;
    content.append(panels,layouts,display,size,motion,restore);
    motionInput.checked=motionEnabled();motionNote.hidden=!reduce?.matches;
    // Common chrome adopts this entry; the old navigation is a fallback container.
    const navigation=document.querySelector('.vd-global-nav')||document.querySelector('.sidebar nav');
    if(!navigation)return;
    rail=navigation;navigation.append(menu);
    const workspace=document.querySelector('.studio-layout');
    if(workspace){
      tablist=document.getElementById('workspace-tabs');
      if(tablist){
        const tabs=[...tablist.querySelectorAll('[role="tab"]')];
        route(new URLSearchParams(location.search));
        for(const [index,tab] of tabs.entries()){
          tab.addEventListener('click',()=>{
            const value=tab.id.slice('workspace-tab-'.length);
            if(['notes','article'].includes(value)){
              if(!window.recordingUI?.selectMaterial(value))return;
              root.dataset.workspaceTarget=value;selectTab(value,true);
            }else selectTab(value);
            apply();
          });
          tab.addEventListener('keydown',event=>{
            const next=event.key==='Home'?0:event.key==='End'?tabs.length-1:event.key==='ArrowRight'?(index+1)%tabs.length:event.key==='ArrowLeft'?(index+tabs.length-1)%tabs.length:-1;
            if(next<0)return;event.preventDefault();tabs[next].click();if(tabs[next].getAttribute('aria-selected')==='true')tabs[next].focus();
          });
        }
      }
      // Retain legacy runtime IDs without obsolete hide-all or hidden-material hints.
      const empty=document.createElement('p');empty.id='workspace-view-empty';empty.hidden=true;
      workspace.before(empty);
      const hint=document.createElement('p');hint.id='workspace-material-hint';hint.hidden=true;
      document.querySelector('.material-tabs')?.after(hint);
    }
    // The open attribute changes before the details toggle event, so the panel is placed in time.
    new MutationObserver(syncOpen).observe(menu,{attributes:true,attributeFilter:['open']});
    menu.addEventListener('keydown',event=>{if(event.key==='Escape'){menu.open=false;summary.focus();event.stopPropagation();}});
    document.addEventListener('click',event=>{if(menu.open&&!menu.contains(event.target))menu.open=false;});
    apply();
    document.dispatchEvent(new Event('workspace-view-ready'));
  });
})();
