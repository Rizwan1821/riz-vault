import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

from localapp import database
from run import Vault


class VaultLifecycleTests(unittest.TestCase):
    def test_wrong_key_and_expired_shares(self):
        with tempfile.TemporaryDirectory() as t:
            folder = Path(t) / "vault"
            folder.mkdir()
            pw = Path(t) / "test-key"
            pw.write_text("locally generated test phrase")
            options = SimpleNamespace(demo=False, key_file=pw)
            vault = Vault(folder, options)
            with database(vault.path) as db:
                identity = vault.add(db, "example.txt", b"Education certificate")["id"]
            result = vault.action(
                "owner", "share", {"id": identity, "excerpt": "Education certificate"}
            )
            with database(vault.path) as db:
                db.execute("UPDATE shares SET expires='2001-01-01'")
            with self.assertRaises(ValueError):
                vault.action("reader", "redeem", {"code": result["code"]})
            pw.write_text("a different synthetic passphrase")
            with self.assertRaises(ValueError):
                Vault(folder, options)
