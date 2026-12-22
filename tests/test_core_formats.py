"""Unit tests for format filtering and merge command construction."""
from __future__ import annotations

from tdm.core import DownloadTask, _formats
from tdm.settings import Settings


def test_storyboard_formats_are_filtered():
    info = {
        "formats": [
            {"format_id": "sb0", "ext": "mhtml", "vcodec": "none", "acodec": "none",
             "url": "https://x/sb0", "protocol": "mhtml"},
            {"format_id": "18", "ext": "mp4", "vcodec": "avc1", "acodec": "mp4a",
             "url": "https://x/18", "width": 640, "height": 360},
        ]
    }
    formats = _formats(info)
    assert [f.id for f in formats] == ["18"]


def test_numeric_format_note_does_not_crash():
    # yt-dlp sometimes returns int format_note/quality values.
    info = {"formats": [
        {"format_id": "18", "ext": "mp4", "vcodec": "avc1", "acodec": "mp4a",
         "url": "https://x/18", "format_note": 360, "quality": 360},
    ]}
    formats = _formats(info)
    assert formats[0].label == "360"
    assert isinstance(formats[0].quality_label, str)


def test_merge_destination_becomes_reported_path(tmp_path, monkeypatch):
    import tdm.core as core
    from tdm.core import download

    lines = [
        f"[download] Destination: {tmp_path}/v.f134.mp4",
        f"[download] Destination: {tmp_path}/v.f140.m4a",
        f'[Merger] Merging formats into "{tmp_path}/v.mp4"',
    ]

    class FakeProc:
        stdout = iter(lines)
        def wait(self):
            return 0

    import yt_dlp  # noqa: F401  (import before patching subprocess.Popen globally)
    monkeypatch.setattr(core.subprocess, "Popen", lambda *a, **k: FakeProc())
    task = DownloadTask(url="https://example.com/v", label="v", format_id="134",
                        mode="merge", extra_format="140", output_dir=tmp_path,
                        settings=Settings(), base_name="v")
    result = download(task)
    assert result.success
    assert result.paths == [str(tmp_path / "v.mp4")]


def test_merge_task_command_combines_video_and_audio(tmp_path):
    task = DownloadTask(
        url="https://example.com/v",
        label="Title",
        format_id="137",
        mode="merge",
        extra_format="140",
        output_dir=tmp_path,
        settings=Settings(),
    )
    cmd = task.build_command()
    assert "137+140" in cmd
    assert "--merge-output-format" in cmd
