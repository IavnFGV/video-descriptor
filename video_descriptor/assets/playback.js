/* Playback transport for proofreading: shortcuts, speed and rewind on resume.
   Owns no recording, transcript or editor state; it only drives the shared player. */
(() => {
  const player=document.getElementById('process-video');
  if(!player||window.playbackControls)return;
  const RATES=[0.75,1,1.25,1.5,1.75,2], KEY='video-descriptor:ui:playback', STEP=5, REWIND=1.5;
  const validRate=value=>Number.isFinite(value)&&value>=0.25&&value<=4;
  function readRate(){
    try{const saved=JSON.parse(localStorage.getItem(KEY));if(saved?.version===1&&validRate(saved.rate))return saved.rate;}
    catch(_error){/* Unavailable storage or invalid JSON: the default speed. */}
    return 1;
  }
  let rate=readRate();
  const button=document.createElement('button');
  button.type='button';button.id='playback-rate';button.className='vd-button vd-button--quiet vd-button--compact';
  button.title='Нажмите, чтобы сменить скорость. Ctrl+Shift+, — медленнее, Ctrl+Shift+. — быстрее';
  document.querySelector('#shared-player .player-actions')?.prepend(button);
  function paint(){
    // Short visible label keeps the player toolbar on one line; the name says what it is.
    const label=rate.toLocaleString('ru-RU')+'×';
    button.textContent=label;button.setAttribute('aria-label','Скорость '+label);
  }
  // defaultPlaybackRate survives a new source; the speed also follows the player's own menu.
  function setRate(value,store=true){
    if(!validRate(value))return;
    rate=value;player.defaultPlaybackRate=value;player.playbackRate=value;player.preservesPitch=true;paint();
    if(store)try{localStorage.setItem(KEY,JSON.stringify({version:1,rate:value}));}catch(_error){}
  }
  setRate(rate,false);
  player.addEventListener('ratechange',()=>{if(player.playbackRate!==rate)setRate(player.playbackRate);});
  window.addEventListener('storage',event=>{if(event.key===KEY)setRate(readRate(),false);});
  const slower=()=>setRate([...RATES].reverse().find(value=>value<rate-0.001)??RATES[0]);
  const faster=()=>setRate(RATES.find(value=>value>rate+0.001)??RATES[RATES.length-1]);
  button.addEventListener('click',()=>setRate(RATES.find(value=>value>rate+0.001)??RATES[0]));

  // After a pause, resume a little earlier to catch the last words. A seek in between cancels it.
  let resumeFrom=null;
  player.addEventListener('pause',()=>{resumeFrom=player.ended?null:player.currentTime;});
  player.addEventListener('seeking',()=>{if(resumeFrom!==null&&Math.abs(player.currentTime-resumeFrom)>0.25)resumeFrom=null;});
  player.addEventListener('emptied',()=>{resumeFrom=null;});
  player.addEventListener('play',()=>{
    const from=resumeFrom;resumeFrom=null;
    if(from!==null&&Math.abs(player.currentTime-from)<=0.25&&from>0)player.currentTime=Math.max(0,from-REWIND);
  });

  // Shortcuts are transport only: they leave follow-the-video, editors and focus as they are.
  const ready=()=>document.body.classList.contains('has-recording')&&Boolean(player.currentSrc||player.getAttribute('src'));
  function release(){const follow=document.getElementById('follow');if(follow)follow.checked=false;}
  function moveTo(time,play=false){
    release();
    const move=()=>{
      const end=Number.isFinite(player.duration)?player.duration:time;
      player.currentTime=Math.max(0,Math.min(time,end));
      if(play)player.play().catch(()=>{});
    };
    if(!player.readyState){player.addEventListener('loadedmetadata',move,{once:true});player.preload='auto';player.load();}else move();
  }
  function toggle(){release();if(player.paused)player.play().catch(()=>{});else player.pause();}
  function replay(){
    // The reply being read or edited comes first; otherwise the one under the playhead.
    const row=document.activeElement?.closest?.('#speech-feed [data-speech-index]');
    const index=row?Number(row.dataset.speechIndex):window.recordingUI?.replyIndexAt?.(player.currentTime);
    const start=window.recordingUI?.replyStart?.(index);
    if(Number.isFinite(start)&&start>=0)moveTo(start,true);
  }
  const actions={
    Space:{plain:toggle,shift:replay},
    Comma:{plain:()=>moveTo((player.currentTime||0)-STEP),shift:slower,repeat:true},
    Period:{plain:()=>moveTo((player.currentTime||0)+STEP),shift:faster,repeat:true}
  };
  function modalOpen(){try{return Boolean(document.querySelector('dialog:modal'));}catch(_error){return Boolean(document.querySelector('dialog[open]'));}}
  // Ctrl with Space, comma or period; key positions, so the Russian layout (Б, Ю) works too.
  // AltGr arrives as Ctrl+Alt and is left alone.
  function handle(event){
    const action=actions[event.code];
    if(!action||!event.ctrlKey||event.altKey||event.metaKey||event.isComposing)return false;
    if(!ready())return false;
    event.preventDefault();event.stopPropagation();
    // Behind a modal dialog nothing plays, and Ctrl+Space must not press its focused button either.
    if(modalOpen())return true;
    if(event.repeat&&!(action.repeat&&!event.shiftKey))return true;
    (event.shiftKey?action.shift:action.plain)();
    return true;
  }
  window.addEventListener('keydown',handle,true);
  window.playbackControls={handle,setRate,rates:RATES.slice()};
})();
