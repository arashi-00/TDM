"""Pilot tests for the Textual TUI (probe/download are mocked)."""
from __future__ import annotations

import asyncio

import pytest
from unittest.mock import patch

import tdm.tui as tui
from tdm.core import DownloadResult, MediaFormat, MediaItem
from tdm.tui import TdmApp
from textual.widgets import Checkbox, ListView, Select, Static, Switch, TextArea


def fake_probe(url: str) -> MediaItem:
    return MediaItem(
        url=url,
        title="Test Title",
        duration=3723,
        media_id="abc",
        uploader="Some Channel",
        formats=[
            MediaFormat(id="137", label="1080p", kind="video-only", ext="mp4",
                        quality="1080p", size=50_000_000, height=1080, fps=30),
            MediaFormat(id="140", label="audio", kind="audio", ext="m4a",
                        quality="med", size=3_000_000),
        ],
        thumbnails=[
            MediaFormat(id="t1", label="thumb 1", kind="image", ext="jpg",
                        quality="1280x720", url="https://img.example/x.jpg",
                        width=1280, height=720)
        ],
    )


def fake_download(task, on_progress=None) -> DownloadResult:
    if on_progress:
        on_progress(50.0, "1.0MiB/s", "00:03")
        on_progress(100.0, "1.0MiB/s", "00:00")
    return DownloadResult(True, "Downloaded", ["/tmp/Test.mp4"], "1.0MiB/s", "")


@pytest.fixture(autouse=True)
def mock_core():
    with patch.object(tui, "probe", fake_probe), patch.object(tui, "download", fake_download):
        yield


def test_welcome_submit_probes_links():
    async def scenario():
        app = TdmApp([])
        async with app.run_test(size=(100, 36)) as pilot:
            area = app.screen.query_one("#urlinput", TextArea)
            area.text = "https://example.com/v1\nhttps://example.com/v2"
            await pilot.pause(0.3)
            assert "2 link(s) ready" in str(
                app.screen.query_one("#urlcount", Static).render()
            )
            await pilot.press("ctrl+enter")
            await pilot.pause(1.0)
            assert app.screen.query_one("#found-list", ListView).children

    asyncio.run(scenario())


def test_quality_picker_then_download():
    async def scenario():
        app = TdmApp(["https://example.com/v1"])
        async with app.run_test(size=(110, 38)) as pilot:
            await pilot.pause(1.0)
            found = app.screen.query_one("#found-list", ListView)
            found.focus()
            await pilot.press("enter")
            await pilot.pause(0.6)
            assert list(app.screen.query(Checkbox)), "picker should list formats"
            await pilot.press("space")  # pick first format (keyboard must toggle it)
            await pilot.pause(0.3)
            assert app.screen.checked == {0}, "space should toggle the focused format"
            await pilot.press("enter")  # confirm
            await pilot.pause(0.4)
            assert app.screen.chosen[0].mode == "video-only"
            assert app.screen.chosen[0].formats[0].id == "137"
            await pilot.press("d")  # start download
            await pilot.pause(1.0)
            rows = app.screen.query(tui.DownloadRow)
            assert len(rows) == 1
            assert rows[0].status == "done"
            assert rows[0].path == "/tmp/Test.mp4"
            # video-only pick must be merged with the best audio, not saved silent
            assert app.screen.tasks[0].mode == "merge"
            assert app.screen.tasks[0].extra_format == "140"

    asyncio.run(scenario())


def test_settings_has_switch_and_accent_select():
    async def scenario():
        app = TdmApp(["https://example.com/v1"])
        async with app.run_test(size=(100, 36)) as pilot:
            await pilot.pause(0.8)
            await pilot.press("s")
            await pilot.pause(0.6)
            assert list(app.screen.query(Switch)), "bool settings should be switches"
            assert list(app.screen.query(Select)), "accent should be a dropdown"

    asyncio.run(scenario())


def test_narrow_terminal_does_not_crash():
    async def scenario():
        app = TdmApp(["https://example.com/v1"])
        async with app.run_test(size=(60, 24)) as pilot:
            await pilot.pause(1.0)
            assert app.screen.query_one("#found-list", ListView).children

    asyncio.run(scenario())
