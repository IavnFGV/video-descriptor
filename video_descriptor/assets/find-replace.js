/* Find and replace in the transcript of the open recording.
   Matches are painted with the CSS Custom Highlight API, so a search never re-renders the reply list.
   Replacements go through speech-edit.js: one /api/speech-edit action=replace per command, with the
   shown revision, the shared history (↶/↷) and the HTTP audit. Search text stays in the page. */
(() => {
  const feed=document.getElementById('speech-feed');
  if(!feed||window.transcriptFind)return;
  const tools=document.querySelector('#stage-speech .subtitle-tools');
  const supported=typeof Highlight==='function'&&Boolean(globalThis.CSS?.highlights);
  const all=supported?new Highlight():null,current=supported?new Highlight():null;
  if(supported){current.priority=1;CSS.highlights.set('vd-find',all);CSS.highlights.set('vd-find-current',current);}
  const icon=path=>'<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="'+path+'"/></svg>';
  const bar=document.createElement('div');
  bar.className='find-bar';bar.id='transcript-find';bar.setAttribute('role','search');bar.setAttribute('aria-label','Поиск по расшифровке');bar.hidden=true;
  bar.innerHTML='<div class="find-bar-row vd-actions">'+
    '<input id="find-query" class="vd-input find-input" type="text" aria-label="Найти в расшифровке" placeholder="Найти" autocomplete="off" spellcheck="false">'+
    '<span id="find-count" class="find-count" role="status" aria-live="polite"></span>'+
    '<button type="button" class="vd-button vd-button--quiet vd-button--compact find-icon" data-find="prev" aria-label="Предыдущее совпадение" title="Предыдущее (Shift+Enter)">'+icon('m18 15-6-6-6 6')+'</button>'+
    '<button type="button" class="vd-button vd-button--quiet vd-button--compact find-icon" data-find="next" aria-label="Следующее совпадение" title="Следующее (Enter)">'+icon('m6 9 6 6 6-6')+'</button>'+
    '<label class="find-option"><input id="find-case" type="checkbox" class="vd-check"> Учитывать регистр</label>'+
    '<label class="find-option"><input id="find-word" type="checkbox" class="vd-check"> Целое слово</label>'+
    '<button type="button" class="vd-button vd-button--quiet vd-button--compact" data-find="toggle" aria-expanded="false" aria-controls="find-replace-row" title="Ctrl+H">Замена</button>'+
    '<button type="button" class="vd-button vd-button--quiet vd-button--compact find-icon find-close" data-find="close" aria-label="Закрыть поиск" title="Закрыть (Esc)">'+icon('M6 6l12 12M18 6 6 18')+'</button>'+
    '</div><div id="find-replace-row" class="find-bar-row vd-actions" hidden>'+
    '<input id="find-replacement" class="vd-input find-input" type="text" aria-label="Заменить на" placeholder="Заменить на" autocomplete="off" spellcheck="false">'+
    '<button type="button" class="vd-button vd-button--compact" data-find="replace" title="Enter в поле замены">Заменить</button>'+
    '<button type="button" class="vd-button vd-button--compact" data-find="replace-all">Заменить все</button>'+
    '<span id="find-result" class="vd-help" role="status" aria-live="polite"></span></div>';
  const openButton=document.createElement('button');
  openButton.type='button';openButton.id='transcript-find-open';openButton.className='vd-button vd-button--quiet vd-button--compact find-open';
  openButton.textContent='Найти';openButton.title='Найти и заменить в расшифровке (Ctrl+F, Ctrl+H)';openButton.setAttribute('aria-keyshortcuts','Control+F');
  if(tools){tools.append(openButton);tools.after(bar);}else feed.before(bar);
  const $=selector=>bar.querySelector(selector);
  const query=$('#find-query'),replacement=$('#find-replacement'),count=$('#find-count'),result=$('#find-result');
  const caseBox=$('#find-case'),wordBox=$('#find-word'),replaceRow=$('#find-replace-row'),toggle=$('[data-find=toggle]');
  const replaceButtons=[$('[data-find=replace]'),$('[data-find=replace-all]')];
  let matches=[],index=-1,anchor=null,opener=null,busy=false,frame=0;

  // Case-insensitive search also treats ё as е; «Учитывать регистр» compares exactly.
  // Folding keeps every UTF-16 position, so offsets in the folded text are offsets in the reply.
  const fold=text=>Array.from(text,ch=>{const low=ch.toLowerCase();return low.length===ch.length?low:ch;}).join('').replaceAll('ё','е');
  const isWord=ch=>Boolean(ch)&&/[\p{L}\p{N}_]/u.test(ch);
  const replyOf=element=>Number(element.closest('[data-speech-index]')?.dataset.speechIndex);
  const replyTexts=()=>[...feed.querySelectorAll('[data-speech-index] .subtitle-original')].filter(node=>node.checkVisibility?.()!==false);
  function search(){
    const needle=caseBox.checked?query.value:fold(query.value),found=[];
    if(!needle)return found;
    for(const element of replyTexts()){
      const text=element.textContent,hay=caseBox.checked?text:fold(text);
      for(let at=hay.indexOf(needle);at>=0;){
        const end=at+needle.length;
        if(wordBox.checked&&(isWord(text[at-1])||isWord(text[end]))){at=hay.indexOf(needle,at+1);continue;}
        found.push({element,reply:replyOf(element),start:at,end});at=hay.indexOf(needle,end);
      }
    }
    return found;
  }
  function rangeFor(match){
    const range=document.createRange(),walker=document.createTreeWalker(match.element,NodeFilter.SHOW_TEXT);
    let offset=0,started=false;
    for(let node=walker.nextNode();node;node=walker.nextNode()){
      const length=node.data.length;
      if(!started&&match.start<=offset+length){range.setStart(node,match.start-offset);started=true;}
      if(started&&match.end<=offset+length){range.setEnd(node,match.end-offset);return range;}
      offset+=length;
    }
    return range;
  }
  function paint(){
    if(supported){all.clear();current.clear();}
    matches.forEach((match,i)=>{match.range??=rangeFor(match);if(supported)(i===index?current:all).add(match.range);});
    count.textContent=!query.value?'':matches.length?(index+1)+' из '+matches.length:'Нет совпадений';
    for(const button of bar.querySelectorAll('[data-find=prev],[data-find=next]'))button.disabled=matches.length<1;
    const editable=replyTexts().some(element=>window.replyTextEditable?.(element));
    for(const button of replaceButtons){button.disabled=busy||!editable||!matches.length;}
    if(!editable&&!replaceRow.hidden&&!result.textContent)result.textContent='Замена доступна, когда расшифровка готова.';
  }
  function reveal(){
    const match=matches[index];if(!match)return;
    // Auto-follow would pull the list back to the video; a search pauses it like a manual scroll.
    window.recordingUI?.pauseLink?.();
    const follow=document.getElementById('follow');if(follow)follow.checked=false;
    if(!supported){const selection=getSelection();selection.removeAllRanges();selection.addRange(match.range);}
    const rect=match.range.getBoundingClientRect(),box=feed.getBoundingClientRect();
    if(rect.top<box.top+8||rect.bottom>box.bottom-8)feed.scrollTop+=rect.top-box.top-feed.clientHeight/3;
    const page=feed.getBoundingClientRect();if(page.bottom<0||page.top>innerHeight)feed.scrollIntoView({block:'nearest'});
  }
  // The current match follows the place in the transcript: the first match at or after it.
  function refresh(scroll=false){
    matches=search();
    const at=anchor?matches.findIndex(match=>match.reply>anchor.reply||match.reply===anchor.reply&&match.start>=anchor.offset):0;
    index=matches.length?(at<0?0:at):-1;
    paint();if(scroll)reveal();
  }
  function move(step){
    if(!matches.length)return;
    index=(index+step+matches.length)%matches.length;
    anchor={reply:matches[index].reply,offset:matches[index].start};
    paint();reveal();
  }
  // Polling, saves and inline editors replace reply nodes; highlights follow on the next frame.
  new MutationObserver(()=>{if(bar.hidden||frame)return;frame=requestAnimationFrame(()=>{frame=0;if(!bar.hidden)refresh();});})
    .observe(feed,{childList:true,subtree:true,characterData:true});
  document.addEventListener('recording-selection',()=>{anchor=null;result.textContent='';});

  function selectedText(){
    const active=document.activeElement;
    if(active?.matches?.('.quick-reply-editor textarea')&&active.selectionEnd>active.selectionStart)return active.value.slice(active.selectionStart,active.selectionEnd);
    const selection=getSelection();
    return selection&&!selection.isCollapsed&&feed.contains(selection.anchorNode)?selection.toString():'';
  }
  function open(withReplace){
    if(bar.hidden){
      opener=document.activeElement;result.textContent='';
      const disclosure=feed.closest('details');if(disclosure)disclosure.open=true;
      // Without a current match the search starts from the first reply in view, not the top.
      const top=feed.getBoundingClientRect().top,first=replyTexts().find(element=>element.getBoundingClientRect().bottom>top);
      if(!anchor&&first)anchor={reply:replyOf(first),offset:0};
    }
    const picked=selectedText();
    if(picked&&!picked.includes('\n')&&picked.length<=200)query.value=picked;
    bar.hidden=false;replaceRow.hidden=!withReplace;toggle.setAttribute('aria-expanded',String(withReplace));
    const field=withReplace&&query.value?replacement:query;field.focus();field.select();
    refresh(true);
  }
  function close(){
    if(bar.hidden)return;
    bar.hidden=true;matches=[];index=-1;if(supported){all.clear();current.clear();}
    const target=opener?.isConnected&&opener.checkVisibility?.()!==false?opener:openButton;
    opener=null;target.focus({preventScroll:true});
  }
  const plural=(n,one,few,many)=>n%10===1&&n%100!==11?one:n%10>=2&&n%10<=4&&(n%100<12||n%100>14)?few:many;
  async function replace(everything){
    if(busy||!matches.length)return;
    if(matches[index])anchor={reply:matches[index].reply,offset:matches[index].start};
    busy=true;bar.setAttribute('aria-busy','true');result.textContent='Сохраняем…';paint();
    try{
      // A reply still saving after its field lost focus finishes first; an open edit is never overwritten.
      if(window.settleReplyEdit&&!await window.settleReplyEdit())throw Error('Сначала сохраните или отмените правку реплики. Замена не выполнена.');
      refresh();
      const chosen=everything?matches:matches.slice(index,index+1),groups=new Map();
      if(!chosen.length)throw Error('Совпадений больше нет.');
      for(const match of chosen){if(!groups.has(match.element))groups.set(match.element,[]);groups.get(match.element).push(match);}
      const items=[];let skipped=0;
      for(const [element,list] of groups){
        let text=element.textContent;
        for(const match of [...list].reverse())text=text.slice(0,match.start)+replacement.value+text.slice(match.end);
        if(text.trim())items.push({element,text});else skipped++;
      }
      if(!items.length)throw Error('Реплика не может остаться пустой. Замена не выполнена.');
      const total=items.reduce((sum,item)=>sum+groups.get(item.element).length,0);
      const last=chosen[chosen.length-1];
      anchor={reply:last.reply,offset:last.start+replacement.value.length};
      await window.replaceReplyTexts(items);
      refresh(!everything);
      const n=items.length;
      result.textContent='Заменено в '+n+' '+plural(n,'реплике','репликах','репликах')+
        (everything?' ('+total+' '+plural(total,'совпадение','совпадения','совпадений')+')':'')+
        (skipped?'. Пропущено: '+skipped+' — реплика осталась бы пустой':'')+'. Отменить — «↶ Отменить».';
    }catch(error){result.textContent=error.message;refresh();}
    finally{busy=false;bar.removeAttribute('aria-busy');paint();}
  }

  bar.addEventListener('click',event=>{
    const action=event.target.closest('[data-find]')?.dataset.find;
    if(action==='next')move(1);else if(action==='prev')move(-1);else if(action==='close')close();
    else if(action==='replace')replace(false);else if(action==='replace-all')replace(true);
    else if(action==='toggle'){const show=replaceRow.hidden;replaceRow.hidden=!show;toggle.setAttribute('aria-expanded',String(show));result.textContent='';paint();if(show)replacement.focus();}
  });
  query.addEventListener('input',()=>{result.textContent='';refresh(true);});
  for(const box of [caseBox,wordBox])box.addEventListener('change',()=>refresh(true));
  bar.addEventListener('keydown',event=>{
    if(event.isComposing)return;
    if(event.key==='Escape'){event.preventDefault();event.stopPropagation();close();return;}
    if(event.key!=='Enter'||event.altKey)return;
    if(event.target===query){event.preventDefault();move(event.shiftKey?-1:1);}
    else if(event.target===replacement&&!event.shiftKey){event.preventDefault();replace(false);}
  });
  openButton.addEventListener('click',()=>open(false));

  function modalOpen(){try{return Boolean(document.querySelector('dialog:modal'));}catch(_error){return Boolean(document.querySelector('dialog[open]'));}}
  // Ctrl+F / Ctrl+H by key position (А / Р in the Russian layout); only over a visible transcript.
  window.addEventListener('keydown',event=>{
    if(event.isComposing||event.altKey||event.metaKey)return;
    if(event.key==='F3'&&!event.ctrlKey&&!bar.hidden){event.preventDefault();move(event.shiftKey?-1:1);return;}
    if(!event.ctrlKey||event.shiftKey||!['KeyF','KeyH'].includes(event.code))return;
    if(!document.body.classList.contains('has-recording')||modalOpen())return;
    if(feed.closest('section')?.checkVisibility?.()===false)return;
    event.preventDefault();event.stopPropagation();open(event.code==='KeyH');
  },true);
  window.transcriptFind={open,close,refresh:()=>refresh(),state:()=>({open:!bar.hidden,count:matches.length,index,query:query.value})};
})();
