#!/usr/bin/env python3
"""Read MHI2 MMX2 firmware offline. See README.md for formats and references."""
import ctypes
import ctypes.util
import hashlib
import json
import mmap
from pathlib import Path
import stat
import struct
import sys
import zlib


def check(ok, message):
    if not ok:
        raise ValueError(message)


def take(data, offset, length):
    check(0 <= offset <= offset + length <= len(data), f"Invalid range {offset}+{length}")
    return data[offset:offset + length]


def u32(data, offset):
    return struct.unpack_from("<I", data, offset)[0]


def safe(name):
    check(name and not any(c in name for c in "\\:\0") and
          all(p not in ("", ".", "..") for p in name.split("/")), f"Unsafe path {name!r}")
    if sys.platform == "win32":
        for part in name.split("/"):
            check(not Path(part).is_reserved() and not part.endswith((" ", ".")),
                  f"Unsupported Windows name {part!r}")
    return name


def component(raw):
    name = safe(raw.decode())
    check("/" not in name, "Invalid directory component")
    return name


def lzoz(data):
    block = u32(data, 4)
    check(0 < block <= 16 << 20, "Invalid LZOZ block size")
    native = Path(getattr(sys, "_MEIPASS", Path(__file__).parent))
    bundled = [str(native / name) for name in
               ("liblzo2.dylib", "liblzo2.so.2", "lzo2.dll", "liblzo2-2.dll")
               if (native / name).is_file() and hasattr(sys, "_MEIPASS")]
    libraries = bundled if hasattr(sys, "_MEIPASS") else (ctypes.util.find_library("lzo2"), "/opt/homebrew/lib/liblzo2.dylib",
                "/usr/local/lib/liblzo2.dylib", "liblzo2.so.2")
    for lib in libraries:
        if lib:
            try:
                decode = ctypes.CDLL(lib).lzo1z_decompress_safe
                break
            except (OSError, AttributeError):
                continue
    else:
        raise ValueError("Install liblzo2 (brew install lzo on macOS)")
    size = ctypes.c_size_t
    decode.argtypes = [ctypes.c_char_p, size, ctypes.c_void_p,
                       ctypes.POINTER(size), ctypes.c_void_p]
    buf = ctypes.create_string_buffer(block)
    output = bytearray()
    cursor = 2048
    for (length,) in struct.iter_unpack("<I", take(data, 8, 2040)):
        if not length:
            break
        n = size(block)
        code = decode(take(data, cursor, length), length, buf, ctypes.byref(n), None)
        check(code == 0 and n.value, f"LZO1Z error {code} at {cursor}")
        check(len(output) + n.value <= 512 << 20, "Oversized IFS")
        output.extend(buf[:n.value])
        cursor += (length + 511) & ~511
    return output


def imagefs(raw):
    # Startup code also contains the string 'imagefs'. Validate the header.
    base = raw.find(b"imagefs")
    while 0 <= base <= len(raw) - 20:
        total, end, pos = struct.unpack_from("<III", raw, base + 8)
        if 20 <= pos < end <= total <= len(raw) - base:
            break
        base = raw.find(b"imagefs", base + 1)
    else:
        raise ValueError("No valid ImageFS header")
    while pos < end:
        length = struct.unpack_from("<H", raw, base + pos)[0]
        if not length:
            return
        check(24 < length <= end - pos, "Bad IFS record")
        record = raw[base + pos:base + pos + length]
        pos += length
        mode = u32(record, 8)
        content = b""
        if stat.S_ISREG(mode):
            start, count = struct.unpack_from("<II", record, 24)
            check(start + count <= total, "IFS payload outside image")
            content = take(raw, base + start, count)
            field = record[32:]
        elif stat.S_ISLNK(mode):
            offset, count = struct.unpack_from("<HH", record, 24)
            field = record[28:]
            content = take(field, offset, count)
        else:
            field = record[24:]
        check(b"\0" in field, "Unterminated IFS name")
        name = field.split(b"\0", 1)[0].decode()
        if name or not stat.S_ISDIR(mode):
            yield safe(name), mode, content


def qnx6(data):
    sb = take(data, 8192, 512)
    bs, inodes, _, blocks = struct.unpack_from("<4I", sb, 48)
    check(bs in (512, 1024, 2048, 4096) and 12288 + blocks * bs <= len(data),
          "Invalid QNX6 geometry")
    fanout = bs // 4

    def block(number):
        if number == 0xffffffff:
            return bytes(bs)
        check(number < blocks, "Invalid QNX6 block")
        return take(data, 12288 + number * bs, bs)

    def tree(node, offset):
        length = struct.unpack_from("<Q", node)[0]
        depth = node[offset + 64]
        check(depth <= 4 and length <= min(len(data), 16 * bs * fanout ** depth),
              "Invalid QNX6 tree size")

        def visit(pointers, level, remaining):
            for (index,) in struct.iter_unpack("<I", pointers):
                if not remaining:
                    break
                size = min(remaining, bs * fanout ** level)
                if index == 0xffffffff:
                    yield bytes(size)
                elif level:
                    yield from visit(block(index), level - 1, size)
                else:
                    yield block(index)[:size]
                remaining -= size

        return b"".join(visit(node[offset:offset + 64], depth, length))

    table = tree(sb[72:152], 8)
    names = tree(sb[232:312], 8)
    seen = set()

    def walk(number, path):
        check(1 <= number <= inodes, "Invalid inode")
        node = take(table, (number - 1) * 128, 128)
        mode = struct.unpack_from("<H", node, 32)[0]
        content = tree(node, 36)
        if path:
            yield path, mode, content if not stat.S_ISDIR(mode) else b""
        if stat.S_ISDIR(mode):
            check(number not in seen, "Repeated directory")
            seen.add(number)
            for child, n, field in struct.iter_unpack("<IB27s", content):
                if child in (0, 0xffffffff):
                    continue
                if n == 255:
                    slot = take(names, u32(field, 3) * bs, bs)
                    field = slot[2:]
                    n = struct.unpack_from("<H", slot)[0]
                name = take(field, 0, n)
                if name not in (b".", b".."):
                    yield from walk(child, (path + "/" if path else "") + component(name))

    yield from walk(1, "")


def f3s(data):
    # Factory F3S v3 images. Unit numbers start at 1, extent indices at 0.
    unit = 1 << data[4]
    sig = data.find(b"QSSL_F3S", 0, 512)
    stride = 1 << data[sig + 14]
    check(unit == 131072 and stride in (4, 64) and len(data) % unit == 0,
          "Unsupported F3S geometry")
    seen = set()
    null = (65535, 65535)

    def extent(key, kind):
        number, index = key
        check(key not in seen and 1 <= number <= len(data) // unit and
              index < unit // 32, f"Bad F3S reference {key}")
        seen.add(key)
        address = number * unit - (index + 1) * 32
        flags, off, size, a, b = struct.unpack_from("<I16x4H", data, address)
        start = (number - 1) * unit + off * stride
        check(flags >> 8 == kind and start + size <= address, f"Invalid extent {key}")
        return data[start:start + size], (a, b)

    def siblings(key, parent):
        while key != null:
            item, key = extent(key, 0xfe)
            if not item:
                continue
            child = struct.unpack_from("<HH", item, 4)
            n = item[3]
            mode = struct.unpack_from("<H", item, 8 + ((n + 3) & ~3) + 2)[0]
            if parent is None:
                check(stat.S_ISDIR(mode), "Missing F3S root")
                path = ""
            else:
                path = parent + component(take(item, 8, n - 1))
            if stat.S_ISDIR(mode):
                if path:
                    yield path, mode, b""
                yield from siblings(child, path + "/" if path else "")
            else:
                parts = []
                while child != null:
                    chunk, child = extent(child, 0xff)
                    parts.append(chunk)
                yield path, mode, b"".join(parts)

    yield from siblings(struct.unpack_from("<HH", data, sig + 16), None)


def identify(data, filename):
    if data[:4] == b"LZOZ":
        return "LZOZ/IFS"
    if data[:8] == b"A\xffD\xffO\xffD\xff":
        return "ADOD/IFS"
    if data[:7] == b"imagefs":
        return "IFS"
    if data[8192:8196] == b'\x22\x11\x19\x68':
        return "QNX6"
    if data.find(b"QSSL_F3S", 0, 512) >= 0:
        return "F3S"
    if filename in ("qb_primary.img", "qb_recovery.img") and data[:4] == b"\x0f\x83\0\0":
        return "Quickboot"
    raise ValueError(f"Unknown image format for {filename}")


def unpack(data, filename, dest, keep=False, progress=None):
    fmt = identify(data, filename)
    dest.mkdir(mode=0o700, parents=True)
    if fmt == "QNX6":
        entries = qnx6(data)
    elif fmt == "F3S":
        entries = f3s(data)
    elif fmt == "Quickboot":
        entries = [(filename, stat.S_IFREG | 0o644, data[:])]
    else:
        raw = data
        if fmt == "LZOZ/IFS":
            raw = lzoz(data)
        elif fmt == "ADOD/IFS":
            decoder = zlib.decompressobj()
            raw = decoder.decompress(data[2048:], 512 << 20)
            check(decoder.eof, "Incomplete or oversized zlib stream")
        if keep:
            (dest / "decoded.ifs").write_bytes(raw)
        entries = imagefs(raw)
    rows = []
    count = 0
    for name, mode, content in entries:
        target = dest / "files" / safe(name)
        row = dict(path=name, mode=oct(mode))
        if stat.S_ISDIR(mode):
            target.mkdir(parents=True, exist_ok=True)
            row.update(type="directory")
        elif stat.S_ISLNK(mode):
            row.update(type="symlink", target=content.rstrip(b"\0").decode())
        elif stat.S_ISREG(mode):
            target.parent.mkdir(parents=True, exist_ok=True)
            with target.open("xb") as stream:
                stream.write(content)
            row.update(type="file", size=len(content), sha256=hashlib.sha256(content).hexdigest())
            count += 1
            if progress:
                progress(count)
        else:
            row.update(type="special")
        rows.append(row)
    report = dict(image=filename, format=fmt, files=count, entries=rows)
    (dest / "manifest.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf8")
    return fmt, count


def inspect_image(path, filename=None):
    """Read only the header before prompting for an output location."""
    with path.open("rb") as stream:
        return identify(stream.read(8704), filename or path.name)


def extract(path, dest, keep=False, progress=None, filename=None):
    """Extract to a new directory. Report the cumulative regular file count."""
    with path.open("rb") as stream, mmap.mmap(stream.fileno(), 0, access=mmap.ACCESS_READ) as data:
        return unpack(data, filename or path.name, dest, keep, progress)
