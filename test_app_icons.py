import struct
import tempfile
import unittest
from pathlib import Path

import app_icons


class IconTests(unittest.TestCase):
    def test_windows_frames(self):
        with tempfile.TemporaryDirectory() as tmp:
            icon = Path(tmp) / "swup.ico"
            app_icons.windows_icon(icon)
            raw = icon.read_bytes()
        self.assertEqual(struct.unpack_from("<HHH", raw), (0, 1, 5))
        for index, size in enumerate((16, 32, 64, 128, 256)):
            w, h, length, offset = struct.unpack_from("<BB6xII", raw, 6 + 16 * index)
            self.assertEqual((w or 256, h or 256), (size, size))
            self.assertEqual(raw[offset:offset + length], app_icons.png(size).read_bytes())

    def test_mac_renditions(self):
        with tempfile.TemporaryDirectory() as tmp:
            icon = Path(tmp) / "swup.icns"
            app_icons.mac_icon(icon)
            raw = icon.read_bytes()
        self.assertEqual(struct.unpack_from(">4sI", raw), (b"icns", len(raw)))
        pos = 8
        frames = {}
        while pos < len(raw):
            kind, length = struct.unpack_from(">4sI", raw, pos)
            self.assertGreater(length, 8)
            frames[kind] = raw[pos + 8:pos + length]
            pos += length
        self.assertEqual(pos, len(raw))
        self.assertEqual(len(frames), 11)
        self.assertEqual(frames[b"ic10"], app_icons.png(1024).read_bytes())
        self.assertEqual(frames[b"ic12"], app_icons.png(64).read_bytes())
