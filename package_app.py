"""Smoke-test bundled Tk and LZO and wrap the application for local testing."""
import os
from pathlib import Path
import platform
import shutil
import subprocess
import sys
import tempfile

import app_icons
import releases

system = platform.system()
arch = os.environ.get("SWUP_ARCH", platform.machine()) if system == "Darwin" else platform.machine()
name = releases.asset_name("v" + releases.VERSION, system, arch)
if not name:
    sys.exit("Unsupported target architecture")
out = Path("dist") / name
folder = Path("dist/SWUP Unpacker")
app = Path("dist") / arch / "SWUP Unpacker.app"
exe = {"Darwin": app / "Contents/MacOS/SWUP Unpacker", "Windows": folder / "SWUP Unpacker.exe",
       "Linux": folder / "SWUP Unpacker"}[system]


def run(*args, **env):
    subprocess.run(args, check=True, env={**os.environ, **env}, timeout=300)


if arch == platform.machine():
    run(exe, "--headless-test" if os.getenv("SWUP_HEADLESS") else "--smoke-test")
else:
    print(f"Cross-build for {arch}. Run --smoke-test on target hardware.")
if system == "Darwin":
    run("codesign", "--verify", "--deep", "--strict", app)
    for f in app.rglob("*"):
        if f.is_file() and not f.is_symlink():
            with f.open("rb") as stream:
                if stream.read(4) in (b"\xca\xfe\xba\xbe", b"\xcf\xfa\xed\xfe", b"\xca\xfe\xba\xbf"):
                    actual = subprocess.check_output(["lipo", "-archs", f], text=True).strip()
                    if actual != arch:
                        sys.exit(f"{f} has {actual}, expected {arch}")
    with tempfile.TemporaryDirectory(dir="build") as tmp:
        run("ditto", app, Path(tmp) / app.name)
        (Path(tmp) / "Applications").symlink_to("/Applications")
        with tempfile.TemporaryDirectory(dir="build") as staging:
            image = Path(staging) / "source.dmg"
            run("hdiutil", "makehybrid", "-hfs", "-hfs-volume-name", "SWUP Unpacker",
                "-o", image, tmp)
            run("hdiutil", "convert", image, "-format", "UDZO", "-ov", "-o", out)
    run("hdiutil", "verify", out)
elif system == "Windows":
    run("iscc", "packaging.d/windows.iss", SWUP_VERSION=releases.VERSION)
else:
    with tempfile.TemporaryDirectory(dir="build") as tmp:
        root = Path(tmp) / "AppDir"
        shutil.copytree(folder, root / "usr/bin", symlinks=True)
        shutil.copy2("packaging.d/swup.desktop", root)
        shutil.copy2(app_icons.png(256), root / "swup.png")
        (root / "usr/bin/swup").symlink_to("SWUP Unpacker")
        (root / "AppRun").symlink_to("usr/bin/SWUP Unpacker")
        run("build/appimagetool", "--appimage-extract-and-run", root, out, ARCH="x86_64")
    run(out, "--appimage-extract-and-run", "--smoke-test")
if not out.is_file():
    sys.exit(f"Package missing: {out}")
print(out)
