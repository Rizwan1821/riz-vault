"""Offline encrypted backup, verification, restore and copy-based key rotation."""
import argparse
import base64
from contextlib import closing
import getpass
import hashlib
import json
import os
from pathlib import Path
import shutil
import sqlite3
import tempfile
from types import SimpleNamespace

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from localapp import database
from run import Vault, derive

PERSONAL = "riz-vault/personal"
BACKUP = "riz-vault/backup-v1"


def transfer(source, password, *, backup, target=None):
    """Read one SQLite snapshot. Copy only authenticated documents, never shares."""
    marker = source / "mode.txt"
    path = source / "vault.sqlite"
    if (source.is_symlink() or marker.is_symlink() or path.is_symlink()
            or not path.is_file() or marker.read_text() != (BACKUP if backup else PERSONAL)):
        raise ValueError("Choose a valid source of the requested type.")
    with closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)) as db:
        db.execute("PRAGMA trusted_schema=OFF")
        db.execute("BEGIN")
        if db.execute("PRAGMA quick_check").fetchall() != [("ok",)]:
            raise ValueError("Database integrity check failed.")
        salt, proof = db.execute("SELECT salt,proof FROM settings WHERE id=1").fetchone()
        cipher = AESGCM(derive(password, salt))
        def decrypt(key, blob):
            return cipher.decrypt(blob[:12], blob[12:], key.encode())
        if decrypt("header", proof) != b'"vault/1"':
            raise ValueError("Invalid vault header.")
        digest = hashlib.sha256()
        count = 0
        for identity, blob in db.execute("SELECT id,payload FROM docs ORDER BY rowid"):
            doc = json.loads(decrypt(identity, blob))
            raw = base64.b64decode(doc["file"], validate=True)
            if doc["id"] != identity or hashlib.sha256(raw).hexdigest() != doc["digest"]:
                raise ValueError("Document identity or original digest mismatch.")
            digest.update(hashlib.sha256(blob).digest())
            if target:
                vault, writer = target
                writer.execute("INSERT INTO docs VALUES(?,?)", (identity, vault.seal(identity, doc)))
            count += 1
        if backup:
            if db.execute("SELECT 1 FROM shares LIMIT 1").fetchone():
                raise ValueError("Unexpected access grants in backup.")
            manifest_path = source / "manifest.bin"
            if manifest_path.is_symlink() or not manifest_path.is_file() or manifest_path.stat().st_size != 60:
                raise ValueError("Invalid backup manifest.")
            manifest = manifest_path.read_bytes()
            if decrypt("backup/1", manifest) != digest.digest():
                raise ValueError("Snapshot membership changed.")
        return count


def copy_vault(action, source, destination, password, new_password):
    if action not in ("backup", "restore", "rotate"):
        raise ValueError("Unknown operation.")
    if destination.exists() or destination.is_symlink() or destination.resolve().is_relative_to(source.resolve()):
        raise ValueError("Use a new directory outside the source.")
    if action == "rotate" and new_password == password:
        raise ValueError("Rotation requires a different passphrase.")
    stage = Path(tempfile.mkdtemp(prefix=".vault-stage-", dir=destination.parent))
    try:
        vault = Vault(stage, SimpleNamespace(demo=False), passphrase=new_password)
        with database(vault.path) as writer:
            writer.execute("BEGIN IMMEDIATE")
            count = transfer(source, password, backup=action == "restore", target=(vault, writer))
            if action == "backup":
                digest = hashlib.sha256()
                for row in writer.execute("SELECT payload FROM docs ORDER BY rowid"):
                    digest.update(hashlib.sha256(row[0]).digest())
                nonce = os.urandom(12)
                blob = vault.cipher.encrypt(nonce, digest.digest(), b"backup/1")
                (stage / "manifest.bin").write_bytes(nonce + blob)
        (stage / "mode.txt").write_text(BACKUP if action == "backup" else PERSONAL)
        if transfer(stage, new_password, backup=action == "backup") != count:
            raise ValueError("Copy verification failed.")
        # Reserve destination exclusively. Publish the mode marker last.
        destination.mkdir(mode=0o700)
        try:
            (destination / "mode.txt").write_text("riz-vault/incomplete")
            for item in ("vault.sqlite", "manifest.bin"):
                if (stage / item).exists():
                    (stage / item).rename(destination / item)
            (stage / "mode.txt").replace(destination / "mode.txt")
        except BaseException:
            shutil.rmtree(destination)
            raise
        return count
    finally:
        shutil.rmtree(stage)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["backup", "verify", "restore", "rotate"])
    parser.add_argument("source", type=Path)
    parser.add_argument("destination", nargs="?", type=Path)
    args = parser.parse_args()
    if (args.action == "verify") != (args.destination is None):
        parser.error("Only verify omits the destination.")
    os.umask(0o077)
    password = getpass.getpass("Source passphrase: ")
    try:
        if args.action == "verify":
            count = transfer(args.source, password, backup=True)
        else:
            new = getpass.getpass("Destination passphrase: ")
            if new != getpass.getpass("Repeat destination passphrase: "):
                parser.error("Passphrases differ.")
            count = copy_vault(args.action, args.source, args.destination, password, new)
    except (OSError, ValueError, TypeError, KeyError, InvalidTag, sqlite3.Error):
        parser.error("Recovery failed. Check credentials, source integrity and destination.")
    print(f"Verified {count} documents.")


if __name__ == "__main__":
    main()
