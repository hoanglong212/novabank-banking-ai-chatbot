"""First-start lab credentials. Plaintext generated values stay outside Git."""
import csv
import hashlib
import json
import os
from pathlib import Path
import secrets
import subprocess
from .config import setting
from .password_policy import is_strong_password


def configured_admin_password():
    primary = setting("NOVABANK_ADMIN_PASSWORD")
    alias = setting("ADMIN_PASSWORD")
    if setting("NOVABANK_DEV_ROUTES") != "1":
        for name, value in (("NOVABANK_ADMIN_PASSWORD", primary), ("ADMIN_PASSWORD", alias)):
            if value and not is_strong_password(value):
                raise RuntimeError(f"{name} does not meet the password strength policy (15 to 128 characters).")
    return primary or alias


def credential_path(database_path):
    home = Path(setting("LOCALAPPDATA") or (Path.home() / ".local" / "share"))
    directory = Path(setting("NOVABANK_CREDENTIALS_DIR") or home / "NovaBank" / "credentials").expanduser().resolve()
    # A worktree can have a .git file rather than a directory.
    if any((p / ".git").exists() for p in (directory, *directory.parents)):
        raise RuntimeError("NOVABANK_CREDENTIALS_DIR must be outside every Git working tree.")
    identity = str(Path(database_path).resolve()).encode("utf-8")
    return directory / (hashlib.sha256(identity).hexdigest()[:24] + ".credentials.json")


def _write_private(path, values):
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(descriptor, "w", encoding="utf-8", newline="\n") as out:
        if os.name == "nt":
            who = subprocess.check_output(["whoami", "/user", "/fo", "csv", "/nh"], text=True, creationflags=subprocess.CREATE_NO_WINDOW)
            sid = next(csv.reader([who.strip()]))[1]
            result = subprocess.run(["icacls", str(path), "/inheritance:r", "/grant:r", "*" + sid + ":F"],
                                    stdout=subprocess.PIPE, stderr=subprocess.PIPE, creationflags=subprocess.CREATE_NO_WINDOW)
            if result.returncode:
                raise RuntimeError("Could not restrict access to the generated credential file.")
        json.dump({"version": 1, "passwords": values}, out, indent=2)
        out.write("\n")


def seed_passwords(conn, users):
    """Called only inside the first identity migration; never rotates existing users."""
    database_path = next(row[2] for row in conn.execute("PRAGMA database_list") if row[1] == "main")
    configured = {u.id: setting("NOVABANK_" + u.id.upper() + "_PASSWORD") for u in users}
    configured["admin"] = configured_admin_password()
    missing = [name for name, value in configured.items() if not value]
    if not missing:
        return configured, set()
    path = credential_path(database_path)
    if path.exists():
        saved = json.loads(path.read_text(encoding="utf-8"))
        if saved.get("version") != 1 or not isinstance(saved.get("passwords"), dict):
            raise RuntimeError("Invalid local credential file.")
        values = saved["passwords"]
        if any(not isinstance(values.get(name), str) or len(values[name]) < 24 for name in missing):
            raise RuntimeError("Local credential file does not match first-start configuration.")
    else:
        values = {name: secrets.token_urlsafe(24) for name in missing}
        _write_private(path, values)
    print("Local lab credentials saved to " + str(path), flush=True)
    return {name: value or values[name] for name, value in configured.items()}, set(missing)
