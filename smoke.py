"""Packaged smoke test, including a synthetic LZO1Z-compressed ImageFS."""
import base64
import json
from pathlib import Path
import struct
import tempfile

import engine


def run():
    data = base64.b64decode(
        "HmltYWdlZnMEvwAAALxADVxcICcAATJADQFe7YEsAFxhnQNADAABcHJvYy9ib290L2V4YW1w"
        "bGUALEBVAkAO/6EsAMQAAQUACgBsaW5rAC9kZXYvc2htZW1AV2FiYxEAAA==")
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "sample.img"
        path.write_bytes(struct.pack("<4sII", b"LZOZ", 4096, len(data)).ljust(2048, b"\0") + data)
        dest = Path(tmp) / "out"
        result = engine.extract(path, dest)
        entries = json.loads((dest / "manifest.json").read_text())["entries"]
        if (result != ("LZOZ/IFS", 1) or entries[-1]["target"] != "/dev/shmem"
                or (dest / "files/proc/boot/example").read_bytes() != b"abc"):
            raise RuntimeError("Bundled extraction self-test failed")
