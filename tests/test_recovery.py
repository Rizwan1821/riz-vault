import base64
import concurrent.futures
from pathlib import Path
import secrets
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from cryptography.exceptions import InvalidTag
from localapp import database
from recovery import copy_vault, transfer, PERSONAL
from run import Vault


class Recovery(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.source = self.root / "source"
        self.source.mkdir()
        (self.source / "mode.txt").write_text(PERSONAL)
        self.pw, self.new = secrets.token_urlsafe(24), secrets.token_urlsafe(24)
        self.v = Vault(self.source, SimpleNamespace(demo=False), passphrase=self.pw)
        with database(self.v.path) as db:
            self.key = self.v.add(db, "note.txt", b"private test certificate")["id"]
        self.token = self.v.action("owner", "share", {"id":self.key, "excerpt":"certificate"})["code"]
        self.backup = self.root / "backup"

    def test_restore_and_omission(self):
        self.assertEqual(copy_vault("backup", self.source, self.backup, self.pw, self.new), 1)
        self.assertNotIn(b"private test certificate", (self.backup / "vault.sqlite").read_bytes())
        self.assertEqual(transfer(self.backup, self.new, backup=True), 1)
        self.assertRaises(InvalidTag, transfer, self.backup, self.pw, backup=True)
        dest = self.root / "restored"
        copy_vault("restore", self.backup, dest, self.new, self.pw)
        restored = Vault(dest, SimpleNamespace(demo=False), passphrase=self.pw)
        self.assertRaises(ValueError, restored.action, "reader", "redeem", {"code":self.token})
        original = restored.action("owner", "original", {"id": self.key})
        self.assertEqual(base64.b64decode(original["file"]), b"private test certificate")
        with database(self.backup / "vault.sqlite") as db:
            db.execute("DELETE FROM docs")
        self.assertRaises(ValueError, transfer, self.backup, self.new, backup=True)

    def test_rotation_and_interruption(self):
        before = self.v.path.read_bytes()
        self.assertRaises(ValueError, copy_vault, "rotate", self.source, self.backup, self.pw, self.pw)
        with patch.object(Path, "replace", side_effect=OSError("fixture interruption")):
            self.assertRaises(OSError, copy_vault, "rotate", self.source, self.backup, self.pw, self.new)
        self.assertFalse(self.backup.exists())
        self.assertFalse(list(self.root.glob(".vault-stage-*")))
        copy_vault("rotate", self.source, self.backup, self.pw, self.new)
        self.assertRaises(ValueError, copy_vault, "rotate", self.source, self.backup, self.pw, self.new)
        self.assertRaises(InvalidTag, transfer, self.backup, self.pw, backup=False)
        self.assertEqual(transfer(self.backup, self.new, backup=False), 1)
        self.assertEqual(self.v.path.read_bytes(), before)

    def test_expiry_and_parent_cannot_be_changed_in_plaintext(self):
        with database(self.v.path) as db:
            second = self.v.add(db, "other.txt", b"second")["id"]
            db.execute("UPDATE shares SET doc=?", (second,))
        self.assertRaises(ValueError, self.v.action, "reader", "redeem", {"code":self.token})
        with database(self.v.path) as db:
            db.execute("UPDATE shares SET doc=?, expires='2999-01-01'", (self.key,))
        self.assertRaises(ValueError, self.v.action, "reader", "redeem", {"code":self.token})

    def test_concurrent_duplicate_import(self):
        body = dict(name="new.txt", file=base64.b64encode(b"duplicate").decode())
        with concurrent.futures.ThreadPoolExecutor(4) as pool:
            results = list(pool.map(lambda _: self.v.action("owner", "import", body), range(4)))
        self.assertEqual(len({r["id"] for r in results}), 1)
        self.assertEqual(sum(bool(r.get("duplicate")) for r in results), 3)

    def test_cli_and_key_file_boundaries(self):
        import contextlib
        import io
        import sys
        import recovery
        from run import key_file
        key = self.source / "wrong-location"
        key.write_text(self.pw)
        self.assertRaises(ValueError, key_file, key, self.source)
        key.unlink()
        args = ["recovery.py", "backup", str(self.source), str(self.backup)]
        with patch.object(sys, "argv", args), patch("getpass.getpass", side_effect=[self.pw, self.new, self.new]), contextlib.redirect_stdout(io.StringIO()) as log:
            recovery.main()
            self.assertIn("Verified 1 documents", log.getvalue())
            self.assertNotIn(self.pw, log.getvalue())
        with patch.object(sys, "argv", ["recovery.py", "verify", str(self.backup)]), patch("getpass.getpass", return_value=self.new), contextlib.redirect_stdout(io.StringIO()):
            recovery.main()
        (self.backup / "manifest.bin").write_bytes(b"x")
        self.assertRaises(ValueError, transfer, self.backup, self.new, backup=True)

    def test_transcripts_and_invalid_images(self):
        from run import extract
        self.assertEqual(extract("memo.txt", "తెలుగు\nहिन्दी".encode())[0].splitlines(), ["తెలుగు", "हिन्दी"])
        self.assertRaises(ValueError, extract, "large.png", b"\x89PNG\r\n\x1a\n" + b"\xff" * 16)
        self.assertRaises(ValueError, extract, "wrong.pdf", b"wrong")
        with patch("shutil.which", return_value=None):
            self.assertEqual(extract("doc.pdf", b"%PDF-1.7")[0], "")
