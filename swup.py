#!/usr/bin/env python3
"""Read MHI2 MMX2 firmware offline."""
import argparse
from pathlib import Path
import struct
import zipfile
import zlib

from engine import check, extract, inspect_image, safe


def images(source, args):
    import tempfile
    import shutil
    if source.is_file() and source.suffix.lower() in (".img", ".ifs"):
        yield source.name, source
        return

    def select(parts):
        if len(parts) != 4 or any(p.startswith(".") for p in parts):
            return False
        group, variant, _, name = parts
        return (name.lower().endswith((".img", ".ifs")) and
                (not args.variant or variant in args.variant) and
                (not args.component or group in args.component))

    if source.is_dir():
        root = source / "MMX2" if (source / "MMX2").is_dir() else source
        for path in sorted(root.glob("*/*/*/*")):
            rel = path.relative_to(root)
            if select(rel.parts) and path.is_file():
                check(root.resolve() in path.resolve().parents, "Image outside MMX2")
                yield safe(rel.as_posix()), path
    else:
        with zipfile.ZipFile(source) as archive, tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "image"
            for member in archive.infolist():
                parts = member.filename.split("/")
                if len(parts) >= 5 and parts[-5] == "MMX2" and select(parts[-4:]):
                    rel = safe("/".join(parts[-4:]))
                    check(member.file_size <= 4 << 30, "ZIP image over 4 GiB")
                    with archive.open(member) as src, path.open("wb") as out:
                        shutil.copyfileobj(src, out, 1 << 20)
                    yield rel, path


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path, help="Update directory, MMX2, ZIP or individual image")
    parser.add_argument("-o", "--output", type=Path, default=Path("swup-out"), help="New folder")
    parser.add_argument("--variant", action="append", help="e.g. 70 (repeatable)")
    parser.add_argument("--component", action="append", help="e.g. app or mifs-stage2 (repeatable)")
    parser.add_argument("--list", action="store_true", help="Identify images without unpacking")
    parser.add_argument("--keep-ifs", action="store_true", help="Also save decoded IFS containers")
    args = parser.parse_args()
    rel = str(args.source)
    try:
        found = False
        for rel, path in images(args.source, args):
            if not found and not args.list:
                args.output.mkdir(mode=0o700, parents=True)
            found = True
            if args.list:
                print(f"{inspect_image(path, Path(rel).name):12} {path.stat().st_size:12}  {rel}")
            else:
                dest = args.output / rel
                fmt, count = extract(path, dest, args.keep_ifs, filename=Path(rel).name)
                print(f"{fmt:12} {count:5} files   {dest}", flush=True)
        check(found, "No matching MMX2 images")
    except (OSError, ValueError, struct.error, zlib.error, zipfile.BadZipFile,
            RuntimeError, IndexError) as error:
        parser.exit(1, f"{rel}: {error}\n")


if __name__ == "__main__":
    main()
