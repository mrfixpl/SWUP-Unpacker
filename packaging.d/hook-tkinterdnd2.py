"""Include only the TkDND library and scripts matching the requested Mac."""
import os
from pathlib import Path
import tkinter
import tkinterdnd2

arch = os.environ["SWUP_ARCH"]
name = {"arm64": "osx-arm64", "x86_64": "osx-x64"}[arch]
base = Path(tkinterdnd2.__file__).parent / "tkdnd"
if tkinter.TclVersion >= 9 and (base / (name + "-tcl9")).exists():
    name += "-tcl9"
destination = f"tkinterdnd2/tkdnd/{name}"
datas = [(str(p), destination) for p in (base / name).glob("*.tcl")]
binaries = [(str(p), destination) for p in (base / name).glob("*.dylib")]
if len(binaries) != 1:
    raise RuntimeError(f"No unique TkDND library for {name}")
