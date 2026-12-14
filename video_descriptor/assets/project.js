/* Project page: an ordered list of recordings. Changes rewrite only the project list,
   never a recording's files, transcript or edits. */
(() => {
  const $ = id => document.getElementById(id);
  const params = new URLSearchParams(location.search);
  let ident = params.get('id') || '', data = null, busy = false;
  let lectureSelected = params.get('view') === 'lecture';

  function duration(seconds) {
    if (!(seconds > 0)) return '';
    const total = Math.round(seconds), h = Math.floor(total / 3600), m = Math.floor(total % 3600 / 60);
    return h ? h + ' ч ' + m + ' мин' : m ? m + ' мин' : total + ' с';
  }
  function partsLabel(count) {
    const tail = count % 10, hundred = count % 100;
    const word = tail === 1 && hundred !== 11 ? 'часть' : tail >= 2 && tail <= 4 && (hundred < 12 || hundred > 14) ? 'части' : 'частей';
    return count + ' ' + word;
  }
  const statusNames = {queued: 'В очереди', running: 'Обрабатывается', error: 'Ошибка'};
  function status(text, error) { $('project-status').textContent = text; $('project-status').dataset.tone = error ? 'danger' : ''; }

  async function load() {
    const response = await fetch('/api/projects', {cache: 'no-store'});
    if (!response.ok) throw Error('Не удалось загрузить проекты');
    data = await response.json();
  }
  async function send(body) {
    if (busy) return null;
    busy = true;
    try {
      const response = await fetch('/api/projects', {method: 'POST', headers: {'Content-Type': 'application/json'},
        body: JSON.stringify({...body, revision: data.revision})});
      const value = await response.json().catch(() => ({}));
      if (response.status === 409) { await load(); render(); }
      if (!response.ok) throw Error(value.error || 'Не удалось сохранить проект');
      data = value;
      return value;
    } finally { busy = false; }
  }
  const project = () => data?.projects.find(item => item.id === ident);

  function pickList(node, recordings) {
    node.replaceChildren();
    if (!recordings.length) {
      const empty = document.createElement('p'); empty.className = 'empty';
      empty.textContent = 'Все записи уже входят в проекты.'; node.append(empty); return;
    }
    const order = [];
    for (const item of recordings) {
      const label = document.createElement('label'); label.className = 'project-pick-row';
      const box = document.createElement('input'); box.type = 'checkbox'; box.className = 'vd-check'; box.value = item.video;
      box.checked = params.get('video') === item.video && node.id === 'project-create-list';
      if (box.checked) order.push(item.video);
      box.addEventListener('change', () => {
        const index = order.indexOf(box.value);
        if (box.checked && index < 0) order.push(box.value);
        if (!box.checked && index >= 0) order.splice(index, 1);
      });
      const text = document.createElement('span'); text.className = 'project-pick-text';
      const name = document.createElement('strong'); name.textContent = item.name;
      const meta = document.createElement('span'); meta.className = 'job-meta';
      meta.textContent = [item.filename !== item.name ? item.filename : '', duration(item.duration), statusNames[item.status] || ''].filter(Boolean).join(' · ');
      text.append(name, meta); label.append(box, text); node.append(label);
    }
    node.selectedOrder = order;
  }

  function render() {
    const current = project();
    renderView();
    $('project-create').hidden = !!ident;
    $('project-actions').hidden = !current;
    $('project-empty').hidden = !current || !!current.parts.length;
    if (!ident) {
      $('project-title').textContent = 'Новый проект';
      document.title = 'Новый проект · Video Descriptor';
      $('project-summary').textContent = 'Соберите в проект части одной лекции, записанные в разные файлы.';
      if (!$('project-create-list').selectedOrder) pickList($('project-create-list'), data.available);
      return;
    }
    if (!current) {
      $('project-title').textContent = 'Проект не найден';
      $('project-summary').textContent = 'Возможно, он удалён в другом окне. Записи при этом сохраняются.';
      return;
    }
    $('project-title').textContent = current.title;
    document.title = current.title + ' · Video Descriptor';
    const focused = document.activeElement?.dataset?.focusKey;
    const rows = current.parts.map((part, index) => {
      const row = document.createElement('li'); row.className = 'record-row project-part';
      const number = document.createElement('span'); number.className = 'project-part-number'; number.textContent = index + 1;
      let title;
      if (part.available) {
        title = document.createElement('button'); title.type = 'button'; title.className = 'record-row-link';
        title.dataset.href = part.url; title.dataset.desktopNavigation = '';
        title.dataset.focusKey = 'open:' + part.video;
      } else {
        title = document.createElement('span'); title.className = 'record-row-link';
      }
      title.textContent = part.name;
      const meta = document.createElement('span'); meta.className = 'job-meta';
      meta.textContent = part.available
        ? [part.filename !== part.name ? part.filename : '', duration(part.duration), statusNames[part.status] || ''].filter(Boolean).join(' · ')
        : 'Запись удалена из списка записей';
      const actions = document.createElement('span'); actions.className = 'project-part-actions';
      const move = (label, offset, path) => {
        const button = document.createElement('button'); button.type = 'button';
        button.className = 'vd-button vd-button--quiet vd-button--compact project-move';
        button.innerHTML = '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="' + path + '"/></svg>';
        button.setAttribute('aria-label', label + ': «' + part.name + '»');
        button.title = label; button.dataset.focusKey = offset + ':' + part.video;
        const target = index + offset;
        button.disabled = target < 0 || target >= current.parts.length;
        button.onclick = () => reorder(index, target, button.dataset.focusKey);
        return button;
      };
      const remove = document.createElement('button'); remove.type = 'button';
      remove.className = 'vd-button vd-button--quiet vd-button--compact'; remove.textContent = 'Исключить';
      remove.setAttribute('aria-label', 'Исключить из проекта: «' + part.name + '»');
      remove.onclick = () => exclude(part);
      actions.append(move('Переместить выше', -1, 'M12 19V5M6 11l6-6 6 6'), move('Переместить ниже', 1, 'M12 5v14M6 13l6 6 6-6'), remove);
      row.append(number, title, meta, actions);
      return row;
    });
    $('project-parts').replaceChildren(...rows);
    if (focused) {
      const target = [...$('project-parts').querySelectorAll('[data-focus-key]')].find(node => node.dataset.focusKey === focused);
      (target && !target.disabled ? target : $('project-parts').querySelector('[data-focus-key^="open:"]'))?.focus();
    }
  }

  function renderView() {
    const current = project(), hasParts = Boolean(current?.parts.length);
    const showLecture = hasParts && lectureSelected;
    $('project-view').hidden = !hasParts;
    $('project-parts-view').setAttribute('aria-pressed', String(!showLecture));
    $('project-lecture-view').setAttribute('aria-pressed', String(showLecture));
    $('project-parts').hidden = !hasParts || showLecture;
    if (current) $('project-summary').textContent = ['Проект', partsLabel(current.parts.length),
      showLecture ? '' : duration(current.duration)].filter(Boolean).join(' · ');
    window.vdProjectLecture.update(hasParts ? current.id : '', data?.revision, showLecture);
  }

  function chooseView(lecture) {
    lectureSelected = lecture;
    const url = new URL(location.href);
    if (lecture) url.searchParams.set('view', 'lecture');
    else url.searchParams.delete('view');
    history.replaceState(history.state, '', url);
    renderView();
  }

  $('project-parts-view').onclick = () => chooseView(false);
  $('project-lecture-view').onclick = () => chooseView(true);
  document.addEventListener('keydown', event => {
    if (!(event.ctrlKey || event.metaKey) || event.altKey || event.shiftKey || event.isComposing
        || (event.code !== 'KeyF' && event.key.toLowerCase() !== 'f')
        || !project()?.parts.length || document.querySelector('dialog[open]')) return;
    event.preventDefault();
    if (!lectureSelected) chooseView(true);
    window.vdProjectLecture.focusSearch();
  });

  async function reorder(from, to, focusKey) {
    const videos = project().parts.map(part => part.video);
    const [moved] = videos.splice(from, 1); videos.splice(to, 0, moved);
    try {
      await send({action: 'order', id: ident, videos});
      render();
      // Keep focus on the moved part: the same arrow, or the other one at the list edge.
      const video = focusKey.slice(focusKey.indexOf(':') + 1);
      const buttons = [...$('project-parts').querySelectorAll('.project-move')].filter(node => node.dataset.focusKey.endsWith(':' + video));
      (buttons.find(node => node.dataset.focusKey === focusKey && !node.disabled) || buttons.find(node => !node.disabled))?.focus();
      status('Часть ' + (from + 1) + ' теперь на месте ' + (to + 1) + '.');
    } catch (error) { status(error.message, true); }
  }
  async function exclude(part) {
    const index = project().parts.findIndex(item => item.video === part.video);
    try {
      await send({action: 'remove', id: ident, video: part.video});
      render();
      status('Запись «' + part.name + '» исключена из проекта. Её файлы, расшифровка и правки сохранены.');
      const buttons = $('project-parts').querySelectorAll('[data-focus-key^="open:"]');
      (buttons[Math.min(index, buttons.length - 1)] || $('project-add')).focus();
    } catch (error) { status(error.message, true); }
  }

  function dialog(id, opener, error) {
    const node = $(id);
    for (const close of node.querySelectorAll('[data-close]')) close.onclick = () => node.close();
    node.addEventListener('close', () => opener.focus());
    return {node, error: $(error), open() { $(error).textContent = ''; node.showModal(); }};
  }
  const add = dialog('project-add-dialog', $('project-add'), 'project-add-error');
  const rename = dialog('project-rename-dialog', $('project-rename'), 'project-rename-error');
  const remove = dialog('project-delete-dialog', $('project-delete'), 'project-delete-error');

  $('project-add').onclick = () => { pickList($('project-add-list'), data.available); add.open(); };
  $('project-add-form').addEventListener('submit', async event => {
    event.preventDefault();
    const videos = $('project-add-list').selectedOrder || [];
    if (!videos.length) { add.error.textContent = data.available.length ? 'Выберите хотя бы одну запись.' : ''; if (!data.available.length) add.node.close(); return; }
    try {
      await send({action: 'add', id: ident, videos});
      add.node.close(); render(); status('Добавлено в проект: ' + partsLabel(videos.length) + '.');
    } catch (error) { add.error.textContent = error.message; }
  });
  $('project-rename').onclick = () => { $('project-rename-title').value = project().title; rename.open(); };
  $('project-rename-form').addEventListener('submit', async event => {
    event.preventDefault();
    try {
      await send({action: 'rename', id: ident, title: $('project-rename-title').value});
      rename.node.close(); render(); status('Название проекта сохранено.');
    } catch (error) { rename.error.textContent = error.message; }
  });
  $('project-delete').onclick = () => {
    $('project-menu').open = false;
    $('project-delete-text').textContent = 'Проект «' + project().title + '» исчезнет из списка. Его записи, расшифровки и правки останутся в списке записей.';
    remove.open(); $('project-delete-cancel').focus();
  };
  remove.node.querySelector('form').addEventListener('submit', async event => {
    event.preventDefault();
    try {
      await send({action: 'delete', id: ident});
      remove.node.close();
      document.querySelector('.project-back [data-desktop-navigation]').click();
    } catch (error) { remove.error.textContent = error.message; }
  });
  $('project-create').addEventListener('submit', async event => {
    event.preventDefault();
    try {
      const value = await send({action: 'create', title: $('project-create-title').value, videos: $('project-create-list').selectedOrder || []});
      if (!value) return;
      ident = value.project;
      history.replaceState(history.state, '', '/project?' + new URLSearchParams({id: ident}));
      render(); status('Проект создан.'); $('project-add').focus();
    } catch (error) { status(error.message, true); }
  });

  load().then(render).catch(error => { $('project-title').textContent = 'Проект'; status(error.message, true); });
})();
