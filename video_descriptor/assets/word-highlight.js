/* Highlights the word being spoken with the CSS Custom Highlight API; reply markup is never changed.
   Works only with genuine word times from the model (snapshot.word_times, /api/speech-words). Displayed
   text is matched to the recognised words of the reply under the playhead; a word that cannot be
   matched for certain is not highlighted. Word times are never derived from the time of a reply. */
(() => {
  const feed=document.getElementById('speech-feed'),player=document.getElementById('process-video');
  if(!feed||!player||window.wordHighlight)return;
  // Without the API the module stays silent: no request, no listeners.
  if(typeof Highlight!=='function'||!globalThis.CSS?.highlights)return;
  const EPS=0.001, HOLD=0.25, MAX_PAIRS=250000, NONE=[];
  const highlight=new Highlight();
  highlight.priority=-1; // search matches (0 and 1) stay on top
  CSS.highlights.set('vd-word',highlight);

  // Case, ё/е and punctuation do not change which word it is.
  const norm=text=>text.normalize('NFKC').toLowerCase().replaceAll('ё','е').replace(/[^\p{L}\p{M}\p{N}]+/gu,'');
  // A recognised word may contain spaces («10 000»); every part remembers its word.
  function parts(text,word){
    const out=[];
    for(const found of text.matchAll(/\S+/gu)){const value=norm(found[0]);if(value)out.push({value,word,start:found.index,end:found.index+found[0].length});}
    return out;
  }
  /* Pairs shown token -> spoken token. Equal sequences match one to one. After an edit only pairs present in
     every longest common subsequence are kept: if «да» could be either of two spoken «да», neither is used.
     When less than half of the shown words were recognised there, the reply is treated as rewritten. */
  function align(shown,spoken){
    const n=shown.length,m=spoken.length,pairs=new Map();
    if(!n||!m)return pairs;
    if(n===m&&shown.every((item,i)=>item.value===spoken[i].value)){shown.forEach((_item,i)=>pairs.set(i,i));return pairs;}
    if(n*m>MAX_PAIRS)return pairs;
    const width=m+1,head=new Uint32Array((n+1)*width),tail=new Uint32Array((n+1)*width);
    for(let i=1;i<=n;i++)for(let j=1;j<=m;j++)head[i*width+j]=shown[i-1].value===spoken[j-1].value?head[(i-1)*width+j-1]+1:Math.max(head[(i-1)*width+j],head[i*width+j-1]);
    for(let i=n-1;i>=0;i--)for(let j=m-1;j>=0;j--)tail[i*width+j]=shown[i].value===spoken[j].value?tail[(i+1)*width+j+1]+1:Math.max(tail[(i+1)*width+j],tail[i*width+j+1]);
    const best=tail[0];
    if(best*2<n)return pairs;
    const levels=new Map();
    for(let i=0;i<n;i++)for(let j=0;j<m;j++){
      if(shown[i].value!==spoken[j].value||head[i*width+j]+1+tail[(i+1)*width+j+1]!==best)continue;
      const level=head[i*width+j];levels.set(level,levels.has(level)?null:[i,j]);
    }
    for(const pair of levels.values())if(pair)pairs.set(pair[0],pair[1]);
    return pairs;
  }
  // First position in an ascending list whose key is greater than value.
  function after(list,value,key){let low=0,high=list.length;while(low<high){const mid=(low+high)>>1;if(key(list[mid])<=value)low=mid+1;else high=mid;}return low;}

  let token=null,folder='',speech=NONE,words=null,loading=false,failed=false;
  let order=null,reach=null;     // replies with genuine bounds by start, and the furthest end so far
  let reply=null;                // {index,from,until,marks}: the mapped reply under the playhead
  let from=0,until=0;            // the painted state stays valid inside [from, until)
  let shown=null,frame=0;

  function paint(mark){
    if(shown===mark)return;
    shown=mark;highlight.clear();if(mark)highlight.add(mark.range);
  }
  function reset(){reply=null;from=until=0;paint(null);}
  function buildOrder(){
    order=[];
    speech.forEach((row,index)=>{if(Number.isFinite(row.start)&&Number.isFinite(row.end)&&row.start>=0&&row.end>row.start)order.push({index,start:row.start,end:row.end});});
    order.sort((a,b)=>a.start-b.start||a.index-b.index);
    let far=-1;reach=order.map(item=>far=Math.max(far,item.end));
  }
  // The earliest listed reply containing the time, as the active reply; a boundary belongs to the next one.
  function replyAt(time){
    const at=after(order,time,item=>item.start);let found=null;
    for(let i=at-1;i>=0&&reach[i]>time;i--)if(order[i].end>time&&(!found||order[i].index<found.index))found=order[i];
    return {found,next:order[at]?.start??Infinity};
  }
  function mapReply(item){
    const marks=[],element=feed.querySelector('[data-speech-index="'+item.index+'"] .subtitle-original'),node=element?.firstChild;
    // An open inline editor has no text element; only a plain text reply is mapped.
    if(node?.nodeType===Node.TEXT_NODE&&element.childNodes.length===1){
      const inside=[];
      for(let i=after(words,item.start-EPS,word=>word[0]);i<words.length&&words[i][0]<=item.end+EPS;i++)if(words[i][1]<=item.end+EPS)inside.push(words[i]);
      const spoken=inside.flatMap((word,i)=>parts(word[2],i)),tokens=parts(node.data,-1),spans=new Map();
      for(const [i,j] of align(tokens,spoken)){
        const span=spans.get(spoken[j].word);
        if(span){span.first=Math.min(span.first,i);span.last=Math.max(span.last,i);span.count++;}
        else spans.set(spoken[j].word,{first:i,last:i,count:1});
      }
      const sizes=new Map();for(const part of spoken)sizes.set(part.word,(sizes.get(part.word)||0)+1);
      inside.forEach((word,i)=>{
        const span=spans.get(i),mark={start:word[0],end:word[1],range:null};
        // All parts of a word must be found side by side; unmatched words still end the previous highlight.
        if(span&&span.count===sizes.get(i)&&span.last-span.first+1===span.count){
          mark.range=document.createRange();mark.range.setStart(node,tokens[span.first].start);mark.range.setEnd(node,tokens[span.last].end);
        }
        marks.push(mark);
      });
    }
    return {...item,marks};
  }
  function update(){
    if(!token||!words){paint(null);return;}
    const time=player.currentTime;
    if(time>=from&&time<until)return;
    if(!order)buildOrder();
    const {found,next}=replyAt(time);
    if(!found){
      // Between replies: nothing until the next reply starts or the playhead moves back.
      reply=null;from=time;until=next;paint(null);return;
    }
    if(reply?.index!==found.index)reply=mapReply(found);
    const marks=reply.marks,at=after(marks,time,mark=>mark.start),mark=marks[at-1],following=marks[at]?.start??Infinity;
    const limit=Math.min(reply.end,next,following);
    // A short gap between two words keeps the last one, so the highlight does not flicker.
    const last=mark?following-mark.end<=HOLD?following:mark.end:0;
    if(mark&&time<last){from=time;until=Math.min(limit,last);paint(mark.range?mark:null);}
    else{from=time;until=limit;paint(null);}
  }
  // Frames run only during playback of a recording that has word times.
  function tick(){frame=0;update();if(token&&words&&!player.paused&&!player.ended)schedule();}
  function schedule(){if(!frame)frame=requestAnimationFrame(tick);}
  async function load(){
    if(!token||words||loading||failed)return;
    const wanted=token;loading=true;
    try{
      const response=await fetch('/api/speech-words?'+new URLSearchParams({folder}),{cache:'no-store'});
      if(!response.ok)throw Error();
      const value=await response.json();
      if(wanted===token){words=value.words;reset();schedule();}
    }catch(_error){if(wanted===token)failed=true;/* An optional aid: without it the transcript works as before. */}
    finally{loading=false;if(wanted!==token&&!player.paused)void load();}
  }
  function wake(){if(!token)return;if(words)schedule();else void load();}
  function choose(value,name){
    if(value===token&&name===folder)return;
    token=value;folder=name;words=null;failed=false;reset();
    if(token&&(!player.paused||player.currentTime>0))void load();
  }
  document.addEventListener('recording-snapshot',event=>{
    const snapshot=event.detail.snapshot;
    speech=snapshot.speech||NONE;order=null;
    choose(snapshot.word_times||null,snapshot.folder);
  });
  document.addEventListener('recording-selection',()=>{speech=NONE;order=null;choose(null,'');});
  for(const type of ['play','playing','timeupdate','seeked'])player.addEventListener(type,wake);
  player.addEventListener('emptied',reset);
  // Polling, saves, undo and the inline editor replace reply nodes: map the reply again on the next frame.
  new MutationObserver(()=>{if(!token||!words)return;reset();schedule();}).observe(feed,{childList:true,subtree:true});
  window.wordHighlight={align:(a,b)=>[...align(parts(a,-1),parts(b,-1))],state:()=>({available:Boolean(token),loaded:words?.length??0,reply:reply?.index??-1,word:shown?.range?.toString()??''}),update};
})();
