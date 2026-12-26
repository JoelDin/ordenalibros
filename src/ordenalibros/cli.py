"""The same engine without a window: `ordenalibros-cli scan FOLDER` and `ordenalibros-cli copy FOLDER DEST`."""

from __future__ import annotations

import argparse
import os
import sys
from collections import Counter
from pathlib import Path

from . import __version__, core
from .i18n import set_language, tr


def _size(n: float) -> str:
    for unit in ("B", "KB", "MB", "GB"):
        if n < 1000:
            return f"{n:.0f} {unit}" if unit == "B" else f"{n:.1f} {unit}"
        n /= 1000
    return f"{n:.1f} TB"


def _say(text: str) -> None:
    print(text.encode(sys.stdout.encoding or "utf-8", "replace").decode(sys.stdout.encoding or "utf-8"))


def _bar(text: str) -> None:
    """A line that rewrites itself; silent when the output goes to a file."""
    if sys.stderr.isatty():
        print(f"\r\033[K{text}", end="", file=sys.stderr, flush=True)


def _analyze(folder: Path, exclude: Path | None = None) -> core.ScanResult:
    result = core.analyze(
        folder, exclude, lambda phase, done, total: _bar(f"{phase} {done}{f'/{total}' if total else ''}")
    )
    _bar("")
    s = core.stats(result.books)
    _say(f"{s['books']} books in {s['files']} files ({_size(s['size'])}), {s['authors']} authors, {s['series']} series")
    if s["needs_review"]:
        _say(f"{s['needs_review']} books have a doubtful or unknown author")
    for folder in result.skipped:
        _say(f"Skipped, it is the destination or an earlier copy: {folder}")
    for e in result.errors:
        print(f"Could not read: {e}", file=sys.stderr)
    return result


def _scan(args) -> int:
    result = _analyze(args.folder)
    if args.export:
        kind = args.export.suffix.lower().lstrip(".") or "xlsx"
        _say(f"Saved {core.export(args.export, result.books, 'html' if kind == 'htm' else kind, result.root)}")
    else:
        for b in result.books:
            series = f" [{b.series}{' ' + b.number if b.number else ''}]" if b.series else ""
            doubt = " (?)" if b.needs_review and b.author else ""
            _say(f"{b.author or tr('Unknown author')}{doubt} - {b.title}{series}")
    return 1 if result.errors else 0


def _copy(args) -> int:
    problem = core.validate_pattern(args.pattern) or core.check_destination(args.folder, args.destination)
    if problem:
        print(problem, file=sys.stderr)
        return 2
    result = _analyze(args.folder, args.destination)
    items = core.plan(result.books, args.destination.absolute(), args.pattern)
    needed, free = core.space_needed(items), core.free_space(args.destination)
    if args.dry_run:
        for i in items:
            _say(f"{i.source}  ->  {i.target}")
        _say(f"{len(items)} files, {_size(needed)} needed, {_size(free)} free. Nothing was copied")
        return 0
    if needed > free and not args.skip_duplicates:
        print(f"Not enough space: {_size(needed)} needed, {_size(free)} free", file=sys.stderr)
        return 1
    report = core.copy(
        items, args.skip_duplicates, lambda p: _bar(f"{p.index}/{p.total} {_size(p.bytes_done)} {p.name}")
    )
    _bar("")
    count = Counter(i.status for i in items)
    _say(", ".join(f"{count[s]} {s.value.replace('_', ' ')}" for s in core.CopyStatus if count[s]) or "Nothing to copy")
    for i in items:
        if i.status is core.CopyStatus.ERROR:
            print(f"{i.source}: {i.detail}", file=sys.stderr)
    return 1 if count[core.CopyStatus.ERROR] or report.cancelled or report.out_of_space or result.errors else 0


def main(argv: list[str] | None = None) -> int:
    """Exit codes: 0 all fine, 1 something could not be done, 2 wrong arguments, 130 interrupted."""
    parser = argparse.ArgumentParser(
        prog="ordenalibros-cli", description="Sort copies of your ebooks by author and series."
    )
    parser.add_argument("--version", action="version", version=f"OrdenaLibros {__version__}")
    commands = parser.add_subparsers(required=True, metavar="COMMAND")
    scan = commands.add_parser("scan", help="list the books of a folder")
    scan.add_argument("folder", type=Path)
    scan.add_argument("--export", type=Path, metavar="FILE", help="save the list as .xlsx, .csv, .json or .html")
    scan.set_defaults(run=_scan)
    copy = commands.add_parser("copy", help="copy the books, sorted, to another folder")
    copy.add_argument("folder", type=Path)
    copy.add_argument("destination", type=Path)
    copy.add_argument("--pattern", default=core.PATTERNS[0][1], help="default: %(default)s")
    copy.add_argument("--skip-duplicates", action="store_true", help="copy identical files only once")
    copy.add_argument("--dry-run", action="store_true", help="show what would be copied and stop")
    copy.set_defaults(run=_copy)
    args = parser.parse_args(argv)
    set_language("en")
    if not args.folder.is_dir():
        print(f"Not a folder: {args.folder}", file=sys.stderr)
        return 2
    try:
        return args.run(args)
    except KeyboardInterrupt:
        print("\nInterrupted. Run it again to continue where it was", file=sys.stderr)
        return 130
    except BrokenPipeError:  # «... | head»
        os.dup2(os.open(os.devnull, os.O_WRONLY), sys.stdout.fileno())
        return 0
    except (OSError, ValueError) as e:
        print(e, file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
