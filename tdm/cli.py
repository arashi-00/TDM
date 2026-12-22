"""Command-line entry point for TDM."""
from __future__ import annotations

import argparse
import shutil
import subprocess
import sys

from rich.console import Console
from rich.panel import Panel
from rich.prompt import Prompt
from rich.text import Text

from . import __version__
from .tui import run_tui

console = Console()


def check_ytdlp() -> bool:
    if shutil.which("yt-dlp"):
        return True
    try:
        import yt_dlp  # noqa: F401
        return True
    except ImportError:
        return False


def ensure_ytdlp() -> None:
    """Offer to install yt-dlp automatically if missing."""
    if check_ytdlp():
        return
    console.print("[bold yellow]yt-dlp is not installed.[/bold yellow]")
    try:
        import pipx  # noqa: F401
    except ImportError:
        console.print("[dim]Installing with pip --user ...[/dim]")
        subprocess.run([sys.executable, "-m", "pip", "install", "--user", "-U", "yt-dlp"], check=False)
    else:
        console.print("[dim]Installing with pipx ...[/dim]")
        subprocess.run(["pipx", "install", "yt-dlp"], check=False)


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="tdm",
        description="TDM — Terminal Download Manager (Linux, yt-dlp powered)",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=(
            "examples:\n"
            "  tdm https://youtu.be/dQw4w9WgXcQ\n"
            "  tdm URL1 URL2 URL3\n"
            "  tdm                      # interactive link entry\n"
        ),
    )
    parser.add_argument("urls", nargs="*", help="one or more media URLs")
    parser.add_argument("--version", action="version", version=f"tdm {__version__}")
    parser.add_argument("--settings", action="store_true", help="edit settings")
    parser.add_argument("--no-check", action="store_true", help="skip yt-dlp dependency check")
    return parser.parse_args(argv)


def edit_settings_simple() -> int:
    """Prompt-based settings editor for terminals without a full TUI."""
    from dataclasses import fields
    from .settings import Settings
    settings = Settings.load()
    console.print("[bold #ffaa2b]◆ TDM SETTINGS[/bold #ffaa2b]  [dim](press Enter to keep current)[/dim]")
    for f in fields(Settings):
        current = str(getattr(settings, f.name))
        value = Prompt.ask(f"  [cyan]{f.name}[/cyan]", default=current)
        type_name = f.type if isinstance(f.type, str) else getattr(f.type, "__name__", "")
        if type_name == "bool":
            setattr(settings, f.name, value.lower() in ("yes", "true", "1"))
        elif type_name == "int":
            try:
                setattr(settings, f.name, int(value))
            except ValueError:
                console.print(f"[red]Invalid number for {f.name} — kept {current}[/red]")
        else:
            setattr(settings, f.name, value)
    settings.save()
    console.print("[green]✓ Settings saved to ~/.config/tdm/config.json[/green]")
    console.print(f"[dim]Download folder: {settings.download_dir}[/dim]")
    return 0


def fallback_cli(urls: list[str]) -> int:
    """Simple Rich interface for terminals where the TUI can't run."""
    from rich import box
    logo = Text.from_markup(
        "[bold cyan]████████╗████████╗███╗   ███╗\n"
        "╚══██╔══╝╚══██╔══╝████╗ ████║\n"
        "   ██║      ██║   ██╔████╔██║\n"
        "   ██║      ██║   ██║╚██╔╝██║\n"
        "   ██║      ██║   ██║ ╚═╝ ██║\n"
        "   ╚═╝      ╚═╝   ╚═╝     ╚═╝[/bold cyan]"
    )
    console.print(Panel(logo, title="[bold]TDM[/bold] — Terminal Download Manager",
                        border_style="cyan", box=box.ROUNDED))
    console.print("[dim]TUI unavailable in this terminal — using simple mode.[/dim]\n")
    if not urls:
        raw = Prompt.ask("[cyan]Paste link(s)[/cyan], space-separated")
        urls = [u for u in raw.split() if u.startswith(("http://", "https://"))]
    if not urls:
        console.print("[yellow]No links. Run again with: tdm URL[/yellow]")
        return 1
    from .core import DownloadTask, TdmError, download, media_base_name, probe
    from .settings import Settings
    settings = Settings.load()
    console.print(f"[dim]Download folder: {settings.download_dir}  (change with 'tdm --settings')[/dim]")
    for url in urls:
        try:
            item = probe(url)
        except TdmError as exc:
            console.print(f"[red]✗ {url}: {exc}[/red]")
            continue
        console.print(f"\n[bold cyan]▶ {item.title}[/bold cyan] [dim]({item.duration_text})[/dim]")
        if item.formats or item.thumbnails:
            from rich.table import Table

            table = Table(title="Available formats", box=box.ROUNDED, border_style="cyan")
            table.add_column("ID", style="cyan", no_wrap=True)
            table.add_column("Kind")
            table.add_column("Quality")
            table.add_column("Ext")
            table.add_column("Size", justify="right")
            for fmt_row in item.formats[:12]:
                table.add_row(fmt_row.id, fmt_row.kind, fmt_row.quality_label,
                              fmt_row.ext, fmt_row.size_text)
            for fmt_row in item.thumbnails[:4]:
                table.add_row(fmt_row.id, "image", fmt_row.quality,
                              fmt_row.ext, "—")
            console.print(table)
        fmt = Prompt.ask("  Format ID (blank = best)", default="")
        task = DownloadTask(url=url, label=item.title, format_id=fmt or None,
                            mode="auto", thumbnail_url=None, settings=settings,
                            base_name=media_base_name(item.title, item.media_id))

        from rich.progress import BarColumn, Progress, SpinnerColumn, TextColumn

        with Progress(
            SpinnerColumn(style="cyan"),
            TextColumn("[progress.description]{task.description}"),
            BarColumn(bar_width=None),
            TextColumn("{task.percentage:>5.1f}%"),
            TextColumn("[dim]{task.fields[speed]}  ETA {task.fields[eta]}[/dim]"),
            transient=False,
        ) as progress:
            job = progress.add_task(item.title, total=100, speed="", eta="—")

            def on_progress(pct: float, speed: str, eta: str) -> None:
                progress.update(job, completed=pct, speed=speed, eta=eta)

            result = download(task, on_progress=on_progress)
        console.print(f"  [{'green' if result.success else 'red'}]{'●' if result.success else '✗'} {result.message}[/]")
        for path in result.paths:
            console.print(f"    [green]↳ saved:[/green] [bold]{path}[/bold]")
    return 0


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    if sys.platform != "linux":
        console.print("[bold red]TDM is Linux-only.[/bold red]")
        return 1
    if not args.no_check:
        ensure_ytdlp()
    if args.settings:
        return edit_settings_simple()
    # Textual needs a real interactive terminal. Fall back gracefully.
    if not sys.stdin.isatty() or not sys.stdout.isatty():
        return fallback_cli(args.urls)
    try:
        run_tui(args.urls)
    except KeyboardInterrupt:
        console.print("\n[dim]bye[/dim]")
    except Exception as exc:  # terminal too limited for the TUI
        console.print(f"[yellow]TUI failed ({exc}); using simple mode.[/yellow]")
        return fallback_cli(args.urls)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
