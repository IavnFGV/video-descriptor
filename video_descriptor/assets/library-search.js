(() => {
  const field = document.getElementById('records-search');
  const section = document.getElementById('transcript-search-results');
  const status = section.querySelector('[role=status]');
  const list = section.querySelector('.record-list');
  const catalogue = document.getElementById('catalogue-records');
  let timer, generation = 0, pending;

  function resultRow(hit) {
    const row = document.createElement('article');
    row.className = 'record-row';
    const native = section.hasAttribute('data-native');
    const open = document.createElement(native ? 'button' : 'a');
    const url = '/create?' + new URLSearchParams({folder: hit.folder, stage: 'speech', t: hit.start, reply: hit.reply_id});
    open.className = 'record-row-link';
    open.dataset.desktopNavigation = '';
    if (native) {
      open.type = 'button';
      open.dataset.href = url;
    } else open.href = url;
    const total = Math.floor(hit.start), hours = Math.floor(total / 3600);
    const minutes = Math.floor(total / 60) % 60, seconds = String(total % 60).padStart(2, '0');
    open.textContent = `${hit.title} · ${hours ? hours + ':' + String(minutes).padStart(2, '0') : minutes}:${seconds}`;
    const snippet = document.createElement('span');
    snippet.className = 'library-search-snippet';
    const chars = Array.from(hit.snippet); // API offsets count Unicode code points, not UTF-16 units.
    const mark = document.createElement('mark');
    mark.textContent = chars.slice(hit.match_start, hit.match_end).join('');
    snippet.append(chars.slice(0, hit.match_start).join(''), mark, chars.slice(hit.match_end).join(''));
    row.append(open, snippet);
    return row;
  }

  function update(event, keep = false) {
    const query = field.value.trim(), request = ++generation;
    clearTimeout(timer);
    pending?.abort();
    if (!keep) {
      list.hidden = true;
      list.replaceChildren();
      status.textContent = query ? 'Ищем в расшифровках…' : '';
    }
    section.hidden = !query;
    if (catalogue) {
      const name = query.toLocaleLowerCase('ru-RU');
      let shown = 0;
      for (const row of catalogue.children) {
        const title = row.querySelector('.record-row-link');
        row.hidden = !(title.dataset.search ?? title.textContent).toLocaleLowerCase('ru-RU').includes(name);
        if (!row.hidden) shown++;
      }
      catalogue.hidden = !shown;
      document.getElementById('catalogue-no-match').hidden = !!shown;
    }
    if (!query || event?.isComposing) return;
    timer = setTimeout(async () => {
      pending = new AbortController();
      try {
        const response = await fetch('/api/search?' + new URLSearchParams({q: query}), {signal: pending.signal});
        if (!response.ok) throw Error();
        const {results, truncated, pending: warming} = await response.json();
        if (request !== generation) return;
        list.replaceChildren(...results.map(resultRow));
        list.hidden = !results.length;
        if (warming) {
          status.textContent = 'Ищем в остальных записях…';
          timer = setTimeout(() => { if (request === generation) update(undefined, true); }, 1000);
        } else {
          status.textContent = results.length ? (truncated ? 'Показаны первые совпадения. Уточните поиск, чтобы увидеть другие.' : '')
            : 'В расшифровках ничего не найдено.';
        }
      } catch (_error) {
        if (request === generation) status.textContent = 'Не удалось выполнить поиск. Попробуйте ещё раз.';
      }
    }, 250);
  }

  field.addEventListener('input', update);
  field.addEventListener('compositionend', update);
  field.addEventListener('keydown', event => { if (event.key === 'Enter' && !event.isComposing) update(); });
  window.addEventListener('pageshow', () => { if (field.value) update(); });
})();
