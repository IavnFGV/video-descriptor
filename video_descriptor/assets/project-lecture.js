/* Read an ordered project as one lecture. Part times are sent only to the player. */
(() => {
  const $ = id => document.getElementById(id);
  const section = $('project-lecture'), layout = $('lecture-layout'), feed = $('lecture-feed');
  const partSelect = $('lecture-part'), query = $('lecture-query'), edit = $('lecture-edit');
  const editText = $('lecture-edit-text'), editSave = $('lecture-edit-save'), editCancel = $('lecture-edit-cancel');
  const menu = $('lecture-export');
  let projectId = '', projectRevision, snapshot, request, wantSearch = false;
  let media, partIndex = -1, target, settings;
  let replies = [], matches = [], matchIndex = -1, marked, searchFrame;
  let draft, saving = false;

  function node(tag, className, text) {
    const element = document.createElement(tag);
    if (className) element.className = className;
    if (text !== undefined) element.textContent = text;
    return element;
  }
  function message(id, text) {
    const field = $(id);
    field.textContent = text;
    field.hidden = !text;
  }
  function clock(time) {
    const seconds = Math.max(0, Math.floor(time));
    return [Math.floor(seconds / 3600), Math.floor(seconds / 60) % 60, seconds % 60]
      .map(value => String(value).padStart(2, '0')).join(':');
  }
  const partLabel = part => 'Часть ' + part.index + ' из ' + snapshot.parts.length;
  const exportURL = (format, download = false) => '/api/project-export?' +
    new URLSearchParams(download ? {id: projectId, format, download: '1'} : {id: projectId, format});

  async function load() {
    request?.abort();
    const controller = new AbortController();
    request = controller;
    const oldPart = snapshot?.parts[partIndex]?.video, oldTime = media?.currentTime || 0;
    pause();
    layout.hidden = true;
    $('lecture-retry').hidden = true;
    section.setAttribute('aria-busy', 'true');
    message('lecture-load-status', 'Загружаем расшифровку лекции…');
    try {
      const response = await fetch('/api/project-lecture?' + new URLSearchParams({id: projectId}),
        {cache: 'no-store', signal: controller.signal});
      if (!response.ok) throw Error();
      const data = await response.json();
      if (request !== controller) return;
      snapshot = data;
      render();
      const index = snapshot.parts.findIndex(part => part.video === oldPart);
      selectPart(index < 0 ? 0 : index, index < 0 ? 0 : oldTime);
      layout.hidden = false;
      message('lecture-load-status', '');
      if (wantSearch && !section.hidden) focusSearch();
    } catch {
      if (request !== controller) return;
      releaseMedia();
      snapshot = null;
      $('lecture-retry').hidden = false;
      message('lecture-load-status', 'Не удалось загрузить расшифровку лекции.');
    } finally {
      if (request === controller) {
        request = null;
        section.removeAttribute('aria-busy');
      }
    }
  }

  function showTime() {
    const part = snapshot.parts[partIndex], time = media?.currentTime || 0;
    const total = snapshot.duration === null ? '' : ' / ' + clock(snapshot.duration);
    const label = part.offset === null ? 'От начала части: ' + clock(time)
      : 'Время лекции: ' + clock(part.offset + time) + total;
    if ($('lecture-time').textContent !== label) $('lecture-time').textContent = label;
  }
  function pause() {
    if (target) target.play = false;
    media?.pause();
  }
  function releaseMedia() {
    pause();
    if (!media) return;
    settings = {volume: media.volume, muted: media.muted,
      playbackRate: media.playbackRate, defaultPlaybackRate: media.playbackRate};
    media.removeAttribute('src');
    media.load();
    media.remove();
    media = null;
    target = null;
  }
  function seek() {
    if (!media || !target || media.readyState < 1) return;
    const player = media, {time, play} = target;
    target = null;
    if (time > 0 || player.currentTime !== 0) player.currentTime = Math.min(time, player.duration || Infinity);
    showTime();
    if (!play || section.hidden) return;
    player.play().catch(error => {
      if (player === media && error.name !== 'AbortError') {
        message('lecture-player-status', 'Не удалось продолжить воспроизведение. Нажмите кнопку плеера.');
      }
    });
  }
  function selectPart(index, time = 0, play = false) {
    const part = snapshot.parts[index];
    if (!part) {
      releaseMedia();
      $('lecture-time').textContent = '';
      return;
    }
    const reuse = partIndex === index && media && media.getAttribute('src') === part.video_url && !media.error;
    partIndex = index;
    partSelect.value = String(index);
    message('lecture-player-status', '');
    if (!reuse) releaseMedia();
    if (!part.video_url) {
      showTime();
      message('lecture-player-status', partLabel(part) + ': файл недоступен. Выберите другую часть.');
      return;
    }
    target = {time, play};
    if (reuse) {
      seek();
      return;
    }
    const audio = /\.(wav|mp3|m4a|flac|ogg)$/i.test(part.filename);
    const player = node(audio ? 'audio' : 'video');
    player.controls = true;
    player.playsInline = true;
    player.preload = 'metadata';
    player.setAttribute('aria-label', partLabel(part) + ' · ' + part.name);
    if (settings) Object.assign(player, settings);
    player.addEventListener('loadedmetadata', () => { if (media === player) seek(); });
    player.addEventListener('timeupdate', () => { if (media === player) showTime(); });
    player.addEventListener('playing', () => { if (media === player) message('lecture-player-status', ''); });
    player.addEventListener('error', () => {
      if (media === player) message('lecture-player-status', partLabel(part) + ': не удалось открыть файл.');
    });
    player.addEventListener('ended', () => {
      if (media !== player || section.hidden || layout.hidden) return;
      if (snapshot.parts[index + 1]) selectPart(index + 1, 0, true);
      else message('lecture-player-status', 'Воспроизведение лекции завершено.');
    });
    media = player;
    $('lecture-media').append(player);
    player.src = part.video_url;
    showTime();
  }
  partSelect.onchange = () => selectPart(Number(partSelect.value), 0, Boolean(target?.play || (media && !media.paused)));

  // Keep the search data independent of layout. Only the current match needs a marked text node.
  const fold = text => Array.from(text, char => {
    const lower = char.toLowerCase();
    return lower.length === char.length ? lower : char;
  }).join('').replaceAll('ё', 'е');
  function paintMatch(reveal) {
    if (marked) marked.element.textContent = marked.text;
    const match = matches[matchIndex];
    marked = match?.reply;
    if (match) {
      const {element, text} = marked;
      element.replaceChildren(text.slice(0, match.start), node('mark', 'lecture-match', text.slice(match.start, match.end)),
        text.slice(match.end));
      if (reveal) element.querySelector('mark').scrollIntoView({block: 'nearest'});
    }
    $('lecture-count').textContent = !query.value.trim() ? '' : matches.length
      ? 'Реплика ' + (matchIndex + 1) + ' из ' + matches.length : 'Нет совпадений';
    $('lecture-prev').disabled = $('lecture-next').disabled = !matches.length;
  }
  function search(reveal) {
    const selected = matches[matchIndex]?.reply;
    const needle = fold(query.value.trim());
    matches = [];
    if (needle) {
      for (const reply of replies) {
        const start = reply.folded.indexOf(needle);
        if (start >= 0) matches.push({reply, start, end: start + needle.length});
      }
    }
    matchIndex = Math.max(0, matches.findIndex(match => match.reply === selected));
    paintMatch(reveal);
  }
  function moveMatch(step) {
    if (searchFrame) {
      cancelAnimationFrame(searchFrame);
      searchFrame = 0;
      search(true);
      return;
    }
    if (!matches.length) return;
    matchIndex = (matchIndex + step + matches.length) % matches.length;
    paintMatch(true);
  }
  query.addEventListener('input', () => {
    if (!searchFrame) searchFrame = requestAnimationFrame(() => { searchFrame = 0; search(true); });
  });
  query.addEventListener('keydown', event => {
    if (event.key === 'Enter' && !event.isComposing) {
      event.preventDefault();
      moveMatch(event.shiftKey ? -1 : 1);
    }
  });
  $('lecture-prev').onclick = () => moveMatch(-1);
  $('lecture-next').onclick = () => moveMatch(1);

  function replyRow(part, row, index) {
    const item = node('li', 'lecture-reply');
    const start = clock(row.start + (part.offset ?? 0));
    const stamp = node(part.video_url ? 'button' : 'span', 'lecture-stamp', start);
    if (part.video_url) {
      stamp.type = 'button';
      stamp.classList.add('vd-link');
      stamp.dataset.lecturePlay = '';
      stamp.setAttribute('aria-label', 'Слушать с ' + start + ' · ' + partLabel(part));
    }
    const body = node('div', 'lecture-reply-body');
    const label = part.labels[row.speaker];
    if (label) body.append(node('span', 'lecture-speaker', label));
    if (row.end < 0) body.append(node('span', 'lecture-open-end', 'Конец неизвестен'));
    const element = node('p', 'lecture-text', row.text);
    body.append(element);
    const button = node('button', 'vd-button vd-button--quiet vd-button--compact lecture-edit-button', 'Правка');
    button.type = 'button';
    button.dataset.lectureEdit = '';
    button.setAttribute('aria-label', 'Правка реплики ' + start + ' · ' + partLabel(part));
    item.dataset.lectureReply = replies.length;
    item.append(stamp, body, button);
    replies.push({part, index, element, text: row.text, folded: fold(row.text)});
    return item;
  }
  function render() {
    replies = [];
    marked = null;
    const parts = document.createDocumentFragment(), options = document.createDocumentFragment();
    for (const part of snapshot.parts) {
      const content = node('section', 'lecture-part-section');
      const heading = node('header', 'lecture-boundary');
      const time = part.offset === null ? 'Общее время неизвестно' : clock(part.offset);
      heading.append(node('p', 'lecture-part-meta', partLabel(part) + ' · ' + time), node('h3', '', part.name));
      content.append(heading);
      for (const note of part.notes) content.append(node('p', 'hint lecture-part-note', note));
      const rows = part.result?.segments || [];
      // Size containment keeps off-screen groups out of the expensive text layout.
      for (let start = 0; start < rows.length; start += 40) {
        const list = node('ul', 'lecture-replies');
        rows.slice(start, start + 40).forEach((row, i) => list.append(replyRow(part, row, start + i)));
        content.append(list);
      }
      parts.append(content);
      const option = node('option', '', part.index + '. ' + part.name + (part.video_url ? '' : ' · файл недоступен'));
      option.value = String(part.index - 1);
      options.append(option);
    }
    partSelect.replaceChildren(options);
    feed.replaceChildren(parts);
    search(false);
    for (const link of menu.querySelectorAll('[data-lecture-export]')) link.href = exportURL(link.dataset.lectureExport, true);
    const {without_end: withoutEnd, unplaced} = snapshot.skipped, omissions = [];
    if (withoutEnd) omissions.push('без времени конца — ' + withoutEnd);
    if (unplaced) omissions.push('с неизвестным общим временем — ' + unplaced);
    message('lecture-export-note', omissions.length ? 'Реплики, пропущенные в SRT и VTT: ' + omissions.join(' · ') + '.' : '');
    message('lecture-status', '');
  }
  feed.onclick = event => {
    const button = event.target.closest('button');
    const item = button?.closest('[data-lecture-reply]');
    if (!item) return;
    const reply = replies[Number(item.dataset.lectureReply)];
    if (button.hasAttribute('data-lecture-play')) {
      selectPart(reply.part.index - 1, reply.part.result.segments[reply.index].start, true);
      // On stacked layouts the player can be above the viewport.
      $('lecture-media').scrollIntoView({block: 'nearest'});
    } else openEdit(reply, button);
  };

  function openEdit(reply, opener) {
    draft = {reply, opener, original: reply.part.result};
    editText.value = reply.text;
    $('lecture-edit-part').textContent = partLabel(reply.part) + ' · ' + reply.part.name;
    message('lecture-edit-status', '');
    edit.showModal();
    editText.focus();
    window.addEventListener('beforeunload', warnBeforeUnload);
  }
  const editDirty = () => edit.open && editText.value.trim() !== draft.reply.text.trim();
  function warnBeforeUnload(event) {
    if (editDirty() || saving) {
      event.preventDefault();
      event.returnValue = '';
    }
  }
  async function mayCloseEdit() {
    return !saving && (!editDirty() || await window.confirmDiscard('Правка реплики ещё не сохранена.'));
  }
  // Share the guard used by the desktop shell for navigation and exit.
  window.mayLeaveQuickReply = mayCloseEdit;
  editCancel.onclick = async () => { if (await mayCloseEdit()) edit.close(); };
  edit.addEventListener('cancel', event => { event.preventDefault(); editCancel.click(); });
  edit.addEventListener('close', () => {
    window.removeEventListener('beforeunload', warnBeforeUnload);
    draft.opener.focus({preventScroll: true});
    draft = null;
  });
  edit.querySelector('form').onsubmit = async event => {
    event.preventDefault();
    if (saving) return;
    const {reply, original} = draft, text = editText.value.trim();
    if (!text) {
      message('lecture-edit-status', 'Укажите текст реплики.');
      return;
    }
    if (!editDirty()) {
      edit.close();
      return;
    }
    saving = editSave.disabled = editCancel.disabled = editText.readOnly = true;
    message('lecture-edit-status', 'Сохраняем…');
    try {
      const response = await fetch('/api/speech-edit', {
        method: 'POST', headers: {'Content-Type': 'application/json'},
        body: JSON.stringify({folder: original.folder, revision: original.edit_revision, index: reply.index,
          action: 'edit', text, speaker: original.segments[reply.index].speaker})
      });
      const value = await response.json().catch(() => ({}));
      if (!response.ok) throw Error(value.error || 'Не удалось сохранить реплику.');
      reply.part.result = value;
      reply.text = value.segments[reply.index].text;
      reply.folded = fold(reply.text);
      reply.element.textContent = reply.text;
      search(false);
      edit.close();
      message('lecture-status', 'Реплика сохранена в записи «' + reply.part.name + '».');
    } catch (error) {
      message('lecture-edit-status', error.message);
    } finally {
      saving = editSave.disabled = editCancel.disabled = editText.readOnly = false;
    }
  };

  $('lecture-copy-ai').onclick = async () => {
    menu.open = false;
    menu.querySelector('summary').focus();
    message('lecture-status', 'Готовим текст для ИИ…');
    try {
      const response = await fetch(exportURL('md'), {cache: 'no-store'});
      if (!response.ok) throw Error();
      const text = await response.text();
      try {
        await navigator.clipboard.writeText(text);
        message('lecture-status', 'Текст для ИИ скопирован.');
      } catch {
        message('lecture-status', 'Буфер обмена недоступен. Скачайте «Для ИИ (.md)».');
      }
    } catch {
      message('lecture-status', 'Не удалось подготовить текст для ИИ.');
    }
  };
  menu.addEventListener('click', event => {
    if (event.target.closest('a')) {
      menu.open = false;
      menu.querySelector('summary').focus();
    }
  });
  $('lecture-refresh').onclick = $('lecture-retry').onclick = load;

  function focusSearch() {
    wantSearch = layout.hidden;
    if (!wantSearch) {
      query.focus();
      query.select();
    }
  }
  window.vdProjectLecture = {
    focusSearch,
    update(id, revision, visible) {
      if (projectId !== id || projectRevision !== revision) {
        request?.abort();
        request = null;
        releaseMedia();
        partIndex = -1;
        snapshot = null;
        projectId = id;
        projectRevision = revision;
      }
      section.hidden = !visible;
      if (!visible) {
        wantSearch = false;
        pause();
      } else if (!snapshot && !request) load();
    }
  };
})();
