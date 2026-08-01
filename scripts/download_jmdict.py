"""Download JMdict into data/, decompressed for build_db.py."""

import gzip
from pathlib import Path

import httpx

URL = "http://ftp.edrdg.org/pub/Nihongo/JMdict_e.gz"
DEST = Path("data/JMdict_e.xml")


def main():
    DEST.parent.mkdir(exist_ok=True)
    with httpx.stream("GET", URL, follow_redirects=True, timeout=60) as r:
        r.raise_for_status()
        compressed = b"".join(r.iter_bytes())
    DEST.write_bytes(gzip.decompress(compressed))
    print(f"saved {DEST}")


if __name__ == "__main__":
    main()
