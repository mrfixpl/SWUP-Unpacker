"""Public release metadata only. Never send local file information."""
import re

VERSION = "0.3.0"
REPOSITORY = "mrfixpl/SWUP-Unpacker"
HOME = f"https://github.com/{REPOSITORY}"
LATEST = f"https://api.github.com/repos/{REPOSITORY}/releases/latest"


def newer_release(data, installed=VERSION):
    if not isinstance(data, dict) or data.get("draft") or data.get("prerelease"):
        raise ValueError("No stable release available.")
    tag = data.get("tag_name")
    if not isinstance(tag, str) or not re.fullmatch(r"v\d+\.\d+\.\d+", tag, re.ASCII):
        raise ValueError("No valid stable version found.")
    if tuple(map(int, tag[1:].split("."))) > tuple(map(int, installed.split("."))):
        return tag
    return None


def asset_name(tag, system, machine):
    arch = machine.lower()
    if system == "Darwin" and arch in ("arm64", "x86_64"):
        suffix = f"macos-{arch}.dmg"
    elif arch in ("amd64", "x86_64") and system in ("Windows", "Linux"):
        suffix = {"Windows": "windows-x64.exe", "Linux": "linux-x86_64.AppImage"}[system]
    else:
        return None
    return f"SWUP-Unpacker-{tag}-{suffix}"


TARGETS = (("Windows", "x86_64"), ("Darwin", "x86_64"), ("Darwin", "arm64"), ("Linux", "x86_64"))
