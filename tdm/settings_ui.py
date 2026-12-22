"""Interactive settings editor modal for TDM.

Grouped sections, label + description on the left and the control on the
right. Booleans are real switches, the accent is a dropdown — no more
typing ``yes/no`` or guessing a colour name.
"""
from __future__ import annotations

from dataclasses import fields

from textual import on
from textual.app import ComposeResult
from textual.binding import Binding
from textual.containers import Horizontal, ScrollableContainer, Vertical
from textual.screen import ModalScreen
from textual.widgets import Button, Input, Select, Static, Switch

from .settings import Settings
from .theme import ACCENTS, BASE_CSS, normalize_accent

LABELS = {
    "download_dir": "Download folder",
    "video_format": "Default video format",
    "audio_format": "Audio format",
    "merge_format": "Merge container",
    "concurrent_fragments": "Concurrent fragments",
    "retries": "Retries",
    "fragment_retries": "Fragment retries",
    "socket_timeout": "Socket timeout (s)",
    "throttled_rate": "Throttled rate",
    "write_subtitles": "Write subtitles",
    "subtitle_langs": "Subtitle languages",
    "theme_accent": "Accent colour",
}

DESCRIPTIONS = {
    "download_dir": "Where finished downloads are saved",
    "video_format": "yt-dlp format selector for video",
    "audio_format": "Audio extraction format",
    "merge_format": "Container used when merging streams",
    "concurrent_fragments": "Parallel fragment downloads (network)",
    "retries": "Retries for a failed download",
    "fragment_retries": "Retries per fragment",
    "socket_timeout": "Seconds before a connection times out",
    "throttled_rate": "Minimum speed before yt-dlp boosts fragments",
    "write_subtitles": "Download subtitles alongside media",
    "subtitle_langs": "Comma-separated language patterns",
    "theme_accent": "Applied immediately on save",
}

# field name -> section heading, in display order
SECTIONS: list[tuple[str, list[str]]] = [
    ("General", ["download_dir", "theme_accent"]),
    ("Formats", ["video_format", "audio_format", "merge_format"]),
    ("Performance", ["concurrent_fragments", "retries", "fragment_retries",
                     "socket_timeout", "throttled_rate"]),
    ("Subtitles", ["write_subtitles", "subtitle_langs"]),
]


def _field_type(name: str) -> str:
    field = next(f for f in fields(Settings) if f.name == name)
    return field.type if isinstance(field.type, str) else getattr(field.type, "__name__", "")


class SettingsScreen(ModalScreen[Settings | None]):
    BINDINGS = [
        Binding("escape", "cancel", "Cancel"),
        Binding("enter", "save", "Save", show=False),
    ]

    CSS = BASE_CSS + """
    SettingsScreen { align: center middle; background: $background 70%; }
    #box {
        width: 94%; max-width: 88; height: 92%; max-height: 48;
        border: round $accent; background: $surface; padding: 1 2;
    }
    #title { color: $accent; text-style: bold; height: 1; }
    #sub { color: $text-muted; height: 1; margin-bottom: 1; }
    #fields { height: 1fr; background: transparent; border: none; padding: 0; }
    .section { color: $accent; text-style: bold; height: 1; margin: 1 0 1 0; }
    .section:first-child { margin-top: 0; }
    .row { height: auto; min-height: 3; margin-bottom: 1; layout: horizontal; }
    .row-text { width: 1fr; height: auto; margin-right: 2; }
    .lbl { text-style: bold; height: 1; }
    .desc { color: $text-muted; height: 1; }
    .ctl { width: 36; height: 3; }
    .ctl-wide { width: 1fr; height: 3; }
    Switch { width: 10; }
    #actions { height: 3; layout: horizontal; margin-top: 1; }
    #actions Button { width: 1fr; margin-right: 1; }
    #actions Button:last-child { margin-right: 0; }
    #hint { color: $text-muted; margin-top: 1; height: 1; }
    """

    def __init__(self, settings: Settings):
        super().__init__()
        self.settings = settings
        self.inputs: dict[str, Input] = {}
        self.switches: dict[str, Switch] = {}
        self.selects: dict[str, Select] = {}

    def compose(self) -> ComposeResult:
        with Vertical(id="box"):
            yield Static("Settings", id="title")
            yield Static("Saved to ~/.config/tdm/config.json", id="sub")
            with ScrollableContainer(id="fields"):
                for section, names in SECTIONS:
                    yield Static(section.upper(), classes="section")
                    for name in names:
                        yield self._row(name)
                # Any field not listed in a section still gets a row.
                listed = {n for _, names in SECTIONS for n in names}
                for f in fields(Settings):
                    if f.name not in listed:
                        yield self._row(f.name)
            with Horizontal(id="actions"):
                yield Button("Save", variant="success", id="save")
                yield Button("Reset defaults", id="reset")
                yield Button("Cancel (esc)", variant="error", id="cancel")
            yield Static("Tab next field · Enter save · Esc cancel", id="hint")

    def _row(self, name: str):
        label = LABELS.get(name, name.replace("_", " ").title())
        desc = DESCRIPTIONS.get(name, "")
        value = getattr(self.settings, name)
        text_children = [Static(label, classes="lbl")]
        if desc:
            text_children.append(Static(desc, classes="desc"))
        text_col = Vertical(*text_children, classes="row-text")

        ftype = _field_type(name)
        if ftype == "bool":
            widget = Switch(value=bool(value), id=f"set_{name}")
            self.switches[name] = widget
        elif name == "theme_accent":
            options = [(name_.title(), name_) for name_ in ACCENTS]
            widget = Select(
                options,
                value=normalize_accent(str(value)),
                allow_blank=False,
                id=f"set_{name}",
                classes="ctl",
            )
            self.selects[name] = widget
        else:
            wide = name in ("download_dir", "video_format", "audio_format", "subtitle_langs")
            widget = Input(
                value=str(value),
                id=f"set_{name}",
                classes="ctl-wide" if wide else "ctl",
            )
            self.inputs[name] = widget
        return Horizontal(text_col, widget, classes="row")

    def on_mount(self) -> None:
        first = next(iter(self.inputs.values()), None)
        if first:
            first.focus()

    def _collect(self) -> Settings | None:
        result = Settings()
        for name in self.inputs:
            value = self.inputs[name].value.strip()
            if _field_type(name) == "int":
                try:
                    setattr(result, name, int(value))
                except ValueError:
                    self.notify(f"{LABELS.get(name, name)} must be a number", severity="error")
                    return None
            else:
                setattr(result, name, value)
        for name, switch in self.switches.items():
            setattr(result, name, bool(switch.value))
        for name, select in self.selects.items():
            setattr(result, name, normalize_accent(str(select.value)))
        return result

    def action_save(self) -> None:
        result = self._collect()
        if result is not None:
            result.save()
            self.dismiss(result)

    def action_cancel(self) -> None:
        self.dismiss(None)

    @on(Button.Pressed, "#save")
    def save_btn(self) -> None:
        self.action_save()

    @on(Button.Pressed, "#cancel")
    def cancel_btn(self) -> None:
        self.action_cancel()

    @on(Button.Pressed, "#reset")
    def reset_btn(self) -> None:
        defaults = Settings()
        for name, inp in self.inputs.items():
            inp.value = str(getattr(defaults, name))
        for name, switch in self.switches.items():
            switch.value = bool(getattr(defaults, name))
        for name, select in self.selects.items():
            select.value = normalize_accent(str(getattr(defaults, name)))
        self.notify("Defaults loaded — press Save to apply")
