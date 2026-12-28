"""Authenticated downloads. Only the embedded public key is trusted."""
import hashlib
import os
from pathlib import Path
import platform
import re
import sys
import tempfile
import ssl
import certifi
from urllib.request import build_opener, HTTPRedirectHandler, HTTPSHandler

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

import releases

KEY = Path(getattr(sys, "_MEIPASS", Path(__file__).parent)) / "update-key.pub"
MANIFEST = "SHA256SUMS"


class Cancelled(Exception):
    pass


class SecureRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if not newurl.startswith("https://"):
            raise ValueError("Insecure download redirect")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def available(data):
    tag = releases.newer_release(data)
    if not tag or not KEY.is_file():
        return None
    name = releases.asset_name(tag, platform.system(), platform.machine())
    assets = data.get("assets")
    if name and isinstance(assets, list):
        names = {a["name"] for a in assets if isinstance(a, dict) and isinstance(a.get("name"), str)}
        if {name, MANIFEST, MANIFEST + ".sig"} <= names:
            return name
    return None


def verify(key, manifest, signature, name):
    Ed25519PublicKey.from_public_bytes(key).verify(signature, manifest)
    hashes = [line[:64] for line in manifest.decode("ascii").splitlines()
              if re.fullmatch(r"[a-f0-9]{64}  " + re.escape(name), line)]
    if len(hashes) != 1:
        raise ValueError("Missing or ambiguous signed checksum")
    return hashes[0]


def secure_opener():
    context = ssl.create_default_context(cafile=certifi.where())
    return build_opener(SecureRedirect(), HTTPSHandler(context=context))


def fetch(tag, name, directory, cancelled, progress):
    if not releases.newer_release({"tag_name": tag}) or name != releases.asset_name(
            tag, platform.system(), platform.machine()):
        raise ValueError("Unexpected update target")
    base = f"{releases.HOME}/releases/download/{tag}/"
    opener = secure_opener()

    def check():
        if cancelled():
            raise Cancelled()

    def small(filename):
        check()
        with opener.open(base + filename, timeout=15) as response:
            return response.read(65536)

    expected = verify(KEY.read_bytes(), small(MANIFEST), small(MANIFEST + ".sig"), name)
    check()
    path = directory / name
    digest = hashlib.sha256()
    done = 0
    with opener.open(base + name, timeout=15) as response, path.open("xb") as output:
        total = int(response.headers.get("Content-Length", 0))
        while chunk := response.read(256 * 1024):
            check()
            done += len(chunk)
            if done > 1024 ** 3:
                raise ValueError("Update exceeds 1 GiB")
            output.write(chunk)
            digest.update(chunk)
            progress(done, total)
    check()
    if not done or digest.hexdigest() != expected:
        raise ValueError("Package checksum mismatch")
    return path


def stage_linux(package, current):
    """Prepare a verified copy on the same filesystem for atomic replacement."""
    import shutil
    with tempfile.NamedTemporaryFile(dir=current.parent, delete=False) as out:
        staged = Path(out.name)
        try:
            with package.open("rb") as src:
                shutil.copyfileobj(src, out)
            os.fchmod(out.fileno(), 0o755)
            out.flush()
            os.fsync(out.fileno())
        except Exception:
            staged.unlink(missing_ok=True)
            raise
    return staged


# Positional arguments avoid interpreting application paths as shell input.
REPLACE = """
set -eu
while kill -0 "$1" 2>/dev/null; do sleep 1; done
ln -f -- "$2" "$2.previous"
mv -f -- "$3" "$2"
"""
