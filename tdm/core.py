"""yt-dlp integration: probing metadata, formats and downloads."""
from __future__ import annotations

import json
import re
import shutil
import subprocess
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable

from .settings import Settings

class TdmError(Exception):
    """User-facing error."""


def ytdlp_base() -> list[str]:
    # Prefer the yt_dlp module shipped with TDM (with yt-dlp-ejs) over a
    # stray system binary, which may lack the JS challenge solver and
    # return formats whose media URLs 403 (YouTube).
    try:
        import yt_dlp  # noqa: F401
        return [sys.executable, "-m", "yt_dlp"]
    except ImportError:
        pass
    if shutil.which("yt-dlp"):
        return ["yt-dlp"]
    return [sys.executable, "-m", "yt_dlp"]


def _js_runtime_args() -> list[str]:
    """YouTube extraction needs a JS runtime (deno by default, else node).

    Without one, yt-dlp falls back to app clients whose media URLs are
    rejected with HTTP 403, so enable node whenever deno is absent.
    """
    if shutil.which("deno"):
        return []
    node = shutil.which("node") or shutil.which("nodejs")
    if node:
        return ["--js-runtimes", f"node:{node}"]
    return []


def _run_probe(url: str, extra: list[str] | None = None) -> dict[str, Any]:
    cmd = ytdlp_base() + _js_runtime_args() + [
        "--dump-single-json",
        "--no-warnings",
        "--no-playlist",
        "--skip-download",
        "--socket-timeout", "10",
        "--retries", "1",
    ]
    if extra:
        cmd += extra
    cmd.append(url)
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=90)
    except FileNotFoundError as exc:
        raise TdmError("yt-dlp is not installed. Run: pipx install yt-dlp") from exc
    except subprocess.TimeoutExpired as exc:
        raise TdmError(f"Timed out probing {url}") from exc

    if proc.returncode != 0:
        msg = (proc.stderr or proc.stdout).strip().splitlines()
        detail = msg[-1] if msg else "unknown error"
        raise TdmError(f"Could not read link: {detail}")

    lines = [l for l in proc.stdout.splitlines() if l.strip().startswith("{")]
    if not lines:
        raise TdmError("No metadata returned by yt-dlp")
    try:
        return json.loads(lines[-1])
    except json.JSONDecodeError as exc:
        raise TdmError("Invalid metadata from yt-dlp") from exc


def human_size(n: int | float | None) -> str:
    if not n or n <= 0:
        return "?"
    for unit in ("B", "KB", "MB", "GB"):
        if n < 1024:
            return f"{n:.0f}{unit}" if unit == "B" else f"{n:.1f}{unit}"
        n /= 1024
    return f"{n:.1f}TB"


def _sanitize(name: str, max_bytes: int = 180) -> str:
    """Sanitize a name the same way yt-dlp does for output templates."""
    try:
        from yt_dlp.utils import sanitize_filename
        clean = sanitize_filename(name, restricted=False)
    except (ImportError, TypeError):
        clean = re.sub(r'[\\/:*?"<>|]+', "_", name).strip()
    data = clean.encode("utf-8", errors="ignore")
    if len(data) > max_bytes:
        clean = data[:max_bytes].decode("utf-8", errors="ignore")
    return clean


def media_base_name(title: str, media_id: str = "", max_bytes: int = 180) -> str:
    """Build the filename base yt-dlp would use for a media item."""
    base = _sanitize(title, max_bytes)
    if media_id:
        base = f"{base} [{_sanitize(str(media_id), 80)}]"
    return base


def next_available_name(base: str, output_dir: Path) -> str:
    """Return base, or base-N if a file with that base already exists."""
    clean = _sanitize(base, 220)
    try:
        names = [p.name for p in output_dir.iterdir()]
    except OSError:
        names = []
    exists = lambda stem: any(
        n.startswith(f"{stem}.") or n.startswith(f"{stem}-") for n in names
    )
    if not exists(clean):
        return clean
    n = 1
    while exists(f"{clean}-{n}"):
        n += 1
    return f"{clean}-{n}"


@dataclass
class MediaFormat:
    id: str
    label: str
    kind: str  # video | audio | image | combined
    ext: str
    quality: str
    size: int | None = None
    filesize_approx: int | None = None
    width: int | None = None
    height: int | None = None
    fps: float | None = None
    vcodec: str = "none"
    acodec: str = "none"
    protocol: str = ""
    url: str = ""

    @property
    def size_text(self) -> str:
        return human_size(self.size or self.filesize_approx)

    @property
    def quality_label(self) -> str:
        if self.height:
            return f"{self.height}p" + (f" {self.fps:.0f}fps" if self.fps and self.fps > 30 else "")
        return str(self.quality or self.label)


@dataclass
class MediaItem:
    url: str
    title: str
    duration: int | None
    media_id: str = ""
    uploader: str = ""
    description: str = ""
    formats: list[MediaFormat] = field(default_factory=list)
    thumbnails: list[MediaFormat] = field(default_factory=list)
    is_playlist: bool = False
    playlist_entries: list["MediaItem"] = field(default_factory=list)

    @property
    def duration_text(self) -> str:
        if not self.duration:
            return "?"
        m, s = divmod(int(self.duration), 60)
        h, m = divmod(m, 60)
        return f"{h}h{m:02d}m{s:02d}s" if h else f"{m}m{s:02d}s"

    @property
    def has_mixed(self) -> bool:
        return any(f.kind == "video-only" for f in self.formats) and any(
            f.kind == "audio" for f in self.formats
        )


def _thumbnails(info: dict[str, Any]) -> list[MediaFormat]:
    out: list[MediaFormat] = []
    for i, t in enumerate(info.get("thumbnails") or []):
        url = t.get("url")
        if not url:
            continue
        width, height = t.get("width"), t.get("height")
        out.append(
            MediaFormat(
                id=str(t.get("id", f"thumb-{i}")),
                label=t.get("id") or f"thumbnail {i+1}",
                kind="image",
                ext=(t.get("ext") or "jpg").lower(),
                quality=f"{width}x{height}" if width and height else (t.get("id") or "image"),
                width=width,
                height=height,
                url=url,
                protocol=t.get("protocol", ""),
            )
        )
    # keep largest first, dedupe by dimensions
    seen: set[tuple[Any, Any]] = set()
    unique: list[MediaFormat] = []
    for f in sorted(out, key=lambda f: (f.width or 0) * (f.height or 0), reverse=True):
        key = (f.width, f.height)
        if key in seen:
            continue
        seen.add(key)
        unique.append(f)
    return unique[:12]


def _formats(info: dict[str, Any]) -> list[MediaFormat]:
    out: list[MediaFormat] = []
    fmt_list = info.get("formats") or []
    # Direct media files (no adaptive formats) expose a single entry with
    # unknown codecs. Treat them as a combined stream and download as-is.
    for f in fmt_list:
        # Storyboard formats (sb0..., .mhtml) are sprite sheets, not media.
        if (f.get("ext") or "").lower() == "mhtml" or (f.get("protocol") or "") == "mhtml":
            continue
        vcodec = f.get("vcodec") or "none"
        acodec = f.get("acodec") or "none"
        if vcodec == "none" and acodec == "none":
            if not (f.get("url") or f.get("format_id")):
                continue
            kind = "combined"
        elif vcodec != "none" and acodec != "none":
            kind = "combined"
        elif vcodec != "none":
            kind = "video-only"
        else:
            kind = "audio"
        out.append(
            MediaFormat(
                id=str(f.get("format_id", "?")),
                label=str(f.get("format_note") or f.get("quality") or f.get("format_id") or "?"),
                kind=kind,
                ext=(f.get("ext") or "bin").lower(),
                quality=str(f.get("quality") or f.get("format_note") or ""),
                size=f.get("filesize"),
                filesize_approx=f.get("filesize_approx") or f.get("-filesize_approx"),
                width=f.get("width"),
                height=f.get("height"),
                fps=f.get("fps"),
                vcodec=vcodec,
                acodec=acodec,
                protocol=f.get("protocol", ""),
            )
        )
    return out


def probe(url: str, include_playlist: bool = True) -> MediaItem:
    """Probe a URL and return metadata + available formats."""
    extra = [] if include_playlist else ["--no-playlist"]
    info = _run_probe(url, extra)

    if info.get("_type") == "playlist" or info.get("entries") is not None:
        entries = []
        for i, e in enumerate(info.get("entries") or []):
            if not e:
                continue
            entries.append(
                MediaItem(
                    url=e.get("webpage_url") or e.get("url") or url,
                    title=e.get("title") or f"Entry {i+1}",
                    duration=e.get("duration"),
                    media_id=str(e.get("id") or ""),
                    uploader=e.get("uploader", ""),
                    formats=_formats(e),
                    thumbnails=_thumbnails(e),
                )
            )
        return MediaItem(
            url=url,
            title=info.get("title") or "Playlist",
            duration=None,
            media_id=str(info.get("id") or ""),
            uploader=info.get("uploader", ""),
            is_playlist=True,
            playlist_entries=entries,
        )

    return MediaItem(
        url=url,
        title=info.get("title") or url,
        duration=info.get("duration"),
        media_id=str(info.get("id") or ""),
        uploader=info.get("uploader") or info.get("channel") or "",
        description=(info.get("description") or "")[:500],
        formats=_formats(info),
        thumbnails=_thumbnails(info),
    )


@dataclass
class DownloadTask:
    url: str
    label: str
    format_id: str | None = None
    mode: str = "auto"  # auto | video | audio | image | merge
    output_dir: Path = field(default_factory=lambda: Settings.load().download_path)
    extra_format: str | None = None  # second format id for merging video+audio
    thumbnail_url: str | None = None
    subtitle: bool = False
    settings: Settings = field(default_factory=Settings.load)
    base_name: str = ""  # desired filename base; serial added if it already exists

    def output_template(self) -> str:
        """Resolve a unique output template at download time."""
        base = self.base_name or media_base_name(self.label)
        unique = next_available_name(base, self.output_dir)
        return str(self.output_dir / f"{unique}.%(ext)s")

    def build_command(self) -> list[str]:
        s = self.settings
        template = self.output_template()
        cmd = ytdlp_base() + _js_runtime_args() + [
            "--no-playlist",
            "--continue",
            "--socket-timeout", str(s.socket_timeout),
            "--retries", str(s.retries),
            "--fragment-retries", str(s.fragment_retries),
            "--concurrent-fragments", str(s.concurrent_fragments),
            "--newline",
            "--progress",
            "--no-colors",
            "-o", template,
        ]
        if (s.throttled_rate or "").strip():
            cmd += ["--throttled-rate", s.throttled_rate.strip()]
        if self.mode == "image" and self.thumbnail_url:
            return cmd + ["--no-warnings", "-o", template, self.thumbnail_url]
        if self.mode == "audio":
            cmd += ["-x", "--audio-format", s.audio_format]
        elif self.mode == "merge" and self.extra_format:
            cmd += ["-f", f"{self.format_id}+{self.extra_format}",
                    "--merge-output-format", s.merge_format]
        elif self.format_id:
            cmd += ["-f", self.format_id]
        elif self.mode == "video":
            cmd += ["-f", s.video_format]
        elif self.mode == "auto":
            cmd += ["-f", s.video_format]
        if self.subtitle or s.write_subtitles:
            cmd += ["--write-subs", "--write-auto-subs", "--sub-langs", s.subtitle_langs]
        cmd.append(self.url)
        return cmd


@dataclass
class DownloadResult:
    success: bool
    message: str
    paths: list[str] = field(default_factory=list)
    speed: str = ""
    eta: str = ""


# [download]  45.2% of    2.72MiB at  1.04MiB/s ETA 00:03
PROGRESS_RE = re.compile(
    r"(\d{1,3}(?:\.\d+)?)%\s+of\s+~?[\d.]+\w+\s+at\s+(\S+)\s+ETA\s+(\S+)"
)
DEST_RE = re.compile(r"Destination:\s+(.+)")
MERGE_RE = re.compile(r'Merging formats into "(.+)"')
ALREADY_RE = re.compile(r"(?:\[download\]\s+)?(/.+?)\s+has already been downloaded")


def download(
    task: DownloadTask,
    on_progress: Callable[[float, str, str], None] | None = None,
) -> DownloadResult:
    """Run a single download, reporting progress and final file paths."""
    task.output_dir.mkdir(parents=True, exist_ok=True)
    cmd = task.build_command()
    try:
        proc = subprocess.Popen(
            cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
            text=True, bufsize=1,
        )
    except FileNotFoundError as exc:
        return DownloadResult(False, f"yt-dlp not found: {exc}")

    last = ""
    paths: list[str] = []
    speed = eta = ""
    assert proc.stdout is not None
    for line in proc.stdout:
        line = line.rstrip()
        if not line:
            continue
        if m := PROGRESS_RE.search(line):
            pct, speed, eta = m.group(1), m.group(2), m.group(3)
            if on_progress:
                on_progress(min(float(pct), 100.0), speed, eta)
        if m := MERGE_RE.search(line):
            # Final merged file replaces the intermediate format files.
            merged = m.group(1).strip()
            paths = [merged]
        if m := DEST_RE.search(line):
            path = m.group(1).strip()
            if path.endswith(".part"):
                path = path[:-5]
            if path not in paths:
                paths.append(path)
        if m := ALREADY_RE.search(line):
            path = m.group(1).strip()
            if path not in paths:
                paths.append(path)
        last = line
    code = proc.wait()
    if code != 0:
        return DownloadResult(False, last or f"yt-dlp exited with code {code}", paths, speed, eta)
    return DownloadResult(True, "Downloaded", paths, speed, eta)
