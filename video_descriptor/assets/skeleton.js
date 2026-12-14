/* Skeleton rows for the first load of a list or feed (design-system/foundation.css, .vd-skeleton).
   begin(container, {kind: 'record'|'reply', rows, region}) marks the region aria-busy at once and draws the
   placeholders only after a short delay, so a fast response never flashes them. The placeholders are aria-hidden
   and silent. end(container) removes them on success and on error alike. The caller decides when a load is a
   first load: content that is already shown must never be replaced by placeholders. Without motion the rows are
   static (the shared CSS stops the pulse). */
(()=>{
  if(window.vdSkeleton)return;
  const states=new WeakMap();
  const bar=(...names)=>{const node=document.createElement('span');node.className='vd-skeleton-bar '+names.join(' ');return node;};
  const rowFor={
    record(){const row=document.createElement('div');const thumb=document.createElement('span');thumb.className='vd-skeleton-thumb';row.append(thumb,bar('is-title'),bar('is-meta'),bar('is-length'));return row;},
    reply(index){const row=document.createElement('div');const text=document.createElement('span');text.append(bar('is-text'),bar('is-text','is-short'));row.append(bar('is-time'),text);return row;}
  };
  function delay(){
    const value=parseFloat(getComputedStyle(document.documentElement).getPropertyValue('--vd-skeleton-delay'));
    return Number.isFinite(value)&&value>=0?value:200;
  }
  window.vdSkeleton={
    begin(container,{kind='record',rows=5,region=container}={}){
      if(!container)return null;
      if(states.has(container))return states.get(container);
      const state={region,list:null,timer:0};
      region.setAttribute('aria-busy','true');container.dataset.loading='';
      state.timer=setTimeout(()=>{
        const list=document.createElement('div');list.className='vd-skeleton';list.dataset.kind=kind;list.setAttribute('aria-hidden','true');
        for(let index=0;index<rows;index++){const row=rowFor[kind](index);row.className='vd-skeleton-row';list.append(row);}
        container.append(list);state.list=list;
      },delay());
      states.set(container,state);return state;
    },
    end(container){
      const state=container&&states.get(container);if(!state)return false;
      clearTimeout(state.timer);state.list?.remove();
      state.region.removeAttribute('aria-busy');delete container.dataset.loading;states.delete(container);return true;
    },
    active:container=>states.has(container)
  };
})();
