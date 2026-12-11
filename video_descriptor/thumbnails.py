"""Small cached poster frame for a library row.

The JPEG lives next to the job (jobs/<id>/thumbnail.jpg); thumbnail.json records the
source size/mtime it was made from and whether extraction succeeded. A refresh never
re-runs FFmpeg for the same unchanged source, including audio or unreadable media.
"""
import os
import re
import threading
import uuid
from pathlib import Path

from .jobs import jobs_dir, read_json, write_json

WIDTH = 192
OFFSETS = (5.0, 0.0)
_LOCK = threading.Lock()
AUDIO = {".wav", ".mp3", ".m4a", ".flac", ".ogg", ".opus", ".aac", ".wma"}


def thumbnail(root: Path, job_id: str) -> Path | None:
    """Return the cached poster for a job, extracting it once; None when there is no frame."""
    if not re.fullmatch(r"[0-9a-f]{32}", job_id or ""):
        raise ValueError("Неизвестное задание")
    folder = jobs_dir(root) / job_id
    job = read_json(folder / "job.json")
    if not isinstance(job, dict):
        raise ValueError("Задание не найдено")  # noqa: TRY004 - a missing job is a lookup error for the API
    if not job.get("video") or Path(job["video"]).suffix.lower() in AUDIO:
        return None
    video = Path(job["video"])
    try:
        stat = video.stat()
    except OSError:
        return None
    source = [stat.st_size, stat.st_mtime_ns]
    target, state = folder / "thumbnail.jpg", folder / "thumbnail.json"
    with _LOCK:
        known = read_json(state, {})
        if isinstance(known, dict) and known.get("source") == source:
            return target if known.get("ok") and target.is_file() else None
    from .media import run
    temporary = folder / f"thumbnail.{uuid.uuid4().hex}.jpg"
    try:
        for offset in OFFSETS:
            try:
                run(["ffmpeg", "-hide_banner", "-nostdin", "-v", "error", "-y", "-ss", str(offset),
                     "-i", str(video), "-frames:v", "1", "-an", "-vf", f"scale={WIDTH}:-2",
                     "-q:v", "5", str(temporary)])
            except RuntimeError:
                continue
            if temporary.is_file() and temporary.stat().st_size:
                with _LOCK:
                    os.replace(temporary, target)
                    write_json(state, {"source": source, "ok": True})
                return target
        with _LOCK:
            write_json(state, {"source": source, "ok": False})
        return None
    finally:
        temporary.unlink(missing_ok=True)
