"""Sign final packages with a protected Ed25519 PEM key supplied on stdin."""
import hashlib
from pathlib import Path
import sys

from cryptography.hazmat.primitives.serialization import load_pem_private_key
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

import releases


def sign(directory, key, public):
    if not isinstance(key, Ed25519PrivateKey) or key.public_key().public_bytes_raw() != public:
        raise ValueError("Signing key does not match the embedded update key")
    lines = []
    for system, arch in releases.TARGETS:
        name = releases.asset_name("v" + releases.VERSION, system, arch)
        with (directory / name).open("rb") as stream:
            digest = hashlib.file_digest(stream, "sha256").hexdigest()
        lines.append(f"{digest}  {name}\n")
    manifest = "".join(lines).encode("ascii")
    (directory / "SHA256SUMS").write_bytes(manifest)
    (directory / "SHA256SUMS.sig").write_bytes(key.sign(manifest))


if __name__ == "__main__":
    sign(Path("dist"), load_pem_private_key(sys.stdin.buffer.read(), password=None),
         Path("update-key.pub").read_bytes())
