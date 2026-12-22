"""Persistent settings for TDM, stored in ~/.config/tdm/config.json."""
from __future__ import annotations

import json
from dataclasses import asdict, dataclass, fields
from pathlib import Path
from typing import Any

CONFIG_DIR = Path.home() / ".config" / "tdm"
CONFIG_FILE = CONFIG_DIR / "config.json"


@dataclass
class Settings:
    download_dir: str = str(Path.home() / "Downloads" / "TDM")
    video_format: str = "bv*+ba/b"
    audio_format: str = "best"
    merge_format: str = "mp4"
    concurrent_fragments: int = 8
    retries: int = 5
    fragment_retries: int = 5
    socket_timeout: int = 15
    throttled_rate: str = "100K"
    write_subtitles: bool = False
    subtitle_langs: str = "en.*"
    theme_accent: str = "cyan"

    @classmethod
    def load(cls) -> "Settings":
        settings = cls()
        if not CONFIG_FILE.exists():
            return settings
        try:
            data = json.loads(CONFIG_FILE.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError):
            return settings
        valid = {f.name for f in fields(cls)}
        for key, value in data.items():
            if key in valid:
                setattr(settings, key, value)
        return settings

    def save(self) -> None:
        CONFIG_DIR.mkdir(parents=True, exist_ok=True)
        CONFIG_FILE.write_text(json.dumps(asdict(self), indent=2) + "\n", encoding="utf-8")

    def as_dict(self) -> dict[str, Any]:
        return asdict(self)

    @property
    def download_path(self) -> Path:
        return Path(self.download_dir).expanduser()
