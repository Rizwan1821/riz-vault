# Architecture

SQLite stores an encrypted JSON record per document. A random salt and scrypt derive the AES-256-GCM key. Each write gets a random 96-bit nonce and binds the document identifier as authenticated data. Search, hashing and line ranking run on decrypted records in the local process. Sharing creates a separate encrypted excerpt with an expiry and a hashed random lookup code. Deleting a document cascades to its shares.

## Request path

The browser sends JSON to the loopback server. The server checks the session and routes the operation to the domain module in run.py. SQLite transactions persist state in the private data directory. External executables, if used, are selected by application code.

## Engineering trade-off

TXT works with Python and the locked crypto dependency. Text PDFs use Poppler `pdftotext` if installed, for the first 30 pages. PNG OCR uses a local English Tesseract installation. A supplied transcript works when extraction is unavailable. Scanned PDFs need an external transcript. Search uses keywords and a thirty-day expiry filter. Questions return extractive matches. Expiry reminders appear when the library is open. Shared codes operate on the same computer.

## Operator interaction

The reading room paginates numbered transcript lines. A lexical citation jumps to a line on that page and focuses it. Document responses that arrive after the user switches views cannot overwrite the active reader.
