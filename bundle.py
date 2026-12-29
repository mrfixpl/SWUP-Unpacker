"""Build the portable PyInstaller directory or single-architecture macOS app from repo root."""
import hashlib
import os
from pathlib import Path
import platform
import subprocess
import sys
import tarfile
import urllib.request

import app_icons
import releases

system = platform.system()
arch = os.environ.get("SWUP_ARCH", platform.machine()) if system == "Darwin" else platform.machine()
if not releases.asset_name("v" + releases.VERSION, system, arch):
    sys.exit("Unsupported target architecture")
output = Path("dist") / arch if system == "Darwin" else Path("dist")
build = Path("build")
build.mkdir(exist_ok=True)
archive = build / "lzo.tar.gz"
if not archive.exists():
    urllib.request.urlretrieve("https://www.oberhumer.com/opensource/lzo/download/lzo-2.10.tar.gz", archive)
if hashlib.sha256(archive.read_bytes()).hexdigest() != "c0f892943208266f9b6543b3ae308fab6284c5c90e627931446fb49b4221a072":
    sys.exit("Unexpected LZO source hash")
with tarfile.open(archive) as source:
    source.extractall(build, filter="data")
root = build / "lzo-2.10"
lib = build / {"Windows": "lzo2.dll", "Darwin": "liblzo2.dylib", "Linux": "liblzo2.so.2"}[system]
src = str(root / "src/lzo1z_d2.c")
include = str(root / "include")
icon_dir = app_icons.CATALOG.relative_to(Path(__file__).resolve().parent)
options = ["--add-data", f"{app_icons.png(128)}:{icon_dir.as_posix()}"]
if system == "Darwin":
    app_icons.mac_icon(build / "swup.icns")
    options += ["--icon", str((build / "swup.icns").resolve())]
elif system == "Windows":
    app_icons.windows_icon(build / "swup.ico")
    options += ["--icon", str((build / "swup.ico").resolve())]
from importlib.metadata import distribution
for package in ("cffi", "cryptography", "pyinstaller", "tkinterdnd2", "certifi"):
    dist = distribution(package)
    for entry in dist.files or []:
        if ".dist-info/licenses/" in str(entry):
            options.extend(["--add-data", f"{dist.locate_file(entry)}:licenses/{package}"])

if system == "Windows":
    cmd = ["cl", "/LD", "/O2", "/I" + include, src, "/link", "/EXPORT:lzo1z_decompress_safe", "/OUT:" + str(lib)]
elif system == "Darwin":
    cmd = ["clang", "-O2", "-mmacosx-version-min=14.0", "-arch", arch, "-dynamiclib", "-I" + include, src, "-o", str(lib)]
    os.environ["SWUP_ARCH"] = arch
    options += ["--additional-hooks-dir", str(Path("packaging.d").resolve()), "--target-arch", arch, "--osx-bundle-identifier", "pl.mrfix.swupunpacker"]
else:
    cmd = ["cc", "-O2", "-shared", "-fPIC", "-I" + include, src, "-o", str(lib)]
subprocess.run(cmd, check=True)
if Path("update-key.pub").exists() and releases.VERSION != "0.3.1":
    if len(Path("update-key.pub").read_bytes()) != 32:
        sys.exit("Expected a raw 32-byte Ed25519 public key")
    options += ["--add-data", str(Path("update-key.pub").resolve()) + ":."]
if os.getenv("GITHUB_REF_TYPE") == "tag":
    tag = os.getenv("GITHUB_REF_NAME")
    if tag != "v" + releases.VERSION:
        sys.exit("Tag must match releases.VERSION")
    if tag not in ("v0.3.0", "v0.3.1") and not Path("update-key.pub").exists():
        sys.exit("A trusted public key is required after the manual-update release")
subprocess.run([sys.executable, "-m", "PyInstaller", "--noconfirm", "--windowed",
                "--name", "SWUP Unpacker", "--specpath", "build", "--workpath", f"build/pyi-{arch}",
                "--distpath", str(output),
                "--add-binary", f"{lib.resolve()}:.",
                "--add-data", f"{root.resolve()}/COPYING:licenses/LZO",
                "--add-data", f"{archive.resolve()}:licenses/LZO",
                "--add-data", f"{Path('NOTICES.md').resolve()}:licenses",
                *options, "desktop.py"], check=True)
if system == "Darwin":
    import plistlib
    app = output / "SWUP Unpacker.app"
    plist = app / "Contents/Info.plist"
    info = plistlib.loads(plist.read_bytes())
    info.update(CFBundleVersion=releases.VERSION, CFBundleShortVersionString=releases.VERSION,
                LSMinimumSystemVersion="14.0")
    plist.write_bytes(plistlib.dumps(info))
    subprocess.run(["codesign", "--force", "--sign", "-", str(app)], check=True)
