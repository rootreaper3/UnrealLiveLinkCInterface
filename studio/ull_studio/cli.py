"""`ull-studio` command line: inspect, convert and stream takes to Unreal Live Link."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .take import Take, TakeError
from .editor import TakeEditor
from .validator import TakeValidator


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="ull-studio", description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)

    info = commands.add_parser("info", help="validate a take and print its subjects")
    info.add_argument("take", type=Path)

    convert = commands.add_parser("convert-skeleton", help="convert a nested skeleton/animation JSON into a take")
    convert.add_argument("source", type=Path)
    convert.add_argument("output", type=Path)
    convert.add_argument("--subject", required=True, help="Live Link subject name")
    convert.add_argument("--name", help="take name (defaults to the output file name)")
    convert.add_argument("--frame-rate", default="24")
    convert.add_argument("--start-timecode", default="00:00:00:00")

    play = commands.add_parser("play", help="stream a take to Unreal Live Link")
    play.add_argument("takes", type=Path, nargs="+", help="one or more takes; subjects are merged into one stream")
    play.add_argument("--library", default="", help="path to the Live Link C Interface shared object")
    play.add_argument("--provider", default="ULLStudio", help="provider name shown in Unreal's Live Link window")
    play.add_argument("--unicast", help="unicast endpoint of this machine, e.g. 192.168.1.10:0")
    play.add_argument("--static-endpoint", action="append", default=[],
                      help="Unreal machine to stream to, e.g. 192.168.1.20:6666 (repeatable)")
    play.add_argument("--loop", action="store_true")
    play.add_argument("--start", type=int, default=0, help="first frame")
    play.add_argument("--end", type=int, help="frame to stop before")
    play.add_argument("--max-frames", type=int, help="stop after sending this many frames")
    play.add_argument("--no-realtime", action="store_true", help="send as fast as possible")

    edit = commands.add_parser("take-edit", help="edit a take (trim, split, merge, extract, retime)")
    edit.add_argument("input", type=Path, help="input take file")
    edit.add_argument("--trim", type=int, nargs=2, metavar=("START", "END"), help="trim to frames [start, end]")
    edit.add_argument("--split", type=int, help="split at frame N")
    edit.add_argument("--extract", nargs="+", help="extract subjects by name")
    edit.add_argument("--merge", type=Path, help="merge with another take")
    edit.add_argument("--blend", type=int, help="blend frames (requires --merge)")
    edit.add_argument("--retime", help="target frame rate (24, 23.98, 30, etc)")
    edit.add_argument("--output", type=Path, required=True, help="output take file")
    edit.add_argument("--dry-run", action="store_true", help="preview without writing")

    validate = commands.add_parser("validate", help="validate a take")
    validate.add_argument("input", type=Path, help="take file to validate")
    validate.add_argument("--verbose", action="store_true", help="detailed output")

    optimize = commands.add_parser("optimize", help="optimize a take (compress, sparse encode)")
    optimize.add_argument("input", type=Path, help="input take")
    optimize.add_argument("--compress", action="store_true", help="enable zlib compression")
    optimize.add_argument("--sparse", action="store_true", help="enable sparse encoding")
    optimize.add_argument("--output", type=Path, required=True, help="output take")

    args = parser.parse_args(argv)
    try:
        if args.command == "info":
            return _info(args)
        if args.command == "convert-skeleton":
            return _convert(args)
        if args.command == "take-edit":
            return _take_edit(args)
        if args.command == "validate":
            return _validate(args)
        if args.command == "optimize":
            return _optimize(args)
        return _play(args)
    except (TakeError, OSError, KeyError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1


def _info(args: argparse.Namespace) -> int:
    take = Take.load(args.take)
    print(f"{take.name}: {take.frame_count} frames at {take.frame_rate.name} fps "
          f"({take.duration:.2f}s), starts {take.start_timecode}, ends {take.timecode_at(max(take.frame_count - 1, 0))}")
    for subject in take.subjects:
        detail = f"{len(subject.bones)} bones" if subject.role == "animation" else ""
        filled = sum(f is not None for f in subject.frames)
        print(f"  {subject.name:<24} {subject.role:<10} {filled:>6} frames  {len(subject.properties)} properties  {detail}")
    return 0


def _convert(args: argparse.Namespace) -> int:
    data = json.loads(args.source.read_text(encoding="utf-8"))
    take = Take.from_skeleton_json(data, subject=args.subject, name=args.name or args.output.stem,
                                   frame_rate=args.frame_rate, start_timecode=args.start_timecode)
    take.save(args.output)
    print(f"wrote {args.output}: {take.frame_count} frames, {len(take.subjects[0].bones)} bones")
    return 0


def _play(args: argparse.Namespace) -> int:
    takes = [Take.load(path) for path in args.takes]
    take = takes[0]
    for other in takes[1:]:
        if other.frame_rate != take.frame_rate:
            raise TakeError(f"{other.name} is {other.frame_rate.name} fps but {take.name} is {take.frame_rate.name} fps")
        take.subjects.extend(other.subjects)
    take.validate()

    try:
        import pyUnrealLiveLink as live_link
    except ImportError:
        print("error: the pyUnrealLiveLink module is not on PYTHONPATH; build it with cmake first", file=sys.stderr)
        return 1

    from .player import TakePlayer

    rc = live_link.load(args.library)
    if rc:
        print(f"error: unable to load the Live Link shared object (error {rc})", file=sys.stderr)
        return 1
    try:
        live_link.set_provider_name(args.provider)
        if args.unicast:
            live_link.set_unicast_endpoint(args.unicast)
        for endpoint in args.static_endpoint:
            live_link.add_static_endpoint(endpoint)
        rc = live_link.start_live_link()
        if rc:
            print(f"error: unable to start Live Link (error {rc})", file=sys.stderr)
            return 1
        print(f"streaming {len(take.subjects)} subjects as provider {args.provider!r}; Ctrl+C to stop")
        player = TakePlayer(take, live_link)
        sent = player.play(start=args.start, end=args.end, loop=args.loop, realtime=not args.no_realtime,
                           max_frames=args.max_frames)
        print(f"sent {sent} frames")
    except KeyboardInterrupt:
        print("stopped")
    finally:
        live_link.unload()
    return 0


def _take_edit(args: argparse.Namespace) -> int:
    """Edit a take: trim, split, merge, extract, retime."""
    take = Take.load(args.input)
    editor = TakeEditor(take)

    if args.trim:
        take = editor.trim(args.trim[0], args.trim[1])
        editor = TakeEditor(take)

    if args.split:
        left, right = editor.split(args.split)
        # Save left part with _left suffix
        output_left = Path(str(args.output).replace(args.output.suffix, "_left" + args.output.suffix))
        left.save(output_left)
        print(f"wrote {output_left}: {left.frame_count} frames")
        # Continue with right part
        take = right
        editor = TakeEditor(take)

    if args.extract:
        take = editor.extract(args.extract)
        editor = TakeEditor(take)

    if args.merge:
        other = Take.load(args.merge)
        take = editor.merge(other, overlap_frames=args.blend or 0)
        editor = TakeEditor(take)

    if args.retime:
        take = editor.retime(args.retime)

    if args.dry_run:
        print(f"Would write {take.frame_count} frames to {args.output}")
        return 0

    take.save(args.output)
    print(f"wrote {args.output}: {take.frame_count} frames")
    return 0


def _validate(args: argparse.Namespace) -> int:
    """Validate a take."""
    take = Take.load(args.input)
    validator = TakeValidator(take)

    errors = validator.validate_schema()
    errors.extend(validator.validate_ranges())

    if errors:
        for err in errors:
            print(f"ERROR: {err}")
        return 1

    perf = validator.profile_performance()
    if args.verbose:
        print(f"Valid! {perf['frame_count']} frames, {perf['subject_count']} subjects")
        print(f"Memory estimate: {perf['memory_estimate_mb']:.1f} MB")
        print(f"File (uncompressed): {perf['file_size_uncompressed_mb']:.1f} MB")
        print(f"File (compressed): {perf['file_size_compressed_mb']:.1f} MB")
        print(f"Sparse reduction factor: {perf['sparse_reduction_factor']:.1%}")
    else:
        print(f"Valid! {perf['frame_count']} frames, {perf['subject_count']} subjects")

    return 0


def _optimize(args: argparse.Namespace) -> int:
    """Optimize a take (compress, sparse encode)."""
    take = Take.load(args.input)

    # Save with options
    if args.input.suffix == ".utk":
        from .binary import TakeBinary
        TakeBinary.save(take, args.output, compress=args.compress)
    else:
        take.save(args.output)

    input_size = args.input.stat().st_size
    output_size = args.output.stat().st_size
    reduction = (1 - output_size / input_size) * 100

    print(f"optimized: {input_size} → {output_size} bytes ({reduction:.1f}% reduction)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
