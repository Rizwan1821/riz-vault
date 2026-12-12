"""Encrypted single-owner document library with scoped local sharing."""

import base64
import getpass
import hashlib
import json
import os
import re
import secrets
import shutil
import stat
import subprocess
import uuid
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from localapp import (
    choice,
    database,
    decode_file,
    iso_day,
    require,
    serve,
    text,
    timestamp,
)

CATEGORIES = {
    "Education": ("certificate", "semester", "marks", "university"),
    "Receipts": ("receipt", "invoice", "paid", "purchase"),
    "Agreements": ("agreement", "contract", "tenant", "lease"),
}
PII = (
    r"[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}",
    r"(?<!\d)(?:\+91[ -]?)?[6-9]\d{9}(?!\d)",
    r"(?<!\d)\d{4}[ -]?\d{4}[ -]?\d{4}(?!\d)",
    r"\b[A-Z]{5}\d{4}[A-Z]\b",
)


def redact(content):
    for pattern in PII:
        content = re.sub(pattern, "[redacted]", content, flags=re.I)
    return content


def classify(content):
    counts = {
        name: sum(content.lower().count(word) for word in words)
        for name, words in CATEGORIES.items()
    }
    return max(counts, key=counts.get) if any(counts.values()) else "Other"


def extract(name, raw):
    ext = Path(name).suffix.lower()
    if ext == ".txt":
        return raw.decode("utf-8-sig"), "UTF-8 text"
    if ext == ".pdf" and raw.startswith(b"%PDF-"):
        cmd = ["pdftotext", "-f", "1", "-l", "30", "-layout", "-", "-"]
    elif ext == ".png" and raw.startswith(b"\x89PNG\r\n\x1a\n") and len(raw) >= 24:
        width = int.from_bytes(raw[16:20], "big")
        height = int.from_bytes(raw[20:24], "big")
        if not (0 < width * height <= 8_000_000):
            raise ValueError("Image exceeds the decoded pixel limit.")
        cmd = ["tesseract", "stdin", "stdout", "-l", "eng"]
    else:
        raise ValueError("Use UTF-8 TXT, PDF or PNG.")
    if not shutil.which(cmd[0]):
        return "", f"Install {cmd[0]} or supply a transcript."
    try:
        proc = subprocess.run(cmd, input=raw, capture_output=True, timeout=15)
    except subprocess.TimeoutExpired:
        return "", "Extraction timed out. Supply a transcript."
    return (
        (proc.stdout[:400_000].decode("utf-8", "replace"), cmd[0])
        if proc.returncode == 0
        else ("", "Extraction unavailable. Supply a transcript.")
    )


def derive(password, salt):
    return hashlib.scrypt(
        password.encode(), salt=salt, n=2**17, r=8, p=1, maxmem=268435456, dklen=32
    )


def key_file(path, folder):
    if path.resolve().is_relative_to(folder.resolve()) or path.is_symlink() or not path.is_file():
        raise ValueError("Keep a regular private key outside the vault.")
    with os.fdopen(os.open(path, os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0)
                           | getattr(os, "O_NONBLOCK", 0)), "r") as stream:
        info = os.fstat(stream.fileno())
        if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1 or info.st_size > 65536:
            raise ValueError("Use a single regular key file up to 64 KiB.")
        password = stream.read(65537)
    if len(password) > 65536:
        raise ValueError("Oversized key file.")
    return password.rstrip("\r\n")


class Vault:
    roles = ("owner", "reader")

    def __init__(self, folder, args, *, passphrase=None):
        self.path = folder / "vault.sqlite"
        if self.path.is_symlink():
            raise ValueError("Use a regular database.")
        if passphrase is not None:
            if args.demo or len(passphrase) < 12:
                raise ValueError("Choose a personal passphrase of at least 12 characters.")
            password = passphrase
        elif args.demo:
            password = "Synthetic demonstration vault"
        else:
            password = (
                key_file(args.key_file, folder)
                if args.key_file
                else getpass.getpass("Vault passphrase: ")
            )
            if len(password) < 12:
                raise ValueError("Use a passphrase of at least 12 characters.")
            if (
                not self.path.exists()
                and not args.key_file
                and password != getpass.getpass("Repeat passphrase: ")
            ):
                raise ValueError("Passphrases differ.")
        with database(self.path) as db:
            db.executescript("""CREATE TABLE IF NOT EXISTS settings(id INTEGER PRIMARY KEY CHECK(id=1),salt BLOB,proof BLOB);
            CREATE TABLE IF NOT EXISTS docs(id TEXT PRIMARY KEY, payload BLOB NOT NULL);
            CREATE TABLE IF NOT EXISTS shares(token TEXT PRIMARY KEY,doc TEXT REFERENCES docs(id) ON DELETE CASCADE,expires TEXT, body BLOB);""")
            db.execute("BEGIN IMMEDIATE")
            row = db.execute("SELECT * FROM settings").fetchone()
            if not row and db.execute("SELECT 1 FROM docs LIMIT 1").fetchone():
                raise ValueError("Vault header missing. Use verified recovery.")
            salt = row["salt"] if row else os.urandom(16)
            self.cipher = AESGCM(derive(password, salt))
            if row:
                try:
                    if self.open("header", row["proof"]) != "vault/1":
                        raise ValueError("Invalid vault header.")
                except InvalidTag as error:
                    raise ValueError("Cannot unlock this vault.") from error
            else:
                db.execute(
                    "INSERT INTO settings VALUES(1,?,?)",
                    (salt, self.seal("header", "vault/1")),
                )
                if args.demo:
                    for name, content, days in [
                        (
                            "Semester certificate.txt",
                            "Department of Engineering\nSemester marks certificate\nValid until the listed renewal date.\nOffice: example@example.org",
                            18,
                        ),
                        (
                            "Laptop receipt.txt",
                            "Repair receipt\nAmount paid: INR 1250\nWarranty covers replacement parts for 90 days.",
                            57,
                        ),
                    ]:
                        self.add(
                            db,
                            name,
                            content.encode(),
                            "",
                            (date.today() + timedelta(days=days)).isoformat(),
                        )

    def seal(self, identity, value):
        nonce = os.urandom(12)
        return nonce + self.cipher.encrypt(
            nonce, json.dumps(value).encode(), identity.encode()
        )

    def open(self, identity, blob):
        return json.loads(self.cipher.decrypt(blob[:12], blob[12:], identity.encode()))

    def records(self, db):
        for row in db.execute("SELECT * FROM docs ORDER BY rowid DESC"):
            yield self.open(row["id"], row["payload"])

    def add(self, db, name, raw, transcript="", expiry=""):
        digest = hashlib.sha256(raw).hexdigest()
        for doc in self.records(db):
            if doc["digest"] == digest:
                return {"id": doc["id"], "duplicate": True}
        if transcript:
            content, method = transcript, "Operator transcript"
        else:
            content, method = extract(name, raw)
        if len(content) > 180000:
            raise ValueError("Extracted text exceeds 180,000 characters.")
        identity = uuid.uuid4().hex
        doc = dict(
            id=identity,
            name=name,
            digest=digest,
            expiry=expiry,
            category=classify(content),
            content=content,
            method=method,
            added=timestamp(),
            file=base64.b64encode(raw).decode(),
        )
        db.execute("INSERT INTO docs VALUES(?,?)", (identity, self.seal(identity, doc)))
        return {"id": identity, "duplicate": False}

    def action(self, role, op, b):
        with database(self.path) as db:
            # Serialize cross-process read/modify/write actions and revocation decisions.
            if op in ("redeem", "import", "edit", "share", "delete", "revoke"):
                db.execute("BEGIN IMMEDIATE")
            if op == "redeem":
                require(role, "reader", "owner")
                code = hashlib.sha256(
                    text(b.get("code"), "Share code", 180).encode()
                ).hexdigest()
                row = db.execute(
                    "SELECT * FROM shares WHERE token=? AND expires>?",
                    (code, timestamp()),
                ).fetchone()
                if not row:
                    raise ValueError("Share is invalid, expired or revoked.")
                try:
                    grant = self.open("share/" + code, row["body"])
                    if (grant.get("doc") != row["doc"] or grant["expires"] != row["expires"]
                            or datetime.fromisoformat(grant["expires"]) <= datetime.now(timezone.utc)):
                        raise ValueError
                except (InvalidTag, KeyError, ValueError, TypeError, AttributeError):
                    raise ValueError("Share is invalid, expired or revoked.") from None
                return {"excerpt": grant["excerpt"], "expires": grant["expires"]}
            if op == "state" and role == "reader":
                return {"role": role}
            require(role, "owner")
            if op == "state":
                query = text(b.get("query", ""), "Search", 200, False).casefold()
                terms = re.findall(r"\w+", query)
                ignored = {
                    "find",
                    "show",
                    "my",
                    "me",
                    "the",
                    "all",
                    "documents",
                    "expiring",
                    "soon",
                }
                search = [t for t in terms if t not in ignored]
                docs = []
                for doc in self.records(db):
                    days = (
                        (date.fromisoformat(doc["expiry"]) - date.today()).days
                        if doc["expiry"]
                        else None
                    )
                    hay = (
                        doc["name"] + " " + doc["category"] + " " + doc["content"]
                    ).casefold()
                    if all(t in hay for t in search) and (
                        "expiring" not in terms
                        or (days is not None and 0 <= days <= 30)
                    ):
                        docs.append(
                            {
                                k: doc[k]
                                for k in ("id", "name", "category", "expiry", "method")
                            }
                            | {"days": days}
                        )
                return {"role": role, "docs": docs}
            if op == "import":
                name = text(b.get("name"), "Filename", 120)
                if Path(name).suffix.lower() not in {".txt", ".pdf", ".png"}:
                    raise ValueError("Unsupported file type.")
                return self.add(
                    db,
                    name,
                    decode_file(b.get("file")),
                    text(b.get("transcript", ""), "Transcript", 180000, False),
                    iso_day(b["expiry"]) if b.get("expiry") else "",
                )
            identity = text(b.get("id"), "Document", 64)
            row = db.execute(
                "SELECT payload FROM docs WHERE id=?", (identity,)
            ).fetchone()
            if not row:
                raise ValueError("Document unavailable.")
            doc = self.open(identity, row[0])
            if op == "detail":
                return {k: v for k, v in doc.items() if k != "file"}
            if op == "original":
                return {"name": doc["name"], "file": doc["file"]}
            if op == "edit":
                doc["category"] = choice(b["category"], [*CATEGORIES, "Other"])
                doc["name"] = text(b["name"], "Title", 120)
                doc["expiry"] = iso_day(b["expiry"]) if b.get("expiry") else ""
                db.execute(
                    "UPDATE docs SET payload=? WHERE id=?",
                    (self.seal(identity, doc), identity),
                )
            elif op == "ask":
                words = set(
                    re.findall(r"\w+", text(b["question"], "Question", 220).lower())
                ) - {"what", "where", "is", "the", "a", "does", "my", "of", "for"}
                hits = []
                for number, line in enumerate(doc["content"].splitlines(), 1):
                    score = len(words & set(re.findall(r"\w+", line.lower())))
                    if score:
                        hits.append((score, number, line[:800]))
                return {
                    "lines": [
                        {"line": n, "quote": line}
                        for _, n, line in sorted(hits, key=lambda h: (-h[0], h[1]))[:3]
                    ]
                }
            elif op == "share":
                token = secrets.token_urlsafe(24)
                key = hashlib.sha256(token.encode()).hexdigest()
                expiry = (datetime.now(timezone.utc) + timedelta(minutes=15)).isoformat(
                    timespec="seconds"
                )
                # The operator reviews and selects exactly the text to disclose.
                excerpt = text(b.get("excerpt"), "Reviewed excerpt", 10000)
                if excerpt not in redact(doc["content"]):
                    raise ValueError(
                        "Choose a contiguous excerpt from the redacted preview."
                    )
                db.execute(
                    "INSERT INTO shares VALUES(?,?,?,?)",
                    (
                        key,
                        identity,
                        expiry,
                        self.seal(
                            "share/" + key, {"excerpt": excerpt, "expires": expiry, "doc": identity}
                        ),
                    ),
                )
                return {"code": token, "expires": expiry}
            elif op == "preview":
                return {"text": redact(doc["content"])}
            elif op == "revoke":
                db.execute("DELETE FROM shares WHERE doc=?", (identity,))
            elif op == "delete":
                if b.get("confirm") != doc["name"]:
                    raise ValueError("Type the exact document title to delete.")
                db.execute("DELETE FROM docs WHERE id=?", (identity,))
            else:
                raise ValueError("Unknown operation.")
            return {"ok": True}


def configure(parser):
    parser.add_argument(
        "--key-file",
        type=Path,
        help="Read the passphrase from a privately protected file",
    )


if __name__ == "__main__":
    serve(Vault, "riz-vault", configure)
