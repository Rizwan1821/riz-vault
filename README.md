# RIZ Vault

Import a certificate, receipt or agreement, search its extracted text, and ask a question about one document. Each answer quotes matching lines from that document. A separate reader session can redeem a short-lived code for an excerpt the owner reviewed.

![RIZ Vault running locally with demonstration data](screenshots/desktop.png)

## Try the demo

Install Python 3.12. Open a terminal in this repository. These PowerShell commands also work in the VS Code terminal.

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.lock
.\.venv\Scripts\python.exe run.py --demo --port 8781
```

Open the complete local link printed in the terminal. It includes a temporary role credential. The demonstration data stays in a separate folder from personal records.

1. Open the owner link. Search for `expiring soon` to find the synthetic certificate due within thirty days.
2. Select the certificate, ask `semester marks`, and follow the returned line number. Import the same file twice to see duplicate detection.
3. Open **Share a redacted excerpt**, review the text, and create a code. Use the separately printed reader link to redeem it. Revoke the document’s codes from the owner view.

## Personal setup

For personal use run `python run.py --port 8781`. Choose a strong passphrase and retain it separately. Every subsequent start requires the same passphrase. For unattended local startup, `--key-file PATH` reads a privately protected passphrase file. Keep the key outside backups and outside the vault folder.

## Implementation and scope

SQLite stores an encrypted JSON record per document. A random salt and scrypt derive the AES-256-GCM key. Each write gets a random 96-bit nonce and binds the document identifier as authenticated data. Search, hashing and line ranking run on decrypted records in the local process. Sharing creates a separate encrypted excerpt with an expiry and a hashed random lookup code. Deleting a document cascades to its shares.

TXT works with Python and the locked crypto dependency. Text PDFs use Poppler `pdftotext` if installed, for the first 30 pages. PNG OCR uses a local English Tesseract installation. A supplied transcript works when extraction is unavailable. Scanned PDFs need an external transcript. Search uses keywords and a thirty-day expiry filter. Questions return extractive matches. Expiry reminders appear when the library is open. Shared codes operate on the same computer.

## Verification

Run the following command inside the virtual environment.

```sh
python -m unittest discover -s tests -v
```

A second import reuses the first document, and a revoked or expired code fails on the reader route.

[Linux setup, backup and recovery](docs/deployment.md) · [Security model](SECURITY.md) · [Verification](docs/testing.md) · [Mobile screenshot](screenshots/mobile.png)

Released under the MIT license. Implementation and documentation were developed with AI assistance.
