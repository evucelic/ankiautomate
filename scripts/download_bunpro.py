"""Downloads Bunpro's grammar library to data/bunpro.json, one point at a time, which takes
a while.
"""

import json
import re
import sys
import time
from pathlib import Path

import httpx

SITE = "https://bunpro.jp"
# the address changes with every deploy of theirs
BUILD = re.compile(r'buildId":"([^"]+)"')
DEST = Path("data/bunpro.json")
PAUSE = 0.3


def build_id(client):
    page = client.get(f"{SITE}/grammar_points").text
    found = BUILD.search(page)
    if not found:
        raise RuntimeError("no buildId on the grammar library page")
    return found.group(1)


def point(client, build, id_):
    """None past the end of the library."""
    r = client.get(f"{SITE}/_next/data/{build}/en/grammar_points/{id_}.json")
    if r.status_code == 404:
        return None
    r.raise_for_status()
    body = r.json()["pageProps"]
    if body.get("error"):
        return None
    return body["reviewable"], body["included"]["studyQuestions"]


def main():
    DEST.parent.mkdir(exist_ok=True)
    points = []
    with httpx.Client(timeout=30, follow_redirects=True) as client:
        build = build_id(client)
        print(f"build {build}", flush=True)
        misses = 0
        for id_ in range(1, 3000):
            try:
                found = point(client, build, id_)
            except httpx.HTTPError as e:
                print(f"  {id_}: {e}", file=sys.stderr)
                continue
            # ids have gaps, only a long one is the end
            if found is None:
                misses += 1
                if misses > 50:
                    break
                continue
            misses = 0
            reviewable, questions = found
            points.append({"reviewable": reviewable, "questions": questions})
            if len(points) % 50 == 0:
                print(f"  {len(points)} points", flush=True)
            time.sleep(PAUSE)
    DEST.write_text(json.dumps(points, ensure_ascii=False), encoding="utf-8")
    print(f"saved {DEST}: {len(points)} grammar points")


if __name__ == "__main__":
    main()
