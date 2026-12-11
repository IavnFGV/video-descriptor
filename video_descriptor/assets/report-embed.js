/* Reuse the saved Markdown editor inside the recording workspace. */
(() => {
  document.body.classList.add('vd-embedded');
  const style = document.createElement('style');
  style.textContent = `body,body:has(>.vd-global-nav){margin:0!important;padding:0!important;background:var(--vd-surface);max-width:none!important;width:100%;box-sizing:border-box}.notes-toolbar [data-notes-view=model],.vd-global-nav,.watch-pane,body>a,body>h1,body>p,#rename-lecture,#title-form,#title-status{display:none!important}.workspace{display:block!important}.read-pane{margin:0!important}#personal-notes{border:0;box-shadow:none;margin:0;padding:0 var(--vd-space-1) var(--vd-space-1)}html{background:var(--vd-surface)}#personal-preview{max-height:calc(var(--host-h,100vh) - 300px);min-height:120px;overflow:auto;scrollbar-gutter:stable}.CodeMirror-scroll{max-height:calc(var(--host-h,100vh) - 340px)}#personal-preview>*{max-width:100%}#outline-group{margin-top:0}`;
  document.head.append(style);
  // The workspace frame follows the editor height, so short or empty material leaves no blank pane.
  // Inner limits use the host window height, never the frame's own vh, to avoid a resize loop.
  const hostHeight = () => document.documentElement.style.setProperty('--host-h', parent.innerHeight + 'px');
  hostHeight(); parent.addEventListener('resize', hostHeight);
  const fitFrame = () => window.frameElement?.style.setProperty('--frame-fit', Math.ceil(document.body.getBoundingClientRect().height) + 'px');
  new ResizeObserver(fitFrame).observe(document.body);
  const player = parent.document.getElementById('process-video');
  window.reportPlayer = player;
  const localPlayer = document.getElementById('video');
  localPlayer?.removeAttribute('src'); localPlayer?.querySelectorAll('track').forEach(track => track.remove()); localPlayer?.load();
  window.seekTo = time => {
    if(parent.recordingUI){parent.recordingUI.seek(time);return;}
    parent.document.getElementById('follow').checked = false;
    const seek = () => { player.currentTime = Math.min(time, Number.isFinite(player.duration) ? player.duration : time); };
    if (player.readyState === 0) { player.addEventListener('loadedmetadata', seek, {once:true}); player.preload = 'auto'; player.load(); }
    else seek();
  };
  document.addEventListener('wheel',()=>parent.recordingUI?.pauseLink(),{passive:true});
  document.addEventListener('touchmove',()=>parent.recordingUI?.pauseLink(),{passive:true});
  document.addEventListener('keydown',event=>{if(['PageDown','PageUp','ArrowDown','ArrowUp','Home','End',' '].includes(event.key)&&!event.target.closest('textarea,input,.CodeMirror'))parent.recordingUI?.pauseLink();});
  // Playback shortcuts reach the shared player while writing notes; the workspace owns their meaning.
  window.addEventListener('keydown', event => parent.playbackControls?.handle(event), true);
  // Preview headings are rebuilt after Markdown edits; handle their buttons by delegation.
  document.addEventListener('click', event => {
    const button = event.target.closest?.('button[data-time]');
    if (!button) return;
    const time = Number(button.dataset.time);
    if (Number.isFinite(time) && time >= 0) window.seekTo(time);
  });
  window.addEventListener('keydown', event => {
    if (event.key === 'Escape') (parent.document.getElementById('recording-notes') || parent.document.getElementById('tab-notes')).focus();
  });
})();
