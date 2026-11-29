import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

from localapp import database
from run import Vault


class VaultTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.folder = Path(temp.name)
        self.v = Vault(self.folder, SimpleNamespace(demo=True))
        self.doc = self.v.action("owner", "state", {"query": "certificate"})["docs"][0][
            "id"
        ]

    def test_duplicate_and_ciphertext(self):
        with database(self.v.path) as db:
            first = self.v.add(db, "note.txt", b"semester private-marker")
            self.assertTrue(
                self.v.add(db, "again.txt", b"semester private-marker")["duplicate"]
            )
        self.assertNotIn(b"private-marker", self.v.path.read_bytes())
        self.assertEqual(
            self.v.action("owner", "detail", {"id": first["id"]})["category"],
            "Education",
        )

    def test_cited_lines_and_scoped_share(self):
        question = self.v.action(
            "owner", "ask", {"id": self.doc, "question": "semester"}
        )
        self.assertEqual(question["lines"][0]["line"], 2)
        preview = self.v.action("owner", "preview", {"id": self.doc})["text"]
        self.assertIn("[redacted]", preview)
        token = self.v.action("owner", "share", {"id": self.doc, "excerpt": preview})[
            "code"
        ]
        self.assertEqual(
            self.v.action("reader", "redeem", {"code": token})["excerpt"], preview
        )
        with self.assertRaises(PermissionError):
            self.v.action("reader", "original", {"id": self.doc})
        self.v.action("owner", "revoke", {"id": self.doc})
        with self.assertRaises(ValueError):
            self.v.action("reader", "redeem", {"code": token})

    def test_expiry_and_delete_confirmation(self):
        self.assertEqual(
            len(self.v.action("owner", "state", {"query": "expiring soon"})["docs"]), 1
        )
        with self.assertRaises(ValueError):
            self.v.action("owner", "delete", {"id": self.doc, "confirm": "no"})
