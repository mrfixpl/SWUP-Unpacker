"""Run with python3 -B -m unittest from the script directory."""
import struct
import subprocess
import sys
import tempfile
import unittest
import zipfile
import zlib
from pathlib import Path

import swup
import engine


def fixture(name=b"proc/boot/example"):
    entry = bytearray(32) + name + b"\0"
    link = struct.pack("<H2xII12xHH", 44, 2, 0o120777, 5, 10) + b"link\0/dev/shmem\0"
    end = 92 + len(entry) + len(link) + 2
    header = bytearray(92)
    struct.pack_into("<8sIII", header, 0, b"imagefs\x04", end + 3, end, 92)
    struct.pack_into("<H2xII", entry, 0, len(entry), 1, 0o100755)
    struct.pack_into("<II", entry, 24, end, 3)
    return header + entry + link + b"\0\0abc"


class SwupTests(unittest.TestCase):
    def test_bad_paths(self):
        for name in (b"/outside", b"a/../b", b"..\\outside", b"C:/bad"):
            with self.assertRaises(ValueError):
                list(engine.imagefs(fixture(name)))

    def test_truncated(self):
        with self.assertRaises(ValueError):
            list(engine.imagefs(fixture()[:-1]))

    def test_wrapped_zip(self):
        with tempfile.TemporaryDirectory() as tmp:
            archive = Path(tmp) / "update.zip"
            out = Path(tmp) / "out"
            payload = b"A\xffD\xffO\xffD\xff".ljust(2048, b"\0") + zlib.compress(fixture())
            with zipfile.ZipFile(archive, "w") as z:
                z.writestr("a/MMX2/eifs/50/default/eifs.img", payload)
                z.writestr("a/MMX2/eifs/70/default/eifs.img", b"skipped")
            cmd = [sys.executable, swup.__file__, archive, "-o", out, "--variant", "50"]
            subprocess.run(cmd, check=True, capture_output=True)
            file = out / "eifs/50/default/eifs.img/files/proc/boot/example"
            self.assertEqual(file.read_bytes(), b"abc")
            self.assertNotEqual(subprocess.run(cmd, capture_output=True).returncode, 0)
