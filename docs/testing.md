# Verification

```sh
python -m unittest discover -s tests -v
node --check web/app.js
node --check web/client.js
```

The tests operate on temporary data directories. Domain tests exercise the core workflow and its error paths. HTTP tests start the application on an ephemeral loopback port and check valid sessions, missing credentials, host checks and browser origin checks.

A second import reuses the first document, and a revoked or expired code fails on the reader route.

The desktop and mobile screenshots in this repository were captured from the running demo in Chromium. The mobile viewport was 390 pixels wide. The screenshots use demonstration records. GitHub Actions runs the regression suite on Linux and Windows. The public workflow history shows the result for each revision.

## Further validation

Measure text extraction quality on representative, consented documents and add indexed search for larger libraries. No independent user pilot, security audit or production deployment is claimed.
