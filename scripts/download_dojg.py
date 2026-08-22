from pathlib import Path

import httpx

COMMIT = "4314e00f59140364ac75be264a6beb910af824d8"
RAW = f"https://raw.githubusercontent.com/aiko-tanaka/Grammar-Dictionaries/{COMMIT}/dojg"
DEST = Path("data/dojg")


def main():
    DEST.mkdir(parents=True, exist_ok=True)
    saved = 0
    with httpx.Client(timeout=60, follow_redirects=True) as client:
        # numbered from one, a 404 is the end
        for n in range(1, 100):
            r = client.get(f"{RAW}/term_bank_{n}.json")
            if r.status_code == 404:
                break
            r.raise_for_status()
            (DEST / f"term_bank_{n}.json").write_bytes(r.content)
            saved += 1
    print(f"saved {DEST}: {saved} term banks")


if __name__ == "__main__":
    main()
