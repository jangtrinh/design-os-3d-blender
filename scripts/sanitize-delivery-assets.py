#!/usr/bin/env python3
"""Sanitize image metadata (PNG/JPEG/WebP) and relativize host paths in JSON delivery receipts.

    python3 scripts/sanitize-delivery-assets.py --dir builds/mochi-rb5320-companion --write
    python3 scripts/sanitize-delivery-assets.py --dir builds/watch-winder-capsule --check

Why this exists:
1. Blender automatically embeds `tEXtSoftware\\0Blender 5.2.0` and timestamp chunks into rendered PNGs.
   Downstream release gates (e.g. `S-13 image-pii` in design-os-robotics) fail when metadata chunks are present.
2. Production gates and audit manifests record absolute workstation paths (`/Users/jang/...`, `/home/...`).
   These leak developer machine environments and fail hygiene scans (`S-02 path hygiene`).
3. This tool cuts the metadata blocks (text, Exif, XMP, IPTC, comments) out of the file and copies every
   other byte, so the picture is never re-encoded. Colour profiles stay. In JSON files it rewrites paths
   under the repo to repo-relative paths and leaves every other character, hashes included, as it was.

What it cannot fix it names, leaves untouched, and exits 1: a host path outside the repo, broken JSON, a
damaged image or one with more data behind the picture, and a photo whose Exif rotation would be lost
(rotate the pixels first).

Exit: 0 clean/sanitized, 1 dirty (under --check) or unresolvable, 2 bad arguments.
"""

import argparse
import json
import os
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"
STRIP_PNG_CHUNKS = {b"tEXt", b"zTXt", b"iTXt", b"eXIf", b"tIME", b"prNu"}
KEEP_WEBP_CHUNKS = {b"VP8X", b"ICCP", b"ANIM", b"ANMF", b"ALPH", b"VP8 ", b"VP8L"}
KEEP_JPEG_BLOCKS = (b"JFIF\0", b"Adobe", b"ICC_PROFILE\0")  # of the application blocks, only these affect the colours
JPEG_MARKER = re.compile(rb"\xff[^\x00\xd0-\xd7\xff]")  # not a stuffed zero, restart or fill byte

HOST_PATH = re.compile(r"(?<![\w.~-])/(?:Users|home)/[\w.]|[A-Za-z]:[\\/](?i:Users)[\\/]")
HOME = r"(?<![\w.~/-])/(?:Users|home)/"
PATH_CHAR = r"[^\s\"'`:,;|()<>\[\]{}]"
FOLDERS = rf"{HOME}(?:(?!/(?:Users|home)/|[=&?]){PATH_CHAR})*?/"  # never runs on into a second path
JSON_STRING = re.compile(r'"(?:[^"\\]|\\.)*"')


class Unresolvable(ValueError):
    """The file needs a person: this tool cannot clean it without losing something."""


def _exif_orientation(tiff: bytes) -> int:
    """Orientation tag of the first Exif directory, or 1 (upright)."""
    order = {b"II": "little", b"MM": "big"}.get(tiff[:2])
    if not order:
        return 1
    start = int.from_bytes(tiff[4:8], order)
    for i in range(int.from_bytes(tiff[start:start + 2], order)):
        entry = tiff[start + 2 + 12 * i:start + 14 + 12 * i]
        if int.from_bytes(entry[:2], order) == 0x0112:
            return int.from_bytes(entry[8:10], order)
    return 1


def _end_of_picture(data: bytes, end: int) -> None:
    """Refuse a second file behind the picture: phones store one there, with its own metadata."""
    if data[end:].strip(b"\0"):
        raise Unresolvable("data after the end of the picture")


def _strip_png(data: bytes):
    out, dropped, offset, has_picture = [PNG_SIGNATURE], [], len(PNG_SIGNATURE), False
    while offset < len(data):
        end = offset + 12 + int.from_bytes(data[offset:offset + 4], "big")
        kind = data[offset + 4:offset + 8]
        if end > len(data):
            break
        if kind in STRIP_PNG_CHUNKS:
            dropped.append(data[offset + 8:end - 4] if kind == b"eXIf" else b"")
        else:
            out.append(data[offset:end])
        offset = end
        has_picture |= kind == b"IDAT"
        if kind == b"IEND" and has_picture:
            _end_of_picture(data, end)
            return b"".join(out), dropped
    raise Unresolvable("damaged PNG")


def _strip_jpeg(data: bytes):
    out, dropped, offset, has_picture = [data[:2]], [], 2, False
    while offset + 2 <= len(data) and data[offset] == 0xFF:
        marker = data[offset + 1]
        if marker == 0xFF:  # fill byte
            offset += 1
            continue
        if marker == 0xD9 and has_picture:
            _end_of_picture(data, offset + 2)
            return b"".join(out) + data[offset:offset + 2], dropped
        size = int.from_bytes(data[offset + 2:offset + 4], "big")
        end = offset + 2 + size
        if size < 2 or end > len(data):
            break
        block = data[offset + 4:end]
        if marker == 0xDA:  # start of scan: the encoded picture runs up to the next marker
            following = JPEG_MARKER.search(data, end)
            if not following:
                break
            end, has_picture = following.start(), True
        if marker == 0xFE or 0xE0 <= marker <= 0xEF and not block.startswith(KEEP_JPEG_BLOCKS):
            dropped.append(block[6:] if block.startswith(b"Exif\0\0") else b"")
        else:
            out.append(data[offset:end])
        offset = end
    raise Unresolvable("damaged JPEG")


def _strip_webp(data: bytes):
    out, dropped, offset, has_picture = [], [], 12, False
    riff_end = 8 + int.from_bytes(data[4:8], "little")
    while offset < riff_end <= len(data):
        size = int.from_bytes(data[offset + 4:offset + 8], "little")
        end = offset + 8 + size
        kind = data[offset:offset + 4]
        if end > riff_end or kind == b"VP8X" and size < 10:
            raise Unresolvable("damaged WebP")
        padded_end = min(end + size % 2, riff_end)
        if kind in KEEP_WEBP_CHUNKS:
            out.append(data[offset:padded_end])
            has_picture |= kind in (b"VP8 ", b"VP8L", b"ANMF")
        else:
            dropped.append(data[offset + 8:end].removeprefix(b"Exif\0\0") if kind == b"EXIF" else b"")
        offset = padded_end
    if not has_picture:
        raise Unresolvable("damaged WebP")
    _end_of_picture(data, riff_end)
    if out[0].startswith(b"VP8X"):  # clear the "has Exif" and "has XMP" flags
        out[0] = out[0][:8] + bytes([out[0][8] & ~0x0C]) + out[0][9:]
    body = b"WEBP" + b"".join(out)
    return b"RIFF" + len(body).to_bytes(4, "little") + body, dropped


def strip_image_metadata_bytes(data: bytes):
    """Return (bytes without metadata, changed). The encoded picture is copied as it is."""
    if data.startswith(PNG_SIGNATURE):
        cleaned, dropped = _strip_png(data)
    elif data.startswith(b"\xff\xd8"):
        cleaned, dropped = _strip_jpeg(data)
    elif data.startswith(b"RIFF") and data[8:12] == b"WEBP":
        cleaned, dropped = _strip_webp(data)
    else:
        raise Unresolvable("not a PNG, JPEG or WebP file")
    if any(_exif_orientation(block) not in (0, 1) for block in dropped):
        raise Unresolvable("Exif rotation would be lost; rotate the pixels first")
    return (cleaned, True) if dropped else (data, False)


def strip_image_file_metadata(image_path: Path, write: bool = False) -> bool:
    """Check or strip metadata from a PNG, JPEG or WebP file."""
    cleaned, changed = strip_image_metadata_bytes(image_path.read_bytes())
    if changed and write:
        image_path.write_bytes(cleaned)
    return changed


def _relativize(text: str, repo_root: str) -> str:
    """Drop everything before the repo root, or before builds/, from each host path in text.

    Only repo_root itself may hold spaces: in any other path a space could also start the next argument.
    """
    name = os.path.basename(repo_root)
    other_checkout = FOLDERS + re.escape(name)
    for folder in (rf"(?<![\w.~/-]){re.escape(repo_root)}", other_checkout) if name else ():
        text = re.sub(rf"{folder}/+(?!/)(?={PATH_CHAR})", "", text)
        text = re.sub(rf"{folder}/*(?!{PATH_CHAR})", ".", text)
    return re.sub(rf"{FOLDERS}(?=builds/)", "", text)


def sanitize_json_paths(json_path: Path, repo_root: Path, write: bool = False) -> bool:
    """Relativize host paths in the strings of a JSON file; raise if one points outside the repo."""
    try:
        raw_text = json_path.read_bytes().decode("utf-8")
        json.loads(raw_text.removeprefix("\ufeff"), strict=False)
    except ValueError:
        raise Unresolvable("not valid UTF-8 JSON")

    root = os.path.abspath(repo_root)
    outside = []

    def clean(match):
        token = match.group(0)
        text = json.loads(token, strict=False)
        relative = _relativize(text, root)
        if HOST_PATH.search(relative):
            outside.append(relative)
        return token if relative == text else json.dumps(relative, ensure_ascii="\\u" in token)

    new_text = JSON_STRING.sub(clean, raw_text)
    if outside:
        raise Unresolvable(f"{len(outside)} host path(s) outside the repo, first: {outside[0][:120]}")
    if new_text != raw_text and write:
        json_path.write_bytes(new_text.encode("utf-8"))
    return new_text != raw_text


def audit_and_sanitize(target_dir: Path, repo_root: Path = ROOT, write: bool = False):
    """Walk target_dir and sanitize images and JSON reports."""
    stats = {
        "images_checked": 0,
        "images_dirty": 0,
        "json_checked": 0,
        "json_dirty": 0,
        "dirty_files": [],
        "unresolved": [],
    }

    skip_dir_names = {".git", "__pycache__", "frames", "runs", "archive-r01", "archive-r02", "mechanical"}

    for root, dirs, files in os.walk(target_dir):
        # Prune skipped directories
        dirs[:] = sorted(d for d in dirs if d not in skip_dir_names)

        for f in sorted(files):
            p = Path(root) / f
            ext = p.suffix.lower()
            if ext in (".png", ".webp", ".jpg", ".jpeg"):
                kind = "images"
            elif ext == ".json":
                kind = "json"
            else:
                continue
            stats[f"{kind}_checked"] += 1
            name = str(p.relative_to(repo_root) if p.is_relative_to(repo_root) else p)
            try:
                if kind == "images":
                    is_dirty = strip_image_file_metadata(p, write=write)
                else:
                    is_dirty = sanitize_json_paths(p, repo_root=repo_root, write=write)
            except (Unresolvable, OSError) as exc:
                stats["unresolved"].append(f"{name}: {exc}")
                continue
            if is_dirty:
                stats[f"{kind}_dirty"] += 1
                stats["dirty_files"].append(name)

    return stats


def _print_list(title, names):
    print(title)
    for name in names[:15]:
        print(f"  - {name}")
    if len(names) > 15:
        print(f"  ... and {len(names) - 15} more.")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--dir", required=True, type=Path, help="Target directory to audit or sanitize")
    parser.add_argument("--repo-root", type=Path, default=ROOT, help="Base repo root for relative paths")
    mode_group = parser.add_mutually_exclusive_group(required=True)
    mode_group.add_argument("--check", action="store_true", help="Check-only: exit 1 if unsanitized files found")
    mode_group.add_argument("--write", action="store_true", help="In-place rewrite and sanitize files")
    
    args = parser.parse_args(argv)

    if not args.dir.is_dir():
        sys.stderr.write(f"Error: Target directory '{args.dir}' does not exist\n")
        return 2

    stats = audit_and_sanitize(args.dir, repo_root=args.repo_root, write=args.write)

    unresolved = stats["unresolved"]
    if args.write:
        print(
            f"SANITIZED: {stats['images_dirty']} image(s) and {stats['json_dirty']} JSON file(s) "
            f"cleaned in {args.dir}."
        )
    elif stats["dirty_files"]:
        _print_list(f"DIRTY: Found {len(stats['dirty_files'])} unsanitized file(s) in {args.dir}:", stats["dirty_files"])
    elif not unresolved:
        print(f"CLEAN: All {stats['images_checked']} images and {stats['json_checked']} JSON files are sanitized.")
    if unresolved:
        _print_list(f"UNRESOLVED: {len(unresolved)} file(s) need a person:", unresolved)
    return 1 if unresolved or (args.check and stats["dirty_files"]) else 0


if __name__ == "__main__":
    sys.exit(main())
