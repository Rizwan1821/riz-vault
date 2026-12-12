# Release notes

## Unreleased

Added verified offline backup, restore and copy-based key rotation. Share codes issued before this upgrade must be reissued. Move any key file stored inside the vault outside it before starting. AI-assisted changes.

## v0.1.0

Import a certificate, receipt or agreement, search its extracted text, and ask a question about one document. Each answer quotes matching lines from that document. A separate reader session can redeem a short-lived code for an excerpt the owner reviewed.

TXT works with Python and the locked crypto dependency. Text PDFs use Poppler `pdftotext` if installed, for the first 30 pages. PNG OCR uses a local English Tesseract installation. A supplied transcript works when extraction is unavailable. Scanned PDFs need an external transcript. Search uses keywords and a thirty-day expiry filter. Questions return extractive matches. Expiry reminders appear when the library is open. Shared codes operate on the same computer.
