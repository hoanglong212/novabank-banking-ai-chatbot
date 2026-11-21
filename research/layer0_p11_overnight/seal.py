"""Seal an author's private panel with AES-256-GCM. Requires cryptography."""
import argparse
from hashlib import sha256
from pathlib import Path
import hmac
import os
import secrets
import tempfile

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

HEADER = b"NovaBank-P11-panel-v1\0"


def new_file(path, data):
    with os.fdopen(os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY | getattr(os, "O_BINARY", 0), 0o600), "wb") as out:
        out.write(data)


def secret(path):
    key = path.read_bytes()
    if len(key) != 32:
        raise ValueError("A 32-byte binary key is required")
    return AESGCM(key)


def seal(source, key, output):
    plain = source.read_bytes()
    nonce = secrets.token_bytes(12)
    blob = HEADER + nonce + secret(key).encrypt(nonce, plain, HEADER)
    new_file(output, blob)
    return sha256(plain).hexdigest(), sha256(blob).hexdigest()


def verify(source, key, expected, output=None):
    blob = source.read_bytes()
    if not blob.startswith(HEADER) or len(blob) < len(HEADER) + 28:
        raise ValueError("Invalid panel envelope")
    i = len(HEADER)
    plain = secret(key).decrypt(blob[i:i+12], blob[i+12:], HEADER)
    if not hmac.compare_digest(sha256(plain).hexdigest(), expected):
        raise ValueError("Plaintext commitment mismatch")
    if output:
        new_file(output, plain)


def self_test():
    with tempfile.TemporaryDirectory() as folder:
        data, key, box, recovered = (Path(folder)/s for s in ("dummy", "key", "box", "out"))
        new_file(data, b"synthetic round-trip\x00\r\n")
        new_file(key, secrets.token_bytes(32))
        original, encrypted = seal(data, key, box)
        assert sha256(box.read_bytes()).hexdigest() == encrypted
        verify(box, key, original, recovered)
        assert recovered.read_bytes() == data.read_bytes()
        try:
            verify(box, key, "0"*64)
        except ValueError:
            pass
        else:
            raise AssertionError("Incorrect commitment accepted")
        corrupt = bytearray(box.read_bytes())
        corrupt[-1] ^= 1
        box.write_bytes(corrupt)
        try:
            verify(box, key, original)
        except InvalidTag:
            pass
        else:
            raise AssertionError("Corrupted ciphertext accepted")
    print("Synthetic round-trip, commitment mismatch and ciphertext tampering checked.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="op", required=True)
    sub.add_parser("self-test")
    sub.add_parser("keygen").add_argument("key", type=Path)
    for op in ("seal", "verify"):
        command = sub.add_parser(op)
        command.add_argument("source", type=Path)
        command.add_argument("key", type=Path)
        if op == "seal":
            command.add_argument("output", type=Path)
        else:
            command.add_argument("plaintext_sha256")
            command.add_argument("--output", type=Path)
    args = parser.parse_args()
    if args.op == "self-test":
        self_test()
    elif args.op == "keygen":
        new_file(args.key, secrets.token_bytes(32))
    elif args.op == "seal":
        plain, cipher = seal(args.source, args.key, args.output)
        print("plaintext_sha256", plain)
        print("ciphertext_sha256", cipher)
    else:
        verify(args.source, args.key, args.plaintext_sha256, args.output)
        print("Plaintext commitment verified.")


if __name__ == "__main__":
    main()
