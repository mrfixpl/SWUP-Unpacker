"""Package the supplied PNG renditions without resizing or re-encoding them."""
from pathlib import Path
import struct

CATALOG = Path(__file__).resolve().parent / "AppIcons/Assets.xcassets/AppIcon.appiconset"


def png(size):
    return CATALOG / f"{size}.png"


def windows_icon(output):
    # Vista and later support PNG frames in ICO. Width/height 0 denotes 256px.
    frames = [(size, png(size).read_bytes()) for size in (16, 32, 64, 128, 256)]
    offset = 6 + 16 * len(frames)
    with output.open("wb") as icon:
        icon.write(struct.pack("<HHH", 0, 1, len(frames)))
        for size, data in frames:
            icon.write(struct.pack("<BBBBHHII", size % 256, size % 256, 0, 0,
                                   1, 32, len(data), offset))
            offset += len(data)
        for _, data in frames:
            icon.write(data)


def mac_icon(output):
    # Modern ICNS image records hold PNG bytes. Retina records share the
    # corresponding larger rendition from the asset catalog.
    sizes = {b"icp4": 16, b"icp5": 32, b"icp6": 64, b"ic07": 128,
             b"ic08": 256, b"ic09": 512, b"ic10": 1024,
             b"ic11": 32, b"ic12": 64, b"ic13": 256, b"ic14": 512}
    records = bytearray()
    for kind, size in sizes.items():
        data = png(size).read_bytes()
        records.extend(struct.pack(">4sI", kind, len(data) + 8))
        records.extend(data)
    output.write_bytes(struct.pack(">4sI", b"icns", len(records) + 8) + records)
