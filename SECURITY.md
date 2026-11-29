# Security model

Passphrases, decrypted originals and extracted text exist in process memory while unlocked. Filenames, classifications and content are inside encrypted records. The database still reveals record sizes, counts and share expiry times. Reader links and share codes grant different capabilities. Protect both. Automatic redaction covers selected phone numbers, email addresses, PAN-like strings and twelve-digit number patterns. Read the complete excerpt yourself before sharing.

## Access boundary

The launcher binds to IPv4 loopback. Each role receives a freshly generated bearer credential in the launch URL fragment. The browser removes the fragment from the address bar and uses the tab session to send the credential in a request header. Restarting the process invalidates all previous links.

The HTTP handler checks the expected host, same-origin browser requests, JSON content type, request size and app role. The browser renders user-supplied strings through text nodes. The local operating system, browser profile and other processes running as the same OS user are inside the trust boundary.

Keep launcher links, actual input files, exports and backups private. For a security report, share a minimal synthetic reproduction through the repository owner's private security contact or GitHub private reporting when available. Keep personal records and credentials out of public issues.
