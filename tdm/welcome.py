"""Landing screen for TDM — shown when launched with no URLs.

A calm, centred column: wordmark, one paste area (multi-line), three
capability cards, and a meta footer. No pulsing/flickering animations —
a single gentle fade-in on mount is enough.
"""
from __future__ import annotations

import re

from rich.text import Text
from textual import on
from textual.app import ComposeResult
from textual.binding import Binding
from textual.containers import Horizontal, Vertical
from textual.screen import Screen
from textual.widgets import Button, Static, TextArea

from . import __version__
from .theme import BASE_CSS, SUCCESS_HEX, WARNING_HEX, current_accent_hex, register_theme

FEATURES = [
    ("Any site", "1000+ extractors via yt-dlp", "accent"),
    ("Pick formats", "video · audio · images, per item", "success"),
    ("Live progress", "speed + ETA, resume, exact paths", "warning"),
]


class WelcomeScreen(Screen):
    """Polished landing screen with inline, multi-line URL entry."""

    CSS = BASE_CSS + """
    WelcomeScreen { layout: vertical; align: center top; }
    #column { width: 92%; max-width: 92; height: auto; margin-top: 1; }

    #hero { height: auto; align: center top; margin-bottom: 1; }
    #logo { color: $accent; text-style: bold; text-align: center; width: 100%; height: 6; }
    #tag { text-align: center; width: 100%; text-style: bold; height: 1; }
    #sub { color: $text-muted; text-align: center; width: 100%; height: 1; }

    #urlcard {
        width: 100%; height: auto; margin: 1 0;
        border: round $accent; background: $surface; padding: 1 2;
    }
    #urlcard:focus-within { border: round $accent 70%; background: $panel; }
    #urlhead { color: $accent; text-style: bold; height: 1; margin-bottom: 1; }
    #urlinput { border: none; background: transparent; height: 4; padding: 0; }
    #urlinput:focus { border: none; background: transparent; }
    #urlmeta { height: 1; margin-top: 1; }
    #urlcount { color: $accent; text-style: bold; width: auto; margin-right: 2; }
    #urlhint { color: $text-muted; width: 1fr; text-overflow: ellipsis; }
    #urlactions { height: 3; layout: horizontal; margin-top: 1; }
    #urlactions Button { width: 1fr; margin-right: 1; }
    #urlactions Button:last-child { margin-right: 0; }

    #features { height: auto; layout: horizontal; margin: 0 0 1 0; }
    .feat {
        width: 1fr; height: auto; margin-right: 1;
        border: round $panel; background: $surface; padding: 0 1;
    }
    .feat:last-child { margin-right: 0; }
    .feat:hover { border: round $accent; }
    .ftitle { text-style: bold; height: 1; }
    .fdesc { color: $text-muted; height: auto; min-height: 2; }

    #flow { color: $text-muted; text-align: center; height: 1; }
    #footerline { color: $text-muted; text-align: center; height: 1; margin-top: 1; }

    """

    BINDINGS = [
        Binding("q", "quit", "Quit"),
        Binding("s", "open_settings", "Settings"),
    ]

    def __init__(self, urls: list[str] | None = None):
        super().__init__()
        from .settings import Settings

        self.urls = list(urls or [])
        self.settings = Settings.load()

    def compose(self) -> ComposeResult:
        with Vertical(id="column"):
            with Vertical(id="hero"):
                yield Static(self._logo_text(), id="logo")
                yield Static("TERMINAL DOWNLOAD MANAGER", id="tag")
                yield Static("fast · interactive · yt-dlp powered · linux", id="sub")

            with Vertical(id="urlcard"):
                yield Static("▼  PASTE LINKS", id="urlhead")
                yield TextArea(
                    placeholder="https://youtube.com/watch?v=…\nhttps://…  (one per line)",
                    id="urlinput",
                )
                with Horizontal(id="urlmeta"):
                    yield Static("0 link(s) ready", id="urlcount")
                    yield Static("ctrl+enter start · s settings · q quit", id="urlhint")
                with Horizontal(id="urlactions"):
                    yield Button("Start", variant="success", id="start")
                    yield Button("Settings (s)", id="settings")

            with Horizontal(id="features"):
                colors = {
                    "accent": current_accent_hex(getattr(self, "app", None)),
                    "success": SUCCESS_HEX,
                    "warning": WARNING_HEX,
                }
                for title, desc, color in FEATURES:
                    hexcol = colors.get(color, color)
                    with Vertical(classes="feat"):
                        yield Static(f"[{hexcol}]{title}[/{hexcol}]", classes="ftitle")
                        yield Static(desc, classes="fdesc")

            yield Static("Paste → pick formats → watch live progress", id="flow")
            yield Static(self._footer_text(), id="footerline")

        # ctrl+enter is handled in on_key below (TextArea owns the key first).

    @staticmethod
    def _logo_text() -> Text:
        art = (
            "████████╗██████╗ ███╗   ███╗\n"
            "╚══██╔══╝██╔══██╗████╗ ████║\n"
            "   ██║   ██║  ██║██╔████╔██║\n"
            "   ██║   ██║  ██║██║╚██╔╝██║\n"
            "   ██║   ██║  ██║██║ ╚═╝ ██║\n"
            "   ╚═╝   ██████╔╝╚═╝     ╚═╝"
        )
        text = Text()
        for line in art.splitlines():
            text.append(line + "\n", style="bold")
        return text

    def _footer_text(self) -> str:
        return (
            f"v{__version__} · yt-dlp · saves to {self.settings.download_dir} · "
            "s settings · q quit"
        )

    def on_mount(self) -> None:
        self.query_one("#urlinput", TextArea).focus()

    # -- url entry ---------------------------------------------------------
    @staticmethod
    def _parse(value: str) -> list[str]:
        return [
            u for u in re.split(r"\s+", value.strip())
            if u.startswith(("http://", "https://"))
        ]

    @on(TextArea.Changed, "#urlinput")
    def changed(self, event: TextArea.Changed) -> None:
        count = len(self._parse(event.text_area.text))
        self.query_one("#urlcount", Static).update(f"{count} link(s) ready")

    def on_key(self, event) -> None:  # ctrl+enter submits from the text area
        if event.key == "ctrl+enter":
            self._start(self.query_one("#urlinput", TextArea).text)
            event.stop()
            event.prevent_default()

    def _start(self, value: str) -> None:
        urls = list(self.urls)
        for u in self._parse(value):
            if u not in urls:
                urls.append(u)
        if not urls:
            self.notify("Paste at least one http(s) link", severity="warning")
            return
        from .tui import MainScreen

        self.app.push_screen(MainScreen(urls))

    @on(Button.Pressed, "#start")
    def start_btn(self) -> None:
        self._start(self.query_one("#urlinput", TextArea).text)

    def action_open_settings(self) -> None:
        from .settings_ui import SettingsScreen

        def got(result) -> None:
            if result is not None:
                self.settings = result
                register_theme(self.app, result.theme_accent)
                self.query_one("#footerline", Static).update(self._footer_text())

        self.app.push_screen(SettingsScreen(self.settings), got)

    @on(Button.Pressed, "#settings")
    def settings_btn(self) -> None:
        self.action_open_settings()
