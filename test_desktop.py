"""Desktop controller tests that also work without a window server."""
import io
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import tkinter as tk
import unittest
from unittest.mock import Mock, patch
from urllib.error import HTTPError

import desktop
import releases
import swup
from test_swup import fixture


class DesktopTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.source = self.root / "sample input.ifs"
        self.source.write_bytes(fixture())
        self.parent = self.root / "new folder"
        self.parent.mkdir()
        self.dest = self.parent / self.source.name

    def test_drop_path_spaces(self):
        window = Mock(busy=False)
        window.root.tk = tk.Tcl().tk
        event = Mock(data="{" + str(self.source) + "}")
        self.assertEqual(desktop.Window.drop(window, event), desktop.COPY)
        window.root.after_idle.assert_called_once_with(window.choose, self.source)
        self.assertEqual(desktop.Window.drop(window, event), desktop.REFUSE_DROP)

    def test_multiple_files(self):
        window = Mock(busy=False)
        window.root.tk = tk.Tcl().tk
        self.assertEqual(desktop.Window.drop(window, Mock(data="one.img two.img")), desktop.REFUSE_DROP)
        window.root.after_idle.assert_not_called()

    def test_matches_cli(self):
        with patch("desktop.filedialog.askdirectory", return_value=str(self.parent)), \
                patch("desktop.messagebox.askyesno", return_value=True):
            dest = desktop.destination(self.source)
        progress = Mock()
        self.assertEqual(desktop.extract(self.source, dest, progress), ("IFS", 1))
        progress.assert_called_once_with(1)
        cli = self.root / "cli"
        subprocess.run([sys.executable, swup.__file__, self.source, "-o", cli], check=True)
        self.assertEqual((self.dest / "manifest.json").read_bytes(),
                         (cli / self.source.name / "manifest.json").read_bytes())
        self.assertEqual((self.dest / "files/proc/boot/example").read_bytes(), b"abc")
        report = json.loads((self.dest / "manifest.json").read_text())
        self.assertEqual(report["entries"][-1]["target"], "/dev/shmem")
        self.assertFalse((self.dest / "files/link").is_symlink())

    def test_new_destination(self):
        new = self.parent / "Brand new folder"
        with patch("desktop.filedialog.askdirectory", return_value=str(new)) as picker, \
                patch("desktop.messagebox.askyesno", side_effect=[False, True]):
            self.assertIsNone(desktop.destination(self.source))
            self.assertFalse(picker.call_args.kwargs["mustexist"])
            self.assertFalse(new.exists())
            dest = desktop.destination(self.source)
        desktop.extract(self.source, dest, Mock())
        self.assertTrue((new / self.source.name / "manifest.json").is_file())

    def test_cancel_after_collision(self):
        self.dest.write_text("protected")
        with patch("desktop.filedialog.askdirectory", side_effect=[str(self.parent), ""]), \
                patch("desktop.messagebox.showwarning") as warn:
            self.assertIsNone(desktop.destination(self.source))
            warn.assert_called_once()
        self.assertEqual(self.dest.read_text(), "protected")

    def test_unknown_image(self):
        self.source.write_bytes(b"unknown")
        with patch("desktop.filedialog.askdirectory") as dialog, self.assertRaises(ValueError):
            desktop.destination(self.source)
        dialog.assert_not_called()

    def test_truncation(self):
        self.source.write_bytes(fixture()[:-1])
        with self.assertRaises(ValueError):
            desktop.extract(self.source, self.dest, Mock())
        self.assertFalse((self.dest / "manifest.json").exists())

    def test_write_failure(self):
        with patch("desktop.engine.extract", side_effect=PermissionError("Access denied")), \
                self.assertRaises(PermissionError):
            desktop.extract(self.source, self.dest, Mock())

    def test_checks(self):
        with patch("desktop.updater.secure_opener") as opener:
            response = opener.return_value.open
            response.return_value = io.BytesIO(b'{"tag_name":"v0.0.1"}')
            self.assertIsNone(desktop.latest())
            response.return_value = io.BytesIO(b'{"tag_name":"v99.0.0"}')
            self.assertEqual(desktop.latest()["tag_name"], "v99.0.0")
            for code, text in [(404, "No public"), (429, "limited")]:
                response.side_effect = HTTPError(releases.LATEST, code, "", {}, None)
                with self.assertRaisesRegex(ValueError, text):
                    desktop.latest()
            response.side_effect = TimeoutError()
            with self.assertRaises(TimeoutError):
                desktop.latest()

    def test_versions(self):
        self.assertEqual(releases.newer_release({"tag_name": "v1.10.0"}, "1.9.0"), "v1.10.0")
        for version in ("v1.0.0", "v1.9.0"):
            self.assertIsNone(releases.newer_release({"tag_name": version}, "1.9.0"))
        for bad in ({}, {"tag_name": "v1.1.1-beta"}, {"tag_name": "v2.0.0", "prerelease": True}):
            with self.assertRaises(ValueError):
                releases.newer_release(bad)
