# RIZ Vault

Read a document beside its catalogue. Ask a question and follow the matching quotation to its numbered source line. The reader uses the extracted transcript, which may differ from the original PDF layout. Keep the original for formal verification.

![Numbered source and a matching citation in the running reader](screenshots/desktop.png)

[Back up, verify, restore or rotate your personal vault](docs/deployment.md#backup-and-update). Restores omit sharing grants. Earlier share codes need to be reissued after this upgrade.

## Verify a line, then review an excerpt

Set up a Python 3.12 virtual environment and run:

```sh
python -m pip install -r requirements.lock
python run.py --demo --port 8781
```

Open the **owner** link and select the sample semester certificate. Search this document for `semester marks` and follow **Go to line 2**. Longer transcripts display 100 lines at a time. Citing a line opens its page and moves keyboard focus to it.

Under **Share a redacted excerpt**, review the suggested redaction and choose a contiguous excerpt. Create a 15-minute code and redeem it from the separately printed **reader** link in another tab. The owner can revoke document codes. Imported bytes and transcripts are encrypted locally. Read the [storage and passphrase instructions](docs/deployment.md) before opening a personal vault.

Text matching is lexical. It can miss synonyms and misread extracted documents. Review redactions by hand. A redeemed reader can copy what was shared. Keep launch links, the store and its recovery material private. See [architecture](docs/architecture.md), [tests](docs/testing.md) and [security](SECURITY.md).
