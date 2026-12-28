import hashlib
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import sys
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from layers import Scene
from repo_ui import Checkout
from source_art import blob
from media_io import sha256
from telegram_media import cached_or_collect


class ArchiveTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)

    def test_archive_checks_text_and_binary_blobs(self):
        content = b"test"
        pin = dict(
            repository="https://example.org/app",
            revision="1234567abcdef",
            files={"a": hashlib.sha1(b"blob 4\0" + content).hexdigest()},
        )
        with patch("repo_ui.json.loads", return_value=pin):
            repo = Checkout(self.root, pin["repository"], "1234567")
            with self.assertRaises(ValueError):
                Checkout(self.root, pin["repository"], "1234568")
        (self.root / "a").write_bytes(content)
        self.assertEqual(repo.read("a"), "test")
        self.assertEqual(blob(repo, "a"), content)
        (self.root / "a").write_bytes(b"fake")
        with self.assertRaises(ValueError):
            blob(repo, "a")
        with self.assertRaises(ValueError):
            blob(repo, "../a")

    def test_exact_cache_offline(self):
        record = {"url": "https://t.me/nft/Sample-7"}
        for k, ext in [("model", ".tgs"), ("pattern", ".png")]:
            p = self.root / ("Sample-7" + ext)
            p.write_bytes(b"asset")
            record[k] = p.name
            record[k + "_sha256"] = sha256(p)
        (self.root / "Sample-7.json").write_text(json.dumps(record))
        out = self.root / "out"
        out.mkdir()
        with patch("telegram_media.get", side_effect=AssertionError):
            self.assertEqual(cached_or_collect("Sample-7", out, self.root), record)
            (self.root / "Sample-7.tgs").write_bytes(b"changed")
            with self.assertRaises(ValueError):
                cached_or_collect("Sample-7", out, self.root)

    def test_static_or_retimed_substitutes_fail(self):
        names = ["red.png", "blue.png"]
        for n in names:
            Image.new("RGB", (20, 40), n[:-4]).save(self.root / n)
        (self.root / "motion.json").write_text(
            json.dumps(dict(identity="watch", every=1, frame_sha256=[sha256(self.root / n) for n in names]))
        )
        layer = dict(
            motion="motion.json", collectible="watch", sequence=names, keys=[[0, 0, 0, 20, 40, 1, 0]]
        )
        plan = dict(viewport=[20, 40], scale=1, frames=4, layers=[layer])
        Scene(plan, self.root)
        for override in [
            dict(every=2),
            dict(sequence=names[::-1]),
            dict(sequence=names[:1] * 2),
            dict(collectible="other"),
        ]:
            with self.assertRaisesRegex(ValueError, "TGS layer"):
                Scene(dict(plan, layers=[dict(layer, **override)]), self.root)
