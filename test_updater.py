import hashlib
import io
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch, Mock

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

import releases
import updater


class UpdateTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.tag = "v9.0.0"
        self.key = Ed25519PrivateKey.generate()
        pub = self.root / "key"
        pub.write_bytes(self.key.public_key().public_bytes_raw())
        for mock in (patch("updater.KEY", pub), patch("platform.system", return_value="Darwin"),
                     patch("platform.machine", return_value="arm64")):
            mock.start()
            self.addCleanup(mock.stop)
        self.name = releases.asset_name(self.tag, "Darwin", "arm64")
        self.payload = b"synthetic release"
        manifest = f"{hashlib.sha256(self.payload).hexdigest()}  {self.name}\n".encode()
        self.assets = {"SHA256SUMS": manifest, "SHA256SUMS.sig": self.key.sign(manifest),
                       self.name: self.payload}

    def fetch(self, cancelled=lambda: False):
        def read(url, timeout):
            result = io.BytesIO(self.assets[url.split("/")[-1]])
            result.headers = {}
            return result
        with patch("updater.build_opener") as opener:
            opener.return_value.open.side_effect = read
            return updater.fetch(self.tag, self.name, self.root, cancelled, Mock())

    def test_signed_download(self):
        self.assertEqual(self.fetch().read_bytes(), self.payload)

    def test_wrong_platform_or_missing_manifest(self):
        data = {"tag_name": self.tag, "assets": [{"name": n} for n in self.assets]}
        self.assertEqual(updater.available(data), self.name)
        data["assets"].pop()
        self.assertIsNone(updater.available(data))
        self.assertIsNone(releases.asset_name(self.tag, "Linux", "aarch64"))

    def test_invalid_signature(self):
        self.assets["SHA256SUMS.sig"] = bytes(64)
        with self.assertRaises(InvalidSignature):
            self.fetch()
        self.assertFalse((self.root / self.name).exists())

    def test_bad_payload(self):
        self.assets[self.name] += b"modified"
        with self.assertRaisesRegex(ValueError, "checksum"):
            self.fetch()

    def test_cancelled(self):
        with self.assertRaises(updater.Cancelled):
            self.fetch(lambda: True)

    def test_interrupted(self):
        with patch("updater.build_opener") as opener:
            opener.return_value.open.side_effect = TimeoutError()
            with self.assertRaises(TimeoutError):
                updater.fetch(self.tag, self.name, self.root, lambda: False, Mock())

    @unittest.skipIf(sys.platform == "win32", "POSIX helper")
    def test_rollback_copy(self):
        active = self.root / "old version.AppImage"
        active.write_bytes(b"old")
        staged = updater.stage_linux(self.fetch(), active)
        subprocess.run(["/bin/sh", "-c", updater.REPLACE, "test", "99999999", active, staged], check=True)
        self.assertEqual(active.read_bytes(), self.payload)
        self.assertEqual(Path(str(active) + ".previous").read_bytes(), b"old")

    def test_release_signer_round_trip(self):
        import sign_manifest
        for system, arch in releases.TARGETS:
            name = releases.asset_name("v" + releases.VERSION, system, arch)
            (self.root / name).write_bytes(self.payload)
        sign_manifest.sign(self.root, self.key, updater.KEY.read_bytes())
        expected = updater.verify(updater.KEY.read_bytes(), (self.root / "SHA256SUMS").read_bytes(),
                                  (self.root / "SHA256SUMS.sig").read_bytes(), name)
        self.assertEqual(expected, hashlib.sha256(self.payload).hexdigest())

    def test_mac_architectures(self):
        data = {"tag_name": self.tag, "assets": [{"name": n} for n in self.assets]}
        self.assertEqual(self.name, "SWUP-Unpacker-v9.0.0-macos-arm64.dmg")
        with patch("platform.machine", return_value="x86_64"):
            self.assertIsNone(updater.available(data))
            intel = "SWUP-Unpacker-v9.0.0-macos-x86_64.dmg"
            data["assets"].append({"name": intel})
            self.assertEqual(updater.available(data), intel)
        self.assertEqual(updater.available(data), self.name)
