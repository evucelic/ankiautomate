"""Downloads the grammar dictionaries to data/yomitan. They have no licence, so they aren't
in the repo.
"""

from pathlib import Path

import httpx

COMMIT = "4314e00f59140364ac75be264a6beb910af824d8"
RAW = f"https://raw.githubusercontent.com/aiko-tanaka/Grammar-Dictionaries/{COMMIT}"
FOLDERS = ("dojg", "nihongo_kyoushi", "edewakaru", "nihongo_no_sensei")
DEST = Path("data/yomitan")


def main():
    with httpx.Client(timeout=60, follow_redirects=True) as client:
        for folder in FOLDERS:
            dest = DEST / folder
            dest.mkdir(parents=True, exist_ok=True)
            # numbered from one, a 404 is the end
            for n in range(1, 100):
                r = client.get(f"{RAW}/{folder}/term_bank_{n}.json")
                if r.status_code == 404:
                    break
                r.raise_for_status()
                (dest / f"term_bank_{n}.json").write_bytes(r.content)
            print(f"saved {dest}: {n - 1} term banks")


if __name__ == "__main__":
    main()
