"""Small Tk desktop app. Widgets are accessed only from the main thread."""
import json
import os
from pathlib import Path
from queue import Empty, Queue
import subprocess
import sys
import tempfile
from threading import Event, Thread
import time
import tkinter as tk
from tkinter import filedialog, messagebox, ttk
from urllib.error import HTTPError
from urllib.request import Request
import webbrowser

from tkinterdnd2 import COPY, DND_FILES, REFUSE_DROP, TkinterDnD

import app_icons
import engine
import releases
import update_ui
import updater


def settings_path():
    if sys.platform == "darwin":
        base = Path.home() / "Library/Application Support"
    elif sys.platform == "win32":
        base = Path(os.environ["APPDATA"])
    else:
        base = Path(os.environ.get("XDG_CONFIG_HOME", Path.home() / ".config"))
    return base / "SWUP Unpacker/settings.json"


def latest():
    try:
        req = Request(releases.LATEST, headers={"User-Agent": "SWUP-Unpacker"})
        with updater.secure_opener().open(req, timeout=8) as response:
            data = json.loads(response.read(2 ** 20))
        return data if releases.newer_release(data) else None
    except HTTPError as exc:
        if exc.code in (403, 429):
            raise ValueError("GitHub limited or denied the request. Try later.") from exc
        if exc.code == 404:
            raise ValueError("No public release available.") from exc
        raise


def destination(path):
    if not path.is_file() or path.suffix.lower() not in (".ifs", ".img"):
        raise ValueError("Choose one local .ifs or .img file.")
    fmt = engine.inspect_image(path)
    while True:
        parent = filedialog.askdirectory(title=f"Choose destination for {path.name}", mustexist=False)
        if not parent:
            return None
        dest = Path(parent) / path.name
        if dest.exists() or dest.is_symlink():
            messagebox.showwarning("Already exists", f"{dest} already exists. Choose another folder.")
            continue
        if messagebox.askyesno("Extract image", f"Extract {fmt} into\n{dest}?"):
            return dest
        return None


def extract(path, dest, progress):
    def report(count):
        if count == 1 or count % 50 == 0:
            progress(count)
    return engine.extract(path, dest, progress=report)


class Window:
    def __init__(self, root, smoke=False):
        self.root = root
        self.busy = False
        self.checking = False
        self.cancel = Event()
        self.events = Queue()
        self.config = {}
        self.pending = None
        if not smoke:
            try:
                if sys.platform == "darwin" and not settings_path().exists():
                    import plistlib
                    old = Path.home() / "Library/Preferences/com.mrfixpl.SWUP Unpacker.plist"
                    data = plistlib.loads(old.read_bytes()) if old.is_file() else {}
                else:
                    data = json.loads(settings_path().read_text())
                if isinstance(data, dict):
                    self.config = {k: data[k] for k in ("auto", "last", "expected")
                                   if isinstance(data.get(k), (str, int, float))}
            except (OSError, ValueError):
                pass
        root.title("SWUP Unpacker")
        self.icon = tk.PhotoImage(file=str(app_icons.png(128)))
        if sys.platform != "darwin" or not getattr(sys, "frozen", False):
            root.iconphoto(True, self.icon)
        root.minsize(432, 302)
        root.protocol("WM_DELETE_WINDOW", self.close)
        body = ttk.Frame(root, padding=(22, 14, 22, 16))
        body.pack(fill="both", expand=True)
        top = ttk.Frame(body)
        top.pack(fill="x")
        self.badge = self.icon.subsample(4)
        ttk.Label(top, image=self.badge).pack(side="left", padx=(0, 8))
        ttk.Label(top, text="SWUP Unpacker", font=("TkDefaultFont", 15, "bold")).pack(side="left")
        ttk.Label(top, text="v" + releases.VERSION).pack(side="left", padx=9)
        more = ttk.Menubutton(top, text="•••", width=4)
        more.pack(side="right")
        self.menu = tk.Menu(more, tearoff=False)
        more.configure(menu=self.menu)
        self.auto = tk.BooleanVar(value=self.config.get("auto", True) is not False)
        self.menu.add_command(label="Check for Updates...", command=lambda: self.check(True))
        self.menu.add_checkbutton(label="Check automatically", variable=self.auto,
                                  command=lambda: self.save(auto=self.auto.get()))
        self.menu.add_separator()
        self.menu.add_command(label="About...", command=lambda: webbrowser.open(releases.HOME))
        self.zone = tk.Canvas(body, width=388, height=172, bg="#f1f7fa", highlightthickness=0,
                              takefocus=True, cursor="hand2" if sys.platform != "darwin" else "pointinghand")
        self.zone.pack(fill="both", expand=True, pady=(14, 10))
        self.zone.bind("<Configure>", self.paint)
        for event in ("<FocusIn>", "<FocusOut>", "<Enter>", "<Leave>"):
            self.zone.bind(event, self.paint)
        self.zone.drop_target_register(DND_FILES)
        self.zone.dnd_bind("<<DropEnter>>", self.hover)
        self.zone.dnd_bind("<<DropLeave>>", lambda _: self.paint())
        self.zone.dnd_bind("<<Drop>>", self.drop)
        for event in ("<Button-1>", "<Return>", "<space>"):
            self.zone.bind(event, self.browse)
        root.bind("<Command-o>" if sys.platform == "darwin" else "<Control-o>", self.browse)
        self.status = tk.StringVar(value="One local image at a time")
        ttk.Label(body, textvariable=self.status, wraplength=380).pack(anchor="w")
        self.progress = ttk.Progressbar(body)
        self.folder = ttk.Button(body, text="Open folder", command=self.open_folder)
        self.stop = ttk.Button(body, text="Cancel download", command=self.cancel.set)
        if smoke:
            return
        expected = self.config.get("expected")
        if expected:
            self.status.set(f"Updated to {expected}" if expected == "v" + releases.VERSION
                            else f"Still on v{releases.VERSION}. Finish installing {expected} or retry.")
            self.save(expected=None)
        root.after(60, self.poll)
        last = self.config.get("last", 0)
        if self.auto.get() and (not isinstance(last, (int, float)) or time.time() - last >= 86400):
            root.after(200, self.check)

    def paint(self, event=None, active=False):
        zone = self.zone
        w, h = zone.winfo_width(), zone.winfo_height()
        x, y = w // 2, h // 2
        active = active or zone.focus_get() == zone or getattr(event, "type", None) == tk.EventType.Enter
        zone.delete("all")
        zone.configure(bg="#e3f3f6" if active else "#f1f7fa")
        zone.create_rectangle(2, 2, w-3, h-3, outline="#087c80" if active else "#8aabb9",
                              width=2, dash=(6, 4))
        for points, color in [((x-18,y-33,x-18,y-21,x+18,y-21,x+18,y-33), "#193e54"),
                              ((x,y-58,x,y-31), "#087c80"),
                              ((x-10,y-41,x,y-31,x+10,y-41), "#087c80")]:
            zone.create_line(*points, width=3, capstyle="round", joinstyle="round", fill=color)
        zone.create_text(x, y+9, text="Drop an .ifs or .img file here",
                         font=("TkDefaultFont", 15, "bold"), fill="#163048")
        zone.create_text(x, y+38, text="or click to browse", font=("TkDefaultFont", 12), fill="#086967")

    def save(self, **values):
        self.config.update(values)
        path = settings_path()
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(json.dumps(self.config))
        except OSError:
            self.status.set("Could not save your update preferences.")

    def hover(self, event):
        if self.busy:
            return REFUSE_DROP
        self.paint(active=True)
        return COPY

    def drop(self, event):
        self.paint()
        if self.busy:
            return REFUSE_DROP
        try:
            paths = self.root.tk.splitlist(event.data)
        except tk.TclError:
            paths = ()
        if len(paths) != 1:
            self.status.set("Drop one local .ifs or .img file at a time.")
            return REFUSE_DROP
        self.busy = True
        self.root.after_idle(self.choose, Path(paths[0]))
        return COPY

    def browse(self, event=None):
        if self.busy:
            return
        self.busy = True
        name = filedialog.askopenfilename(title="Choose firmware", filetypes=[
            ("Firmware", ("*.ifs", "*.img", "*.IFS", "*.IMG"))])
        if name:
            self.choose(Path(name))
        else:
            self.busy = False

    def choose(self, path):
        try:
            dest = destination(path)
        except (ValueError, OSError) as exc:
            self.status.set(str(exc))
            dest = None
        if not dest:
            self.busy = False
            return
        self.dest = dest
        self.begin(f"Reading {path.name}…")
        self.worker("extract", lambda: extract(path, dest, lambda n: self.events.put(("count", n))))

    def begin(self, status):
        self.busy = True
        self.folder.pack_forget()
        self.status.set(status)
        self.progress.configure(mode="indeterminate", value=0)
        self.progress.pack(fill="x", pady=6)
        self.progress.start()

    def worker(self, kind, action):
        def run():
            try:
                value = action()
            except Exception as exc:
                value = exc
            self.events.put((kind, value))
        Thread(target=run, daemon=True).start()

    def poll(self):
        try:
            while True:
                kind, value = self.events.get_nowait()
                if kind == "check":
                    self.pending = (value, self.manual)
                    self.checking = False
                elif kind == "count":
                    self.status.set(f"Extracting… {value:,} files written")
                elif kind == "percent":
                    self.progress.stop()
                    self.progress.configure(mode="determinate", value=value)
                else:
                    self.progress.stop()
                    self.progress.pack_forget()
                    self.busy = False
                    if kind == "download":
                        self.downloaded(value)
                    elif isinstance(value, Exception):
                        self.status.set(f"Extraction failed. {value}\nCheck for partial output in {self.dest}")
                    else:
                        fmt, count = value
                        self.status.set(f"{fmt} · {count:,} files saved to {self.dest}")
                        self.folder.pack(anchor="e", pady=(8, 0))
        except Empty:
            pass
        if self.pending and not self.busy:
            args, self.pending = self.pending, None
            self.offer(*args)
        if not getattr(self, "closing", False):
            self.root.after(60, self.poll)

    def check(self, manual=False):
        if self.pending:
            self.pending = (self.pending[0], manual or self.pending[1])
            return
        if self.checking or hasattr(self, "download"):
            self.manual = self.manual or manual
            return
        if not manual and not self.auto.get():
            return
        self.manual = manual
        self.checking = True
        self.save(last=time.time())
        self.worker("check", latest)

    def offer(self, data, manual):
        if isinstance(data, Exception) or not data:
            if manual:
                messagebox.showinfo("Update check", f"Could not check for updates. {data}" if data else "Up to date")
            return
        self.busy = True
        tag = data["tag_name"]
        url = f"{releases.HOME}/releases/tag/{tag}"
        name = updater.available(data)
        prompt = tk.Toplevel(self.root)
        prompt.title("Update available")
        prompt.transient(self.root)
        ttk.Label(prompt, text=f"{tag} is available. You have v{releases.VERSION}.", padding=18).pack()
        ttk.Button(prompt, text="Release notes", command=lambda: webbrowser.open(url)).pack()
        buttons = ttk.Frame(prompt, padding=14)
        buttons.pack()
        accepted = tk.BooleanVar(value=False)

        def accept():
            accepted.set(True)
            prompt.destroy()

        ttk.Button(buttons, text="Later", command=prompt.destroy).pack(side="left")
        ttk.Button(buttons, text="Download and Update" if name else "View release",
                   command=accept).pack(side="left", padx=6)
        prompt.wait_visibility()
        prompt.grab_set()
        self.root.wait_window(prompt)
        self.busy = False
        if not accepted.get():
            return
        if not name:
            webbrowser.open(url)
            return
        try:
            self.download = tempfile.TemporaryDirectory(prefix="swup-")
        except OSError as exc:
            self.status.set(str(exc))
            return
        self.tag = tag
        self.cancel.clear()
        self.begin(f"Downloading and verifying {tag}…")
        self.stop.pack(anchor="e")

        def report(done, total):
            if total > 0:
                self.events.put(("percent", min(99, 100 * done // total)))

        self.worker("download", lambda: updater.fetch(tag, name, Path(self.download.name),
                                                       self.cancel.is_set, report))

    def downloaded(self, value):
        self.stop.pack_forget()
        try:
            if self.cancel.is_set() or isinstance(value, updater.Cancelled):
                self.status.set("Update cancelled.")
            elif isinstance(value, Exception):
                self.status.set(f"Update failed. {value or type(value).__name__}")
            else:
                self.status.set("Download verified.")
                update_ui.handoff(self, value, self.tag)
        except (OSError, subprocess.SubprocessError) as exc:
            self.status.set(f"Installation failed. {exc}")
        finally:
            self.download.cleanup()
            del self.download

    def open_folder(self):
        if sys.platform == "win32":
            os.startfile(str(self.dest))
        else:
            subprocess.Popen(["open" if sys.platform == "darwin" else "xdg-open", str(self.dest)])

    def close(self):
        if self.busy:
            self.cancel.set()
            self.status.set("Please wait for the current operation to finish.")
            return
        self.closing = True
        self.root.destroy()


if __name__ == "__main__":
    if sys.argv[1:] in (["--headless-test"], ["--smoke-test"]):
        import smoke
        smoke.run()
        tk.Tcl().eval("info library")
        updater.secure_opener()
        if sys.platform == "darwin" and hasattr(sys, "_MEIPASS"):
            import ctypes
            libs = list(Path(sys._MEIPASS).glob("tkinterdnd2/tkdnd/*/*.dylib"))
            if len(libs) != 1:
                raise RuntimeError("Expected one native TkDND library")
            ctypes.CDLL(str(libs[0]))
        if sys.argv[1] == "--smoke-test":
            root = TkinterDnD.Tk()
            window = Window(root, smoke=True)
            root.update()
            root.destroy()
    else:
        root = TkinterDnD.Tk()
        window = Window(root)
        root.mainloop()
