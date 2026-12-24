"""Prints the .env line for a user of the sync server, asking for the password: only its hash is kept.

    python3 scripts/sync_user.py <name>
"""

import base64
import getpass
import hashlib
import os
import sys

ROUNDS = 600_000

name = sys.argv[1]
password = getpass.getpass(f"New sync password for {name}, 16 characters or more: ")
if len(password) < 16:
    sys.exit(f"Too short: {len(password)} characters, and it needs at least 16. Nothing was made.")
if password != getpass.getpass("Again: "):
    sys.exit("The two are not the same. Nothing was made.")
salt = os.urandom(16)
key = hashlib.pbkdf2_hmac("sha256", password.encode(), salt, ROUNDS)
salt, key = (base64.b64encode(part).decode().rstrip("=") for part in (salt, key))
print(f"SYNC_USER1='{name}:$pbkdf2-sha256$i={ROUNDS},l=32${salt}${key}'")
