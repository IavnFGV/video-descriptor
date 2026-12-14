"""Frame preview for the participants timeline: one cached sprite of small frames.

Hovering the timeline never decodes video. The first request for a recording starts one
low-priority background run that extracts a bounded set of frames at a regular step and
joins them into a single JPEG sprite; later requests only read the cache.

Numbers: at most MAX_FRAMES frames (step = duration / MAX_FRAMES rounded up to whole
seconds, never below MIN_STEP), each TILE_WIDTH x TILE_HEIGHT, 16 per sprite row. A
240-frame sprite is about 2560x1350 px and 0.7-1.5 MB, so a recording costs roughly 1 MB.
Tile i shows the frame at i * step seconds; the page shows the tile nearest to the
hovered time, so the picture can differ from the hovered moment by up to step / 2.

The cache lives in output/jobs/previews/<key>/ (outside recording folders, so portable
folder checksums and the library listing do not see it). preview.json is written last and
records the source size/mtime; a changed source regenerates the sprite. Frames are
extracted one short FFmpeg process at a time (idle priority, hard timeout, killed on any
failure), so an interrupted run leaves at most a work directory that the next run removes.
"""
import hashlib
import math
import os
import shutil
import subprocess
import threading
import time
import uuid
from pathlib import Path

from .action_history import record
from .jobs import jobs_dir, read_json, write_json

MAX_FRAMES = 240
MIN_STEP = 2
TILE_WIDTH, TILE_HEIGHT, COLUMNS = 160, 90, 16
FRAME_TIMEOUT = 60
RETRY_AFTER = 600
AUDIO = {".wav", ".mp3", ".m4a", ".flac", ".ogg", ".opus", ".aac", ".wma"}
_LOCK = threading.Lock()
_RUNNING: dict[str, threading.Thread] = {}
_FAILED: dict[str, float] = {}
_SLOT = threading.Semaphore(1)  # one generation at a time across recordings


def step_for(duration: float) -> int:
    return max(MIN_STEP, math.ceil(duration / MAX_FRAMES))


def cache_dir(root: Path, video: Path) -> Path:
    key = hashlib.sha1(str(video.resolve()).lower().encode()).hexdigest()[:16]
    return jobs_dir(root) / "previews" / key


def _ffmpeg(args: list[str]) -> list[str]:
    exe = os.getenv("VIDEO_DESCRIPTOR_FFMPEG") or shutil.which("ffmpeg")
    if not exe:
        try:
            import imageio_ffmpeg
            exe = imageio_ffmpeg.get_ffmpeg_exe()
        except ImportError:
            raise RuntimeError("FFmpeg не найден") from None
    return [exe, "-hide_banner", "-nostdin", "-v", "error", "-y", *args]


def _run(args: list[str]) -> None:
    kwargs = {"creationflags": 0x08000000 | 0x40} if os.name == "nt" else {"preexec_fn": lambda: os.nice(10)}
    process = subprocess.Popen(_ffmpeg(args), stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                               stderr=subprocess.PIPE, **kwargs)
    try:
        _, error = process.communicate(timeout=FRAME_TIMEOUT)
    except BaseException:
        process.kill()
        process.communicate()
        raise
    if process.returncode:
        raise RuntimeError(error.decode("utf-8", "replace").strip()[-300:] or "ffmpeg failed")


def _inspect(video: Path) -> tuple[bool, float]:
    """(has a video stream, duration in seconds)."""
    from .media import probe
    info = probe(video)
    streams = [s.get("codec_type") for s in info.get("streams", [])]
    return "video" in streams, float(info["format"]["duration"])


def _build(target: Path, video: Path, source: list[int]) -> int:
    has_video, duration = _inspect(video)
    if not has_video or not duration > 0:
        raise ValueError("нет видеодорожки")
    step = step_for(duration)
    count = max(1, math.ceil(duration / step))
    work = target / f"work-{uuid.uuid4().hex}"
    work.mkdir(parents=True)
    try:
        scale = (f"scale={TILE_WIDTH}:{TILE_HEIGHT}:force_original_aspect_ratio=decrease,"
                 f"pad={TILE_WIDTH}:{TILE_HEIGHT}:(ow-iw)/2:(oh-ih)/2:color=black")
        for index in range(count):
            at = min(index * step, max(0.0, duration - 0.5))
            _run(["-ss", f"{at:.3f}", "-i", str(video), "-frames:v", "1", "-an", "-vf", scale,
                  "-q:v", "6", str(work / f"{index:04d}.jpg")])
        rows = math.ceil(count / COLUMNS)
        sprite = work / "sprite.jpg"
        _run(["-start_number", "0", "-i", str(work / "%04d.jpg"), "-frames:v", "1",
              "-vf", f"tile={COLUMNS}x{rows}", "-q:v", "6", str(sprite)])
        if not sprite.is_file() or not sprite.stat().st_size:
            raise RuntimeError("спрайт не создан")
        os.replace(sprite, target / "sprite.jpg")
        write_json(target / "preview.json", {
            "source": source, "step": step, "count": count, "duration": duration, "columns": COLUMNS,
            "rows": rows, "width": TILE_WIDTH, "height": TILE_HEIGHT, "version": uuid.uuid4().hex[:8]})
        return (target / "sprite.jpg").stat().st_size
    finally:
        shutil.rmtree(work, ignore_errors=True)


def _generate(key: str, target: Path, video: Path, source: list[int]) -> None:
    with _SLOT:
        record("preview_frames", stage="preview", status="started")
        try:
            for stale in target.glob("work-*"):
                shutil.rmtree(stale, ignore_errors=True)
            size = _build(target, video, source)
            record("preview_frames", stage="preview", status="done", size_bytes=size)
        except Exception as error:  # noqa: BLE001 - a failed preview must never affect recognition
            with _LOCK:
                _FAILED[key] = time.monotonic()
            record("preview_frames", stage="preview", status="failed", reason=type(error).__name__)
        finally:
            with _LOCK:
                _RUNNING.pop(key, None)


def _source_video(root: Path, folder: str) -> Path | None:
    manifest = read_json(root / "output" / folder / "manifest.json", {})
    name = manifest.get("video") if isinstance(manifest, dict) else None
    return root / name if isinstance(name, str) and name else None  # an absolute path stays absolute


def status(root: Path, folder: str) -> dict:
    """Preview state for a recording folder; starts the background run on first need.

    state: none (audio, no source, no video track), pending, failed or ready.
    """
    video = _source_video(root, folder)
    if video is None or video.suffix.lower() in AUDIO:
        return {"state": "none"}
    try:
        stat = video.stat()
    except OSError:
        return {"state": "none"}
    source = [stat.st_size, stat.st_mtime_ns]
    target = cache_dir(root, video)
    meta = read_json(target / "preview.json", {})
    if isinstance(meta, dict) and meta.get("source") == source and (target / "sprite.jpg").is_file():
        return {"state": "ready", **{k: meta[k] for k in ("step", "count", "duration", "columns", "rows", "width", "height", "version")}}
    key = str(target)
    with _LOCK:
        if key in _RUNNING:
            return {"state": "pending"}
        failed = _FAILED.get(key)
        if failed is not None and time.monotonic() - failed < RETRY_AFTER:
            return {"state": "failed"}
        _FAILED.pop(key, None)
        target.mkdir(parents=True, exist_ok=True)
        thread = threading.Thread(target=_generate, args=(key, target, video, source),
                                  name="preview-frames", daemon=True)
        _RUNNING[key] = thread
    thread.start()
    return {"state": "pending"}


def sprite(root: Path, folder: str) -> Path | None:
    """The cached sprite when it matches the current source; never triggers generation."""
    video = _source_video(root, folder)
    if video is None:
        return None
    try:
        stat = video.stat()
    except OSError:
        return None
    target = cache_dir(root, video)
    meta = read_json(target / "preview.json", {})
    image = target / "sprite.jpg"
    if isinstance(meta, dict) and meta.get("source") == [stat.st_size, stat.st_mtime_ns] and image.is_file():
        return image
    return None
