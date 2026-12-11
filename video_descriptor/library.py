"""Lecture display titles and the local report library."""

import html
import json
import tempfile
import threading
from pathlib import Path
from urllib.parse import quote

from .action_history import record

LOCK = threading.Lock()


def lecture_info(folder):
    root = folder if (folder / "manifest.json").is_file() else folder.parent
    manifest = json.loads((root / "manifest.json").read_text(encoding='utf-8'))
    video = manifest["video"]
    metadata = root.parent / "lecture-titles.json"
    titles = json.loads(metadata.read_text(encoding='utf-8')) if metadata.exists() else {}
    title = titles.get(video, "")
    filename = Path(video).name
    return {"title": title, "filename": filename,
            "display": f"{title} [{filename}]" if title else filename}


def save_title(folder, title):
    if not isinstance(title, str):
        raise TypeError("Название должно быть текстом")
    title = " ".join(title.split())
    if len(title) > 200:
        raise ValueError("Название — до 200 символов")
    root = folder if (folder / "manifest.json").is_file() else folder.parent
    video = json.loads((root / "manifest.json").read_text())["video"]
    path = root.parent / "lecture-titles.json"
    with LOCK:
        titles = json.loads(path.read_text()) if path.exists() else {}
        titles[video] = title
        with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=root.parent,
                                         prefix=".lecture-titles-", delete=False) as stream:
            temporary = Path(stream.name)
            try:
                json.dump(titles, stream, ensure_ascii=False, indent=2)
            except BaseException:
                temporary.unlink(missing_ok=True)
                raise
        try:
            temporary.replace(path)
        finally:
            temporary.unlink(missing_ok=True)
    record('recording_title_saved', folder=root, stage='recording', status='done')
    return lecture_info(folder)


def _manifest_duration(folder):
    try:
        value = json.loads((folder / "manifest.json").read_text(encoding='utf-8')).get("processed_duration")
    except (ValueError, OSError, AttributeError):
        return ""
    return _seconds(value)


def _seconds(value):
    if not isinstance(value, (int, float)) or isinstance(value, bool) or value <= 0:
        return ""
    total = round(value)
    hours, minutes = divmod(total // 60, 60)
    return f"{hours} ч {minutes} мин" if hours else f"{minutes} мин" if minutes else f"{total} с"


def library_page(output):
    lectures = {}
    if output.is_dir():
        for folder in output.iterdir():
            manifest = folder / "manifest.json"
            if not manifest.is_file():
                continue
            try:
                data = json.loads(manifest.read_text(encoding='utf-8'))
                if not isinstance(data, dict) or not isinstance(data.get('video'), str):
                    continue
                full = data.get("start", 0) == 0 and data.get("duration") is None
                score = (full, (folder / "report.html").is_file(), manifest.stat().st_mtime_ns)
                previous = lectures.get(data["video"])
                if previous is None or score > previous[0]:
                    lectures[data["video"]] = (score, folder)
            except (ValueError, KeyError, OSError):
                continue
    from .projects import source_key, state
    projects = state(output.parent)["projects"] if output.is_dir() else []
    members = {part["video"] for project in projects for part in project["parts"]}
    cards = []
    for project in projects:
        count = len(project["parts"])
        word = ("часть" if count % 10 == 1 and count % 100 != 11 else
                "части" if 2 <= count % 10 <= 4 and not 12 <= count % 100 <= 14 else "частей")
        meta = [_seconds(project["duration"]), "Проект", f"{count} {word}"]
        search = ' '.join([project['title'], *(part['name'] for part in project['parts'])])
        cards.append(f'<article class="record-row" data-search="{html.escape(search)}"><a class="record-row-link" href="/project?id={quote(project["id"])}">'
                     f'{html.escape(project["title"])}</a><span class="job-meta">{html.escape(" · ".join(filter(None, meta)))}</span></article>')
    for score, folder in sorted(lectures.values(), key=lambda item: item[1].name):
        if source_key(output.parent, json.loads((folder / "manifest.json").read_text(encoding="utf-8"))["video"]) in members:
            continue
        info = lecture_info(folder)
        ready = ((folder / "report.html").is_file()
                 and (not (folder / "speech.json").is_file() or (folder / "notes.json").is_file()))
        url = "/create?folder=" + quote(folder.name)
        meta = ["Конспект готов" if ready else "Расшифровка"]
        if (ready and (folder / "analysis-errors.json").exists()
                and json.loads((folder / "analysis-errors.json").read_text())):
            meta = ["Конспект с пропусками"]
        if not score[0]:
            meta.append("фрагмент записи")
        duration = _manifest_duration(folder)
        if duration:
            meta.insert(0, duration)
        report_link = (f'<a class="vd-button vd-button--compact" href="{url}&amp;stage=notes">Открыть конспект</a>'
                       if ready else "")
        cards.append(f'<article class="record-row" data-search="{html.escape(info["display"])}"><a class="record-row-link" href="{url}">{html.escape(info["display"])}</a>'
                     f'<span class="job-meta">{html.escape(" · ".join(meta))}</span>{report_link}</article>')
    return ('<!doctype html><html lang="ru"><meta charset="utf-8">'
            '<meta name="viewport" content="width=device-width,initial-scale=1">'
            '<title>Записи · Video Descriptor</title>'
            '<link rel="stylesheet" href="/studio-assets/create.css">'
            '<script src="/studio-assets/workspace-view.js"></script>'
             '<script src="/studio-assets/desktop-shell.js"></script>'
             '<script defer src="/studio-assets/library-search.js"></script>'
            '<a class="vd-skip" href="#records">К записям</a>'
            '<nav class="vd-global-nav" aria-label="Основная навигация">'
            '<a href="/output/" aria-current="page">Записи</a>'
            '<a href="/#settings">Настройки AI</a><a href="/#diagnostics">Диагностика</a></nav>'
            '<main id="records" tabindex="-1"><div class="library-heading"><h1>Записи</h1>'
             '<a class="vd-button vd-button--primary" data-desktop-command="new" data-desktop-navigation href="/create">Новая запись</a></div>'
             '<label class="vd-field library-search"><span class="visually-hidden">Поиск по записям</span>'
             '<input id="records-search" class="vd-input" type="search" placeholder="Поиск по записям" maxlength="200" autocomplete="off"></label>'
             + ('<div class="record-list" id="catalogue-records">' + "".join(cards) + '</div>' if cards
                else '<p class="empty">Здесь появятся добавленные записи.</p>')
             + '<p id="catalogue-no-match" class="empty" hidden>Нет записей с таким названием.</p>'
             '<section class="library-search" id="transcript-search-results" hidden aria-labelledby="transcript-search-heading">'
             '<h2 id="transcript-search-heading">Найдено в тексте</h2><p class="hint" role="status"></p>'
             '<div class="record-list" hidden></div></section></main></html>')
