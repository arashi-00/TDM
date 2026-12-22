"""Textual TUI for TDM: a two-pane workspace for queuing and downloading media.

Layout (main screen)::

    ┌ TDM · Terminal Download Manager          queue │ found │ saved ─┐  top bar + stats
    │ [Add] [Probe] [Download] [Settings] [Clear] [ⓘ Help]            │  toolbar
    │ ┌─ Queue ────┐ ┌─ Workspace ────────────────────────────────┐  │
    │ │ 01 link…   │ │  found-media cards / live download rows     │  │
    │ └────────────┘ └────────────────────────────────────────────┘  │
    │ status ............ overall progress                           ┘

The workspace swaps between an empty state, the found-media list and the
live download view; the queue pane always shows every link and its state.
"""
from __future__ import annotations

import asyncio
import re
import shutil
from dataclasses import dataclass

from rich.text import Text
from textual import on, work
from textual.app import App, ComposeResult
from textual.binding import Binding
from textual.containers import Horizontal, Vertical, VerticalScroll
from textual.screen import ModalScreen, Screen
from textual.widgets import (
    Button,
    Checkbox,
    Footer,
    Input,
    ListItem,
    ListView,
    ProgressBar,
    Static,
    TextArea,
)

from . import __version__
from .core import (
    DownloadTask,
    MediaFormat,
    MediaItem,
    TdmError,
    download,
    media_base_name,
    probe,
)
from .settings import Settings
from .theme import BASE_CSS, ERROR_HEX, SUCCESS_HEX, current_accent_hex, register_theme

SPINNER_FRAMES = "⠋⠙⠹⠸⠼⠴⠦⠧⠇⠏"
KIND_LABELS = {"video-only": "Video", "audio": "Audio", "combined": "A/V", "image": "Image"}


def _fmt_label(f: MediaFormat) -> str:
    kind = KIND_LABELS.get(f.kind, f.kind.title())
    return f"{f.quality_label:<12} {kind:<6} {f.ext:<5} {f.size_text:>9}"


def _set_bar(bar: ProgressBar, pct: float) -> None:
    """Set a ProgressBar across Textual versions (API changed in 8.x)."""
    if hasattr(bar, "update_progress"):
        bar.update_progress(pct)
    else:
        bar.progress = pct


def _best_format_index(formats: list[MediaFormat]) -> int | None:
    """Index of the most attractive video-bearing format (for the ★ badge)."""
    candidates = [i for i, f in enumerate(formats) if f.kind in ("video-only", "combined")]
    if not candidates:
        return None
    return max(candidates, key=lambda i: (formats[i].height or 0, formats[i].fps or 0))


@dataclass
class Selection:
    item: MediaItem
    formats: list[MediaFormat]
    mode: str = "auto"


# ---------------------------------------------------------------------------
# Format picker
# ---------------------------------------------------------------------------

class QualityScreen(ModalScreen[list[Selection] | None]):
    """Modal to pick formats for a single media item."""

    BINDINGS = [
        Binding("escape", "cancel", "Cancel"),
        Binding("a", "select_all", "All"),
        Binding("n", "select_none", "None"),
        # priority: a focused Checkbox would otherwise consume Enter as a toggle
        Binding("enter", "confirm", "Download", priority=True),
    ]

    CSS = BASE_CSS + """
    QualityScreen { align: center middle; background: $background 70%; }
    #qbox {
        width: 92%; max-width: 96; height: 92%; max-height: 44;
        background: $surface; border: round $accent; padding: 1 2;
    }
    #qeyebrow { color: $accent; text-style: bold; height: 1; }
    #qtitle { width: 100%; text-overflow: ellipsis; text-style: bold; height: auto; max-height: 2; }
    #qmeta { color: $text-muted; margin-bottom: 1; height: 1; }
    #qcount { color: $accent; text-style: bold; height: 1; margin-bottom: 1; }
    #qlist { height: 1fr; border: none; background: transparent; padding: 0; }
    #qlist Checkbox { margin: 0 0 0 1; border: none; background: transparent; height: 1; padding: 0; }
    #qlist Checkbox:focus { background: $panel; }
    .qgroup { color: $accent; text-style: bold; margin: 1 0 0 0; height: 1; }
    #qactions { height: 3; layout: horizontal; margin-top: 1; }
    #qactions Button { margin-right: 1; width: 1fr; }
    #qactions Button:last-child { margin-right: 0; }
    #qhint { color: $text-muted; margin-top: 1; height: 1; }
    """

    def __init__(self, item: MediaItem):
        super().__init__()
        self.item = item
        self.checked: set[int] = set()
        self.mode = "auto"

    def compose(self) -> ComposeResult:
        with Vertical(id="qbox"):
            yield Static("CHOOSE FORMATS", id="qeyebrow")
            yield Static(_plain(self.item.title), id="qtitle")
            meta = self.item.duration_text
            if self.item.uploader:
                meta += f"  ·  {self.item.uploader}"
            meta += (
                f"  ·  {len(self.item.formats)} video/audio"
                f"  ·  {len(self.item.thumbnails)} image(s)"
            )
            yield Static(meta, id="qmeta")
            yield Static(self._count_text(), id="qcount")
            best = _best_format_index(self.item.formats)
            with VerticalScroll(id="qlist"):
                if self.item.formats:
                    yield Static(f"VIDEO & AUDIO — {len(self.item.formats)}", classes="qgroup")
                    for i, f in enumerate(self.item.formats):
                        hexcol = current_accent_hex(getattr(self, "app", None))
                        badge = f"  [{hexcol}][BEST][/{hexcol}]" if i == best else ""
                        yield Checkbox(
                            _fmt_label(f) + badge + f"  [dim]{_escape(f.label)}[/dim]",
                            id=f"f{i}",
                        )
                if self.item.thumbnails:
                    yield Static(f"IMAGES — {len(self.item.thumbnails)}", classes="qgroup")
                    for j, f in enumerate(self.item.thumbnails):
                        idx = len(self.item.formats) + j
                        yield Checkbox(
                            f"{f.quality:<12} {'Image':<6} {f.ext:<5} {'':>9}  [dim]{_escape(f.label)}[/dim]",
                            id=f"f{idx}",
                        )
                if not self.item.formats and not self.item.thumbnails:
                    yield Static("No formats found — the best default will be used.", classes="dim")
            with Horizontal(id="qactions"):
                yield Button("Best (auto)", id="best")
                yield Button("All (a)", id="all")
                yield Button("None (n)", id="none")
                yield Button("Cancel (esc)", variant="error", id="cancel")
                yield Button("Download", variant="success", id="ok")
            yield Static(
                "↑↓ move · space toggle · a all · n none · enter download · esc cancel",
                id="qhint",
            )

    def on_mount(self) -> None:
        # Focus the first checkbox so ↑↓/space work immediately; otherwise
        # focus lands on the scroll container and keys just scroll it.
        boxes = list(self.query(Checkbox))
        if boxes:
            boxes[0].focus()

    def _count_text(self) -> str:
        if not self.checked:
            return "Nothing picked — best automatic format will be used"
        return f"{len(self.checked)} format(s) picked"

    def _update_count(self) -> None:
        self.query_one("#qcount", Static).update(self._count_text())

    @on(Checkbox.Changed)
    def on_check(self, event: Checkbox.Changed) -> None:
        idx = int(event.checkbox.id[1:])
        if event.value:
            self.checked.add(idx)
        else:
            self.checked.discard(idx)
        self._update_count()

    @on(Button.Pressed, "#all")
    def all_formats(self) -> None:
        for c in self.query(Checkbox):
            c.value = True
        self._update_count()
        self.notify("All formats selected")

    def action_select_all(self) -> None:
        self.all_formats()

    @on(Button.Pressed, "#none")
    def none_formats(self) -> None:
        self._clear_checks()

    def action_select_none(self) -> None:
        self.none_formats()

    def _clear_checks(self) -> None:
        for c in self.query(Checkbox):
            c.value = False
        self.checked.clear()
        self._update_count()

    @on(Button.Pressed, "#best")
    def best_format(self) -> None:
        self._clear_checks()
        self.notify("Best automatic format will be used")

    def action_cancel(self) -> None:
        self.dismiss(None)

    @on(Button.Pressed, "#cancel")
    def cancel_btn(self) -> None:
        self.dismiss(None)

    @on(Button.Pressed, "#ok")
    def action_confirm(self) -> None:
        chosen: list[Selection] = []
        all_formats = self.item.formats + self.item.thumbnails
        for idx in sorted(self.checked):
            if idx >= len(all_formats):
                continue
            f = all_formats[idx]
            if f.kind == "image":
                chosen.append(Selection(self.item, [f], mode="image"))
            else:
                chosen.append(Selection(self.item, [f], mode=f.kind))
        if not chosen:
            chosen.append(Selection(self.item, self.item.formats, mode="auto"))
        self.dismiss(chosen)


def _escape(text: str) -> str:
    """Escape rich markup in user-controlled text."""
    return str(text).replace("\\", "\\\\").replace("[", "\\[")


def _plain(text: str):
    return Text(text)


# ---------------------------------------------------------------------------
# URL entry / confirm / help modals
# ---------------------------------------------------------------------------

class UrlScreen(ModalScreen[list[str] | None]):
    """Modal for typing/pasting URLs — multi-line, with a live link count."""

    BINDINGS = [
        Binding("escape", "cancel", "Done"),
        Binding("ctrl+enter", "submit", "Add links"),
    ]

    CSS = BASE_CSS + """
    UrlScreen { align: center middle; background: $background 70%; }
    #urlbox {
        width: 92%; max-width: 84; height: auto; max-height: 90%;
        background: $surface; border: round $accent; padding: 1 2;
    }
    #urltitle { text-style: bold; height: 1; }
    #urlsub { color: $text-muted; height: 1; margin-bottom: 1; }
    #urlinput { height: 7; margin-bottom: 1; }
    #urlcount { color: $accent; text-style: bold; height: 1; }
    #urlactions { height: 3; layout: horizontal; margin-top: 1; }
    #urlactions Button { width: 1fr; margin-right: 1; }
    #urlactions Button:last-child { margin-right: 0; }
    #urlhint { color: $text-muted; height: 1; margin-top: 1; }
    """

    def __init__(self, existing: list[str]):
        super().__init__()
        self.existing = list(existing)

    def compose(self) -> ComposeResult:
        with Vertical(id="urlbox"):
            _hex = current_accent_hex(getattr(self, "app", None))
            yield Static("Add links", id="urltitle")
            yield Static("Paste one link per line (or space-separated).", id="urlsub")
            yield TextArea(
                placeholder="https://youtube.com/watch?v=…\nhttps://…",
                id="urlinput",
            )
            yield Static("0 link(s) ready", id="urlcount")
            with Horizontal(id="urlactions"):
                yield Button("Add links", variant="success", id="add")
                yield Button("Cancel (esc)", variant="error", id="cancel")
            yield Static("ctrl+enter add · esc cancel", id="urlhint")

    def on_mount(self) -> None:
        self.query_one("#urlinput", TextArea).focus()

    def on_key(self, event) -> None:  # ctrl+enter submits from the text area
        if event.key == "ctrl+enter":
            self._submit()
            event.stop()
            event.prevent_default()

    @staticmethod
    def _parse(value: str) -> list[str]:
        urls = [u for u in re.split(r"\s+", value.strip()) if u]
        return [u for u in urls if u.startswith(("http://", "https://"))]

    @on(TextArea.Changed, "#urlinput")
    def changed(self, event: TextArea.Changed) -> None:
        count = len(self._parse(event.text_area.text))
        self.query_one("#urlcount", Static).update(f"{count} link(s) ready")

    def _submit(self) -> None:
        value = self.query_one("#urlinput", TextArea).text
        urls = self._parse(value)
        merged = list(self.existing)
        for u in urls:
            if u not in merged:
                merged.append(u)
        self.dismiss(merged)

    def action_submit(self) -> None:
        self._submit()

    @on(Button.Pressed, "#add")
    def add_btn(self) -> None:
        self._submit()

    def action_cancel(self) -> None:
        self.dismiss(self.existing)

    @on(Button.Pressed, "#cancel")
    def cancel_btn(self) -> None:
        self.dismiss(self.existing)


class ConfirmScreen(ModalScreen[bool]):
    BINDINGS = [
        Binding("escape", "cancel", "No"),
        Binding("enter", "confirm", "Yes"),
    ]

    CSS = BASE_CSS + """
    ConfirmScreen { align: center middle; background: $background 70%; }
    #cb {
        width: 90%; max-width: 64; height: auto;
        background: $surface; border: round $warning; padding: 1 2;
    }
    #ctitle { color: $warning; text-style: bold; height: 1; }
    #cm { margin: 1 0; height: auto; }
    #cactions { height: 3; layout: horizontal; }
    #cactions Button { width: 1fr; margin-right: 1; }
    #cactions Button:last-child { margin-right: 0; }
    """

    def __init__(self, message: str):
        super().__init__()
        self.message = message

    def compose(self) -> ComposeResult:
        with Vertical(id="cb"):
            yield Static("Confirm", id="ctitle")
            yield Static(_escape(self.message), id="cm")
            with Horizontal(id="cactions"):
                yield Button("Yes", variant="success", id="yes")
                yield Button("No (esc)", variant="error", id="no")

    def action_confirm(self) -> None:
        self.dismiss(True)

    def action_cancel(self) -> None:
        self.dismiss(False)

    @on(Button.Pressed, "#yes")
    def yes(self) -> None:
        self.dismiss(True)

    @on(Button.Pressed, "#no")
    def no(self) -> None:
        self.dismiss(False)


HELP_ROWS = [
    ("a", "Add links"),
    ("r", "Probe / refresh links"),
    ("d", "Start download"),
    ("c", "Clear queue"),
    ("s", "Settings"),
    ("?", "This help"),
    ("q", "Quit"),
    ("↑↓ / ↵", "Navigate lists, open the format picker"),
    ("space", "Toggle a format in the picker"),
]


class HelpScreen(ModalScreen[None]):
    BINDINGS = [Binding("escape", "close", "Close"), Binding("enter", "close", "Close")]

    CSS = BASE_CSS + """
    HelpScreen { align: center middle; background: $background 70%; }
    #hbox {
        width: 90%; max-width: 64; height: auto;
        background: $surface; border: round $accent; padding: 1 2;
    }
    #htitle { color: $accent; text-style: bold; height: 1; margin-bottom: 1; }
    .hrow { height: 1; }
    .hkey { color: $accent; text-style: bold; width: 10; }
    #hclose { width: 1fr; margin-top: 1; }
    """

    def compose(self) -> ComposeResult:
        with Vertical(id="hbox"):
            yield Static("Keyboard shortcuts", id="htitle")
            for key, desc in HELP_ROWS:
                with Horizontal(classes="hrow"):
                    yield Static(key, classes="hkey")
                    yield Static(desc)
            yield Button("Close (esc)", id="hclose")

    def action_close(self) -> None:
        self.dismiss(None)

    @on(Button.Pressed, "#hclose")
    def close_btn(self) -> None:
        self.dismiss(None)


# ---------------------------------------------------------------------------
# Download rows
# ---------------------------------------------------------------------------

class DownloadRow(Vertical):
    """One download: title + status, a real progress bar, speed/ETA, path."""

    DEFAULT_CSS = """
    DownloadRow {
        height: 6; margin: 0 0 1 0; padding: 0 1;
        background: $surface; border: round $panel;
    }
    DownloadRow Horizontal { height: 1; }
    DownloadRow .dtitle { width: 1fr; min-width: 0; text-overflow: ellipsis; text-style: bold; }
    DownloadRow .dstatus { width: 12; text-align: right; }
    DownloadRow ProgressBar { height: 1; width: 100%; margin: 0 0; }
    DownloadRow .dmeta { color: $text-muted; height: 1; }
    DownloadRow .dpath { color: $success; height: auto; display: none; }
    """

    def __init__(self, label: str):
        super().__init__()
        self.label = label
        self.status = "queued"
        self.pct = 0.0
        self.speed = ""
        self.eta = ""
        self.path = ""
        self._frame = 0
        self._timer = None

    def compose(self) -> ComposeResult:
        with Horizontal():
            yield Static("", id="dicon", classes="dtitle")
            yield Static("", id="dstatus", classes="dstatus")
        yield ProgressBar(total=100, show_percentage=False, show_eta=False, id="dbar")
        yield Static("", id="dmeta", classes="dmeta")
        yield Static("", id="dpath", classes="dpath")
        self._render_text()

    # -- rendering ---------------------------------------------------------
    def _render_text(self) -> None:
        try:
            icon = self.query_one("#dicon", Static)
            status = self.query_one("#dstatus", Static)
            meta = self.query_one("#dmeta", Static)
        except Exception:
            return
        spinner = SPINNER_FRAMES[self._frame % len(SPINNER_FRAMES)]
        glyph, style = {
            "queued": ("○", "dim"),
            "running": (spinner, current_accent_hex(getattr(self, "app", None))),
            "done": ("✓", SUCCESS_HEX),
            "error": ("✗", ERROR_HEX),
        }.get(self.status, ("○", "dim"))
        text = Text()
        text.append(f"{glyph}  ", style=style)
        text.append(self.label, style="bold" if self.status == "running" else "")
        icon.update(text)

        label, sstyle = {
            "queued": ("queued", "dim"),
            "running": ("downloading", current_accent_hex(getattr(self, "app", None))),
            "done": ("done", SUCCESS_HEX),
            "error": ("failed", ERROR_HEX),
        }.get(self.status, (self.status, ""))
        status.update(Text(label, style=sstyle))

        if self.status == "running":
            meta.update(f"{self.pct:5.1f}%   {self.speed}   ETA {self.eta}".strip())
        elif self.status == "done":
            meta.update("complete")
        elif self.status == "error":
            meta.update("see notification for details")
        else:
            meta.update("waiting…")

    def _set_path(self, path: str) -> None:
        if not path:
            return
        widget = self.query_one("#dpath", Static)
        widget.update(Text(f"↳ {path}", style=SUCCESS_HEX))
        widget.styles.display = "block"

    # -- public API (unchanged signature) -----------------------------------
    def update_status(self, status: str, pct: float = 0.0,
                      speed: str = "", eta: str = "", path: str = "") -> None:
        self.status = status
        self.pct = max(0.0, min(100.0, pct))
        if speed:
            self.speed = speed
        if eta:
            self.eta = eta
        if path:
            self.path = path
        try:
            bar = self.query_one("#dbar", ProgressBar)
        except Exception:
            pass
        else:
            _set_bar(bar, self.pct)
        self._render_text()
        if path:
            self._set_path(path)
        if status == "running" and self._timer is None:
            self._timer = self.set_interval(0.12, self._tick_spinner)
        elif status in ("done", "error") and self._timer is not None:
            self._timer.stop()
            self._timer = None

    def _tick_spinner(self) -> None:
        self._frame += 1
        if self.status == "running":
            self._render_text()


# ---------------------------------------------------------------------------
# Main screen
# ---------------------------------------------------------------------------

class MainScreen(Screen):
    CSS = BASE_CSS + """
    MainScreen { layout: vertical; padding: 0 1; }

    #topbar { height: 4; margin-top: 1; }
    #brand { width: auto; margin-right: 2; }
    #brand-name { text-style: bold; height: 1; }
    #brand-sub { color: $text-muted; height: 1; }
    #stats { width: 1fr; layout: horizontal; }
    .stat { width: 14; height: 4; background: $surface; border: round $panel; padding: 0 1; margin-right: 1; }
    .stat-dir { width: 1fr; margin-right: 0; }
    .stat-label { color: $text-muted; height: 1; }
    .stat-value { color: $text; text-style: bold; height: 1; text-overflow: ellipsis; }

    #toolbar { height: 3; margin: 1 0; layout: horizontal; }
    #toolbar Button { width: 1fr; margin-right: 1; }
    #toolbar Button:last-child { margin-right: 0; }
    #toolbar Button.-success { text-style: bold; }

    #body { height: 1fr; }
    #queue-panel { width: 30%; min-width: 24; height: 1fr; margin-right: 1; padding: 0 1; }
    .panel-title { color: $accent; text-style: bold; height: 1; margin: 1 0; }
    #queue-list { height: 1fr; border: none; background: transparent; }
    #queue-list ListItem { padding: 0 1; border: none; height: auto; }
    #queue-list ListItem.-highlight { background: $panel; }
    .queue-empty { color: $text-muted; padding: 1 1; }
    .queue-label { width: 100%; height: 1; text-overflow: ellipsis; }
    .panel-hint { color: $text-muted; height: 1; margin: 1 0; }

    #workspace { width: 1fr; height: 1fr; }
    #ws-head { height: 1; margin-bottom: 1; }
    #ws-title { text-style: bold; width: auto; margin-right: 2; }
    #ws-sub { color: $text-muted; width: 1fr; text-overflow: ellipsis; }

    #empty-view { height: 1fr; align: center middle; padding: 1 4; }
    #empty-icon { color: $accent; text-align: center; width: 100%; text-style: bold; }
    #empty-title { text-align: center; width: 100%; text-style: bold; margin-bottom: 1; }
    #empty-body { text-align: center; width: 100%; color: $text-muted; height: auto; }

    #found-list { height: 1fr; border: none; background: transparent; }
    #found-list ListItem {
        padding: 0 1; margin-bottom: 1; height: 4;
        background: $surface; border: round $panel;
    }
    .found-card { height: 2; }
    #found-list ListItem.-highlight { border: round $accent; background: $panel; }
    .found-title { text-style: bold; text-overflow: ellipsis; height: 1; }
    .found-meta { color: $text-muted; text-overflow: ellipsis; height: 1; }
    .found-badge { color: $success; text-style: bold; }

    #download-view { height: 1fr; border: none; background: transparent; padding: 0; }
    #rows { height: auto; }

    #overall-wrap { height: 1; margin-top: 1; display: none; }
    #overall-label { width: 9; color: $text-muted; }
    #overall { width: 1fr; height: 1; }
    #overall-pct { width: 10; text-align: right; color: $accent; text-style: bold; }

    #statusbar {
        height: 1; margin-top: 1; background: $surface; color: $text-muted;
        padding: 0 1; text-overflow: ellipsis;
    }
    """

    BINDINGS = [
        Binding("q", "quit", "Quit"),
        Binding("a", "add_urls", "Add links"),
        Binding("r", "probe_button", "Probe all"),
        Binding("d", "start_download", "Download"),
        Binding("c", "clear", "Clear"),
        Binding("s", "open_settings", "Settings"),
        Binding("question_mark", "open_help", "Help"),
    ]

    def __init__(self, urls: list[str]):
        super().__init__()
        self.urls = list(urls)
        self.items: list[MediaItem] = []
        self.item_errors: dict[str, str] = {}
        self.chosen: list[Selection] = []
        self.tasks: list[DownloadTask] = []
        self.rows: list[DownloadRow] = []
        self.settings = Settings.load()
        self._probing = False
        self._downloading = False
        self._has_probed = False

    # -- layout ------------------------------------------------------------
    def compose(self) -> ComposeResult:
        with Horizontal(id="topbar"):
            with Vertical(id="brand"):
                yield Static(Text.assemble(
                    ("TDM", "bold"), ("  Terminal Download Manager", "dim"),
                ), id="brand-name")
                yield Static(
                    f"v{__version__} · yt-dlp powered · "
                    f"{'yt-dlp found' if shutil.which('yt-dlp') else 'python yt_dlp'}",
                    id="brand-sub",
                )
            with Horizontal(id="stats"):
                with Vertical(classes="stat"):
                    yield Static("QUEUED", classes="stat-label")
                    yield Static("0", id="stat-queue", classes="stat-value")
                with Vertical(classes="stat"):
                    yield Static("FOUND", classes="stat-label")
                    yield Static("—", id="stat-found", classes="stat-value")
                with Vertical(classes="stat"):
                    yield Static("SELECTED", classes="stat-label")
                    yield Static("0", id="stat-selected", classes="stat-value")
                with Vertical(classes="stat stat-dir"):
                    yield Static("SAVES TO", classes="stat-label")
                    yield Static(str(self.settings.download_dir), id="stat-dir", classes="stat-value")

        with Horizontal(id="toolbar"):
            yield Button("Add links", id="add")
            yield Button("Probe", variant="primary", id="probe")
            yield Button("Download", variant="success", id="download")
            yield Button("Settings", id="settings")
            yield Button("Clear", variant="error", id="clear")
            yield Button("? Help", id="help")

        with Horizontal(id="body"):
            with Vertical(id="queue-panel", classes="card"):
                yield Static("QUEUE", classes="panel-title")
                yield ListView(id="queue-list")
                yield Static("a add · click a link to open it", classes="panel-hint")
            with Vertical(id="workspace"):
                with Horizontal(id="ws-head"):
                    yield Static("Workspace", id="ws-title")
                    yield Static("", id="ws-sub")
                with Vertical(id="empty-view", classes="card"):
                    yield Static("↓", id="empty-icon")
                    yield Static("No links yet", id="empty-title")
                    yield Static(
                        "Press a (or Add links) and paste URLs,\nor pass them on the command line:  tdm URL…",
                        id="empty-body",
                    )
                yield ListView(id="found-list")
                with VerticalScroll(id="download-view"):
                    yield Vertical(id="rows")
                with Horizontal(id="overall-wrap"):
                    yield Static("Overall", id="overall-label")
                    yield ProgressBar(total=100, show_percentage=False, show_eta=False, id="overall")
                    yield Static("", id="overall-pct")

        yield Static("ready", id="statusbar")
        yield Footer()

    async def on_mount(self) -> None:
        await self._render_urls()
        self._show_view("empty")
        self._refresh_chrome()
        if self.urls:
            self.probe_all()

    # -- helpers -------------------------------------------------------------
    def _status(self, msg: str) -> None:
        self.query_one("#statusbar", Static).update(msg)

    def _busy(self) -> bool:
        return self._probing or self._downloading

    def _show_view(self, view: str) -> None:
        self.query_one("#empty-view", Vertical).styles.display = (
            "block" if view == "empty" else "none"
        )
        self.query_one("#found-list", ListView).styles.display = (
            "block" if view == "found" else "none"
        )
        self.query_one("#download-view", VerticalScroll).styles.display = (
            "block" if view == "download" else "none"
        )

    def _set_workspace(self, title: str, sub: str = "") -> None:
        self.query_one("#ws-title", Static).update(title)
        self.query_one("#ws-sub", Static).update(sub)

    def _set_empty(self, title: str, body: str) -> None:
        self.query_one("#empty-title", Static).update(title)
        self.query_one("#empty-body", Static).update(body)

    def _refresh_chrome(self) -> None:
        found_ok = sum(1 for it in self.items if it.url not in self.item_errors)
        selected_items = len({s.item.url for s in self.chosen})
        self.query_one("#stat-queue", Static).update(str(len(self.urls)))
        self.query_one(
            "#stat-found", Static
        ).update(f"{found_ok}/{len(self.items)}" if self._has_probed else "—")
        selected = self.query_one("#stat-selected", Static)
        selected.update(
            f"{selected_items} item(s)" if self.chosen else "0"
        )
        self.query_one("#stat-dir", Static).update(str(self.settings.download_dir))

        busy = self._busy()
        self.query_one("#probe", Button).disabled = busy or not self.urls
        self.query_one("#add", Button).disabled = busy
        self.query_one("#clear", Button).disabled = busy or not self.urls
        self.query_one("#settings", Button).disabled = busy
        self.query_one("#download", Button).disabled = busy or not self.chosen

    # -- queue pane ------------------------------------------------------------
    async def _render_urls(self) -> None:
        view = self.query_one("#queue-list", ListView)
        await view.clear()
        if not self.urls:
            view.append(ListItem(Static("Queue is empty", classes="queue-empty")))
            return
        by_url = {it.url: it for it in self.items}
        for i, url in enumerate(self.urls):
            item = self._item_for_url(url)
            if url in self.item_errors:
                glyph, style, label = "✗", ERROR_HEX, "Couldn't read this link"
            elif item is not None:
                glyph, style, label = "✓", SUCCESS_HEX, item.title
            elif self._probing:
                glyph, style, label = "◐", current_accent_hex(self.app), url
            else:
                glyph, style, label = "○", "dim", url
            text = Text()
            text.append(f"{i + 1:02d} ", style=current_accent_hex(self.app))
            text.append(f"{glyph} ", style=style)
            text.append(label, style="bold" if glyph == "✓" else "dim")
            text.no_wrap = True
            text.overflow = "ellipsis"
            view.append(ListItem(Static(text, classes="queue-label"), id=f"u{i}"))

    def _item_for_url(self, url: str) -> MediaItem | None:
        return next((it for it in self.items if it.url == url), None)

    @on(ListView.Selected, "#queue-list")
    def queue_activated(self, event: ListView.Selected) -> None:
        if not event.item.id or not event.item.id.startswith("u"):
            return
        idx = int(event.item.id[1:])
        if idx >= len(self.urls):
            return
        item = self._item_for_url(self.urls[idx])
        if item is not None:
            self._show_view("found")
            found = self.query_one("#found-list", ListView)
            for pos, child in enumerate(found.children):
                if child.id == f"pick{idx}":
                    found.index = pos
                    break
            self.open_item(item, idx)

    # -- actions ---------------------------------------------------------------
    def action_add_urls(self) -> None:
        if self._busy():
            return

        async def got(result: list[str] | None) -> None:
            if result is not None:
                self.urls = result
                self._has_probed = False
                self.items = []
                self.item_errors = {}
                self.chosen = []
                await self._render_urls()
                self._refresh_chrome()
                self.probe_all()

        self.app.push_screen(UrlScreen(self.urls), got)

    @on(Button.Pressed, "#add")
    def add_urls(self) -> None:
        self.action_add_urls()

    async def action_clear(self) -> None:
        if self._busy():
            return
        self.urls = []
        self.items = []
        self.item_errors = {}
        self.chosen = []
        self._has_probed = False
        await self._render_urls()
        self._set_empty("Queue cleared", "Press a to add links.")
        self._show_view("empty")
        self._set_workspace("Workspace", "queue cleared")
        self._status("cleared")
        self._refresh_chrome()

    @on(Button.Pressed, "#clear")
    async def clear(self) -> None:
        await self.action_clear()

    def action_probe_button(self) -> None:
        if not self._busy() and self.urls:
            self.probe_all()

    @on(Button.Pressed, "#probe")
    def probe_button(self) -> None:
        self.action_probe_button()

    def action_open_settings(self) -> None:
        if self._busy():
            return
        from .settings_ui import SettingsScreen

        def got(result: Settings | None) -> None:
            if result is not None:
                self.settings = result
                register_theme(self.app, result.theme_accent)
                self._status(f"settings saved — downloads go to {result.download_dir}")
                self.notify("Settings saved")
                self._refresh_chrome()

        self.app.push_screen(SettingsScreen(self.settings), got)

    @on(Button.Pressed, "#settings")
    def settings_button(self) -> None:
        self.action_open_settings()

    def action_open_help(self) -> None:
        self.app.push_screen(HelpScreen())

    @on(Button.Pressed, "#help")
    def help_button(self) -> None:
        self.action_open_help()

    async def action_quit(self) -> None:
        if self._downloading:
            def done(confirmed: bool) -> None:
                if confirmed:
                    self.app.exit()

            self.app.push_screen(
                ConfirmScreen("Downloads are still running. Quit anyway?"), done
            )
            return
        self.app.exit()

    # -- probing -----------------------------------------------------------------
    @work(exclusive=True, group="probe")
    async def probe_all(self) -> None:
        if not self.urls:
            return
        self._probing = True
        self._refresh_chrome()
        self._status("probing links…")
        self._set_workspace("Scanning links…", f"{len(self.urls)} link(s)")
        self._set_empty(
            "Scanning…", "Reading each link with yt-dlp.\nThis can take a few seconds per link."
        )
        self._show_view("empty")

        self.items = []
        self.item_errors = {}
        self.chosen = []
        for url in self.urls:
            try:
                item = await asyncio.to_thread(probe, url)
            except TdmError as exc:
                self.item_errors[url] = str(exc)
                self.items.append(
                    MediaItem(url=url, title="Couldn't read this link", duration=None)
                )
                continue
            self.items.append(item)
            await self._render_urls()

        self._probing = False
        self._has_probed = True
        await self._render_urls()
        await self._render_found()
        self._show_view("found")
        ok = len(self.items) - len(self.item_errors)
        self._set_workspace(
            "Found media",
            f"{ok} ok · {len(self.item_errors)} failed — click an item to choose formats",
        )
        self._status(f"found {len(self.items)} item(s) — click one, or press d")
        self._refresh_chrome()

    async def _render_found(self) -> None:
        view = self.query_one("#found-list", ListView)
        await view.clear()
        for i, item in enumerate(self.items):
            view.append(ListItem(self._found_card(item, i), id=f"pick{i}"))
        if self.items:
            view.index = 0

    def _found_card(self, item: MediaItem, i: int) -> Vertical:
        picked = sum(1 for s in self.chosen if s.item.url == item.url)
        title = Text()
        title.append(f"{i + 1:02d}  ", style=current_accent_hex(self.app))
        if item.url in self.item_errors:
            title.append("✗ ", style=ERROR_HEX)
            title.append(item.title, style=ERROR_HEX)
        else:
            title.append(item.title, style="bold")
            title.no_wrap = True
            title.overflow = "ellipsis"
            if picked:
                title.append(f"   ✓ {picked} picked", style=SUCCESS_HEX)

        if item.url in self.item_errors:
            meta_text = self.item_errors[item.url]
        elif item.is_playlist:
            meta_text = f"Playlist · {len(item.playlist_entries)} item(s)"
            if item.uploader:
                meta_text += f" · {item.uploader}"
        else:
            bits = []
            if item.uploader:
                bits.append(item.uploader)
            bits += [
                item.duration_text,
                f"{len(item.formats)} format(s)",
                f"{len(item.thumbnails)} image(s)",
            ]
            meta_text = " · ".join(bits)

        meta = Text(meta_text, style="dim", no_wrap=True, overflow="ellipsis")
        return Vertical(Static(title, classes="found-title"), Static(meta, classes="found-meta"), classes="found-card")

    @on(ListView.Selected, "#found-list")
    def found_activated(self, event: ListView.Selected) -> None:
        if not event.item.id or not event.item.id.startswith("pick"):
            return
        idx = int(event.item.id[4:])
        if idx < len(self.items):
            self.open_item(self.items[idx], idx)

    def open_item(self, item: MediaItem, idx: int) -> None:
        if item.url in self.item_errors:
            self.notify(self.item_errors[item.url], severity="error", timeout=8)
            return
        if item.is_playlist:
            self.select_playlist(item)
            return

        async def got(result: list[Selection] | None) -> None:
            if result:
                # Replace this item's earlier picks, keep other items'.
                self.chosen = [s for s in self.chosen if s.item.url != item.url] + result
                self._status(
                    f"{len(self.chosen)} download(s) picked across "
                    f"{len({s.item.url for s in self.chosen})} item(s) — press d to start"
                )
                self.notify(f"{len(result)} item(s) ready")
                await self._refresh_found_badges()
                self._refresh_chrome()

        self.app.push_screen(QualityScreen(item), got)

    async def _refresh_found_badges(self) -> None:
        if self._has_probed and not self._downloading:
            await self._render_found()
            self._show_view("found")

    def select_playlist(self, item: MediaItem) -> None:
        entries = item.playlist_entries
        if not entries:
            self.notify("Playlist has no entries", severity="warning")
            return

        async def done(confirmed: bool) -> None:
            if confirmed:
                picked = [Selection(e, e.formats, mode="auto") for e in entries]
                self.chosen = [
                    s for s in self.chosen if s.item.url not in {e.url for e in entries}
                ] + picked
                self._status(f"selected all {len(entries)} playlist entries — press d")
                await self._refresh_found_badges()
                self._refresh_chrome()

        self.app.push_screen(
            ConfirmScreen(f"Download all {len(entries)} items from '{item.title}'?"), done
        )

    # -- downloading -------------------------------------------------------------
    def action_start_download(self) -> None:
        if self._downloading:
            return
        if not self.chosen:
            self.notify("Choose formats first — pick a found item", severity="warning")
            return
        out = self.settings.download_path
        self.tasks = []
        for s in self.chosen:
            if s.mode == "image" and s.formats:
                from urllib.parse import unquote, urlparse

                img_name = unquote(urlparse(s.formats[0].url).path.rsplit("/", 1)[-1])
                base = media_base_name(
                    img_name or s.item.title,
                    img_name or s.item.media_id,
                    max_bytes=120,
                )
            else:
                base = media_base_name(s.item.title, s.item.media_id)
            # A lone video-only pick would download silent video; merge it
            # with the best audio format instead (core supports mode="merge").
            mode = s.mode
            extra_format = None
            if s.mode == "video-only" and s.formats:
                audios = [f for f in s.item.formats if f.kind == "audio"]
                if audios:
                    best_audio = max(audios, key=lambda f: f.size or f.filesize_approx or 0)
                    mode = "merge"
                    extra_format = best_audio.id
            self.tasks.append(DownloadTask(
                url=s.item.url,
                label=s.item.title,
                format_id=s.formats[0].id if s.mode != "auto" and s.formats else None,
                mode=mode,
                extra_format=extra_format,
                output_dir=out,
                thumbnail_url=s.formats[0].url if s.mode == "image" and s.formats else None,
                settings=self.settings,
                base_name=base,
            ))
        self._run_downloads()

    @on(Button.Pressed, "#download")
    def download_button(self) -> None:
        self.action_start_download()

    def _apply_progress(self, idx: int, pct: float, speed: str, eta: str) -> None:
        if idx < len(self.rows):
            self.rows[idx].update_status("running", pct, speed, eta)
        self._update_overall(idx, pct)

    def _update_overall(self, current_idx: int, current_pct: float) -> None:
        if not self.tasks:
            return
        total = 0.0
        for j, row in enumerate(self.rows):
            if j < current_idx:
                total += 100.0
            elif j == current_idx:
                total += current_pct
        overall = total / len(self.tasks)
        bar = self.query_one("#overall", ProgressBar)
        _set_bar(bar, overall)
        self.query_one("#overall-pct", Static).update(f"{overall:5.1f}%")

    @work(exclusive=True, group="download")
    async def _run_downloads(self) -> None:
        self._downloading = True
        self._refresh_chrome()
        rows_box = self.query_one("#rows", Vertical)
        await rows_box.remove_children()
        self._set_workspace(
            "Downloading", f"{len(self.tasks)} item(s) → {self.settings.download_dir}"
        )
        self._show_view("download")
        wrap = self.query_one("#overall-wrap", Horizontal)
        wrap.styles.display = "block"
        _set_bar(self.query_one("#overall", ProgressBar), 0)
        self.query_one("#overall-pct", Static).update("  0.0%")

        self.rows = []
        for task in self.tasks:
            row = DownloadRow(task.label)
            self.rows.append(row)
            await rows_box.mount(row)

        ok_count = 0
        try:
            for i, (task, row) in enumerate(zip(self.tasks, self.rows)):
                row.update_status("running", 0)
                self._status(f"downloading {i + 1}/{len(self.tasks)}: {task.label}")

                def on_progress(pct: float, speed: str, eta: str, idx: int = i) -> None:
                    # Called from the download thread — hand off to the UI thread.
                    try:
                        self.app.call_from_thread(self._apply_progress, idx, pct, speed, eta)
                    except RuntimeError:
                        self._apply_progress(idx, pct, speed, eta)

                result = await asyncio.to_thread(download, task, on_progress)
                path = result.paths[0] if result.paths else ""
                row.update_status(
                    "done" if result.success else "error",
                    100 if result.success else row.pct,
                    result.speed,
                    result.eta,
                    path,
                )
                self._update_overall(i, 100 if result.success else row.pct)
                if result.success:
                    ok_count += 1
                else:
                    self.notify(
                        f"Failed: {task.label} — {result.message}",
                        severity="error",
                        timeout=8,
                    )
        finally:
            self._downloading = False

        self._status(
            f"finished {ok_count}/{len(self.tasks)} — saved to {self.settings.download_dir}"
        )
        self._set_workspace("Downloads finished", f"{ok_count}/{len(self.tasks)} succeeded")
        self.notify(f"{ok_count}/{len(self.tasks)} downloads complete!", severity="information")
        self._refresh_chrome()

    # Legacy click handler kept for buttons not covered above.
    @on(Button.Pressed)
    def pick_item(self, event: Button.Pressed) -> None:
        if event.button.id and event.button.id.startswith("pick"):
            idx = int(event.button.id[4:])
            if idx < len(self.items):
                self.open_item(self.items[idx], idx)


class TdmApp(App):
    CSS = BASE_CSS + """
    .toast { background: $surface; border: round $accent; }
    """

    TITLE = "TDM"
    BINDINGS = [Binding("q", "quit", "Quit")]

    def __init__(self, urls: list[str]):
        super().__init__()
        self.urls = list(urls)

    def on_mount(self) -> None:
        register_theme(self, Settings.load().theme_accent)
        if self.urls:
            self.push_screen(MainScreen(self.urls))
        else:
            from .welcome import WelcomeScreen

            self.push_screen(WelcomeScreen())


def run_tui(urls: list[str]) -> None:
    TdmApp(urls).run()
