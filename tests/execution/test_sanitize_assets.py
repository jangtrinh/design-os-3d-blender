#!/usr/bin/env python3
"""Tests for scripts/sanitize-delivery-assets.py."""

import contextlib
import importlib.util
import io
import json
import shutil
import tempfile
import unittest
from pathlib import Path
from PIL import Image, ImageCms

ROOT = Path(__file__).resolve().parent.parent.parent
SCRIPT_PATH = ROOT / "scripts" / "sanitize-delivery-assets.py"

spec = importlib.util.spec_from_file_location("sanitize_delivery_assets", SCRIPT_PATH)
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)


class TestSanitizeDeliveryAssets(unittest.TestCase):
    def setUp(self):
        self.test_dir = Path(tempfile.mkdtemp(prefix="test_sanitize_"))

    def tearDown(self):
        shutil.rmtree(self.test_dir, ignore_errors=True)

    def test_png_text_chunk_is_stripped(self):
        # Create minimal PNG
        img_path = self.test_dir / "test.png"
        img = Image.new("RGBA", (10, 10), (255, 0, 0, 255))
        img.save(img_path)
        raw = img_path.read_bytes()

        # Inject fake tEXt chunk
        # Chunk format: 4 bytes length, 4 bytes type (tEXt), data, 4 bytes CRC
        text_data = b"Software\x00Blender 5.2.0"
        import binascii
        crc = binascii.crc32(b"tEXt" + text_data) & 0xffffffff
        chunk = len(text_data).to_bytes(4, "big") + b"tEXt" + text_data + crc.to_bytes(4, "big")
        
        # Insert after signature (8 bytes)
        injected = raw[:8] + chunk + raw[8:]
        img_path.write_bytes(injected)

        # Check mode detects it
        self.assertTrue(mod.strip_image_file_metadata(img_path, write=False))

        # Write mode strips it
        self.assertTrue(mod.strip_image_file_metadata(img_path, write=True))
        self.assertFalse(mod.strip_image_file_metadata(img_path, write=False))

        # Verify image is still readable
        with Image.open(img_path) as reloaded:
            self.assertEqual(reloaded.size, (10, 10))

    def test_sanitize_json_paths(self):
        json_path = self.test_dir / "report.json"
        data = {
            "scene": "/Users/someone/Products/design-os-3d-blender/builds/test/test.blend",
            "other_build": "/Users/someone/work/builds/test/parts/foo.stl",
            "sha256": "abcdef1234567890",
        }
        json_path.write_text(json.dumps(data, indent=2))

        # Check mode
        dirty = mod.sanitize_json_paths(json_path, repo_root=Path("/Users/someone/Products/design-os-3d-blender"), write=False)
        self.assertTrue(dirty)

        # Write mode
        mod.sanitize_json_paths(json_path, repo_root=Path("/Users/someone/Products/design-os-3d-blender"), write=True)
        sanitized = json.loads(json_path.read_text())
        self.assertEqual(sanitized["scene"], "builds/test/test.blend")
        self.assertEqual(sanitized["other_build"], "builds/test/parts/foo.stl")
        self.assertEqual(sanitized["sha256"], "abcdef1234567890")

    def run_cli(self, mode):
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            code = mod.main(["--dir", str(self.test_dir), "--repo-root", "/Users/someone/work/demo-repo", mode])
        return code, out.getvalue()

    def save_image(self, name, orientation=None, **options):
        exif = Image.Exif()
        exif[0x0131] = "Blender 5.2.0"
        if orientation:
            exif[0x0112] = orientation
        path = self.test_dir / name
        img = Image.effect_noise((96, 64), 80).convert("RGB")
        img.save(path, exif=exif, **options)
        return path

    def pixels(self, path):
        with Image.open(path) as img:
            return img.convert("RGB").tobytes()

    def test_metadata_is_removed_without_touching_a_pixel(self):
        icc = ImageCms.ImageCmsProfile(ImageCms.createProfile("sRGB")).tobytes()
        xmp = b"<x:xmpmeta xmlns:x='adobe:ns:meta/'/>"
        for name, options in (
            ("baseline.jpg", {"quality": 80, "comment": b"made by someone", "icc_profile": icc}),
            ("progressive.jpeg", {"quality": 80, "progressive": True, "xmp": xmp}),
            ("lossless.webp", {"lossless": True, "xmp": xmp, "icc_profile": icc}),
            ("lossy.webp", {"quality": 60}),
            ("render.png", {"icc_profile": icc}),
        ):
            with self.subTest(name=name):
                path = self.save_image(name, **options)
                before, size = self.pixels(path), path.stat().st_size
                self.assertTrue(mod.strip_image_file_metadata(path, write=True))
                self.assertEqual(self.pixels(path), before)
                self.assertLess(path.stat().st_size, size)
                self.assertFalse(mod.strip_image_file_metadata(path))
                with Image.open(path) as img:
                    self.assertFalse(set(img.info) & {"exif", "xmp", "comment"}, img.info.keys())
                    self.assertEqual(img.info.get("icc_profile"), options.get("icc_profile"))

    def test_clean_image_is_left_alone(self):
        path = self.test_dir / "clean.jpg"
        Image.new("RGB", (32, 32), (9, 90, 200)).save(path)
        before = path.read_bytes()
        self.assertEqual(self.run_cli("--write")[0], 0)
        self.assertEqual(path.read_bytes(), before)

    def test_rotated_photo_is_reported_instead_of_losing_its_rotation(self):
        for name in ("photo.jpg", "photo.png", "photo.webp"):
            with self.subTest(name=name):
                path = self.save_image(name, orientation=6)
                before = path.read_bytes()
                code, out = self.run_cli("--write")
                self.assertEqual(code, 1, out)
                self.assertIn(name, out)
                self.assertEqual(path.read_bytes(), before)
                path.unlink()

    def test_file_that_is_not_an_image_is_not_called_clean(self):
        for name, data in (("cut.jpg", b"\xff\xd8\xff\xe1\x40\x00Exif"), ("text.png", b"hello"), ("empty.webp", b"")):
            with self.subTest(name=name):
                path = self.test_dir / name
                path.write_bytes(data)
                for mode in ("--check", "--write"):
                    code, out = self.run_cli(mode)
                    self.assertEqual(code, 1, out)
                    self.assertIn(name, out)
                self.assertEqual(path.read_bytes(), data)
                path.unlink()

    def test_host_paths_outside_the_repo_are_reported_not_called_clean(self):
        for value in (
            "/Users/alice/Desktop/private.blend",
            "/home/alice/scene.blend",
            "file:///Users/alice/Desktop/private.blend",
            "C:\\Users\\alice\\scene.blend",
            {"/Users/alice/key.blend": 1},
            "blender -b /Users/alice/scene.blend --python x.py",
        ):
            with self.subTest(value=value):
                path = self.test_dir / "report.json"
                path.write_text(json.dumps({"scene": value}))
                before = path.read_bytes()
                for mode in ("--check", "--write"):
                    code, out = self.run_cli(mode)
                    self.assertEqual(code, 1, out)
                    self.assertIn("report.json", out)
                self.assertEqual(path.read_bytes(), before)

    def test_repo_paths_inside_longer_text_are_rewritten_in_place(self):
        root = "/Users/someone/work/demo-repo"
        path = self.test_dir / "report.json"
        path.write_text(json.dumps({
            "cmd": f"blender -b {root}/builds/a.blend --python {root}/scripts/x.py",
            "quoted": f"open '{root}/builds/a.blend' now",
            "spaced": "/Users/some one/My Work/demo-repo/builds/two words.blend",
            "root": root,
            "ratio": 1e-05,
            "note": "caf\u00e9",
        }, ensure_ascii=False, indent=4), encoding="utf-8")
        code, out = self.run_cli("--write")
        self.assertEqual(code, 0, out)
        text = path.read_text(encoding="utf-8")
        self.assertEqual(json.loads(text), {
            "cmd": "blender -b builds/a.blend --python scripts/x.py",
            "quoted": "open 'builds/a.blend' now",
            "spaced": "builds/two words.blend",
            "root": ".",
            "ratio": 1e-05,
            "note": "caf\u00e9",
        })
        self.assertIn('    "note": "caf\u00e9"', text)
        self.assertEqual(self.run_cli("--check")[0], 0)

    def test_text_that_only_looks_like_a_path_is_clean(self):
        path = self.test_dir / "report.json"
        path.write_text(json.dumps({"url": "https://example.com/home/page", "rel": "docs/home/index.md", "tilde": "~/work",
                                    "rule": "no developer paths (/Users/ or /home/)", "template": "/Users/<name>/x"}))
        code, out = self.run_cli("--check")
        self.assertEqual(code, 0, out)


if __name__ == "__main__":
    unittest.main()
