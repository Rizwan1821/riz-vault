# Operating RIZ Vault

## Linux

Use a maintained Python 3.12 installation with venv support. From the project directory:

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.lock
.venv/bin/python run.py --demo --port 8781
```

On Windows, use the equivalent commands in the README. Select the extracted repository directory in **VS Code → File → Open Folder**. The integrated terminal opens in that directory.

## Configuration

For personal use run `python run.py --port 8781`. Choose a strong passphrase and retain it separately. Every subsequent start requires the same passphrase. For unattended local startup, `--key-file PATH` reads a privately protected passphrase file. Keep the key outside backups and outside the vault folder.

The default store is under `~/.local/share/riz-vault/demo` or `~/.local/share/riz-vault/personal`. Pass `--data PATH` to choose another private directory. A mode marker prevents accidental opening of a demo store as a personal store. A different port can be supplied at startup. A stable port is preferable for browser persistence.

## Backup and update

Close the vault and work from a private directory. Use a fresh destination each time. The commands prompt for passphrases, leaving them out of shell history. Replace the example paths with your own.

```sh
python recovery.py backup personal snapshot
python recovery.py verify snapshot
python recovery.py restore snapshot recovered
python run.py --data recovered
```

Backups contain encrypted documents and an authenticated membership manifest. The command checks document identities, original file digests and the completed copy before publishing it. The restore excludes sharing grants. Compare restored records with your own originals. Keep the backup and its passphrase separate. A failed or interrupted copy is never a reason to delete the source. If a power failure leaves a staging or incomplete directory, keep it closed and retry with another destination.

To change your personal passphrase, stop all launchers and run `python recovery.py rotate personal rotated`. Enter a different passphrase for the destination. Launch with `python run.py --data rotated` and verify the documents before switching your normal launcher. Rotation creates a new independent vault. Existing copies and sessions are unaffected. Revoke shares in the old vault and secure the old folder and backups. Keep the previous version available for rollback. Key files must be regular, singly linked, outside the vault and at most 64 KiB. Protect them with owner-only permissions.

## Troubleshooting

If a browser shows an access error, open the full link from the current terminal. If the port is already in use, select another port or close the previous instance. If a role cannot view a record, check the launch role and the record's visibility. For permission or disk errors, choose a private writable data directory and confirm available disk space.
