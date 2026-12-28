"""Platform-specific handoff of a verified update."""
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
from tkinter import filedialog, messagebox

import updater


def save_copy(package):
    name = filedialog.asksaveasfilename(title="Save verified update in a new file",
                                       initialfile=package.name)
    if name:
        with package.open("rb") as src, open(name, "xb") as dst:
            shutil.copyfileobj(src, dst)
        messagebox.showinfo("Verified update saved",
                            "Quit SWUP Unpacker and install the saved package using your usual method.")


def handoff(window, package, tag):
    if sys.platform == "darwin":
        cache = Path.home() / "Library/Caches/pl.mrfix.swupunpacker"
        cache.mkdir(parents=True, exist_ok=True)
        image = cache / package.name
        shutil.move(str(package), str(image))
        subprocess.run(["open", str(image)], check=True)
        messagebox.showinfo("Finish updating",
                            "Quit SWUP Unpacker, then drag the new app into Applications and choose Replace.")
    elif sys.platform == "win32" and getattr(sys, "frozen", False):
        folder = Path(tempfile.mkdtemp(prefix="swup-installer-"))
        installer = package.rename(folder / package.name)
        os.startfile(str(installer))
    elif sys.platform == "linux" and os.getenv("APPIMAGE"):
        current = Path(os.environ["APPIMAGE"])
        if not current.is_file() or current.is_symlink() or not os.access(current.parent, os.W_OK):
            return save_copy(package)
        staged = updater.stage_linux(package, current)
        env = os.environ.copy()
        env["LD_LIBRARY_PATH"] = env.pop("LD_LIBRARY_PATH_ORIG", "")
        subprocess.Popen(["/bin/sh", "-c", updater.REPLACE, "swup", str(os.getpid()),
                          str(current.absolute()), str(staged.absolute())], env=env, start_new_session=True)
    else:
        return save_copy(package)
    window.save(expected=tag)
    if sys.platform != "darwin":
        window.close()
