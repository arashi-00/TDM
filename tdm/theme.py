"""Shared visual theme for every TDM screen.

One palette, defined once, consumed through Textual's CSS variables
($accent, $surface, $panel, ...) so the welcome screen, the main
workspace, the format picker and settings can never drift apart again.
The user's ``theme_accent`` setting picks the accent colour; everything
else (background, surface, text, semantic colours) stays constant.
"""
from __future__ import annotations

# accent name -> (primary, accent highlight)
ACCENTS: dict[str, tuple[str, str]] = {
    "cyan": ("#22d3ee", "#67e8f9"),
    "teal": ("#2dd4bf", "#5eead4"),
    "green": ("#34d399", "#6ee7b7"),
    "blue": ("#60a5fa", "#93c5fd"),
    "violet": ("#a78bfa", "#c4b5fd"),
    "amber": ("#fbbf24", "#fcd34d"),
    "rose": ("#fb7185", "#fda4af"),
}

DEFAULT_ACCENT = "cyan"

# Semantic colours as hex, for Rich spans (CSS uses the matching $variables).
SUCCESS_HEX = "#34d399"
ERROR_HEX = "#fb7185"
WARNING_HEX = "#f5a524"


def normalize_accent(value: str | None) -> str:
    """Return a known accent name, falling back to the default."""
    name = (value or "").strip().lower()
    return name if name in ACCENTS else DEFAULT_ACCENT


def make_theme(accent: str | None = None):
    """Build a Textual ``Theme`` for the requested accent."""
    from textual.theme import Theme

    name = normalize_accent(accent)
    primary, highlight = ACCENTS[name]
    return Theme(
        name=f"tdm-{name}",
        primary=primary,
        secondary=highlight,
        accent=highlight,
        warning="#f5a524",
        error="#fb7185",
        success="#34d399",
        foreground="#e6edf3",
        background="#0b0f14",
        surface="#0f1620",
        panel="#182231",
        boost="#1f2c3f",
        dark=True,
    )


def register_theme(app, accent: str | None = None) -> str:
    """Register (idempotently) and activate the TDM theme on *app*."""
    theme = make_theme(accent)
    try:
        app.register_theme(theme)
    except Exception:  # already registered on a re-run in the same process
        pass
    app.theme = theme.name
    app._tdm_accent_name = normalize_accent(accent)
    return theme.name


def current_accent_hex(app=None) -> str:
    """Hex colour for Rich spans (``$accent`` is CSS-only, not a Rich style)."""
    name = getattr(app, "_tdm_accent_name", DEFAULT_ACCENT) if app is not None else DEFAULT_ACCENT
    return ACCENTS[normalize_accent(name)][0]


# ---------------------------------------------------------------------------
# Shared CSS fragments (interpolated into each screen's CSS)
# ---------------------------------------------------------------------------

BASE_CSS = """
Screen { background: $background; color: $text; }
Header { height: 1; background: $surface; color: $text-muted; text-style: dim; }
Footer { height: 1; background: $surface; color: $text-muted; }
Footer .footer--key { color: $accent; text-style: bold; }

Button {
    border: round $panel;
    background: $panel;
    color: $text;
    min-width: 8;
    height: 3;
    text-style: bold;
}
Button:hover { background: $boost; tint: $accent 12%; }
Button:focus { border: round $accent; color: $text; text-style: bold; }
Button:disabled { color: $text-disabled; background: $surface; }

Button.-primary { background: $primary; color: $background; border: round $primary; }
Button.-primary:hover { tint: white 18%; }
Button.-success { background: $success; color: $background; border: round $success; }
Button.-success:hover { tint: white 15%; }
Button.-danger, Button.-error { background: transparent; color: $error; border: round $error; }
Button.-danger:hover, Button.-error:hover { background: $error 18%; }

Input, TextArea, Select {
    background: $surface;
    border: round $panel;
    color: $text;
}
Input:focus, TextArea:focus, Select:focus { border: round $accent; }

ScrollableContainer, VerticalScroll { scrollbar-size-vertical: 1; scrollbar-color: $panel; }

.card {
    background: $surface;
    border: round $panel;
    padding: 0 1;
}
.eyebrow { color: $accent; text-style: bold; }
.dim { color: $text-muted; }
"""

# Native Textual toast styling (App-level)
TOAST_CSS = """
.info { background: $surface; border: round $accent; color: $text; }
.warning { background: $surface; border: round $warning; color: $text; }
.error { background: $surface; border: round $error; color: $text; }
"""
