"""Everything between a fresh venv and a running server. Safe to run again
after pulling: only steps whose data is missing or outdated are redone."""

import json
import subprocess
import sys
from pathlib import Path

# Bump a step's version when its script's output changes shape; the next setup
# run redoes that step on every machine.
STEPS = [
    (Path("data/JMdict_e.xml"), "scripts/download_jmdict.py", 1),
    (Path("data/jpn-eng.tsv"), "scripts/download_tatoeba.py", 1),
    (Path("data/dojg"), "scripts/download_dojg.py", 1),
    (Path("data/bunpro.json"), "scripts/download_bunpro.py", 1),
    (Path("data/grammar.json"), "scripts/build_grammar.py", 3),
    (Path("data/jp.db"), "scripts/build_db.py", 2),
]
VERSIONS = Path("data/versions.json")


def run(*args):
    """Run a step in the interpreter this script was started with."""
    subprocess.run([sys.executable, *args], check=True)


def main():
    run("-m", "pip", "install", "-e", ".[dev]")
    run("-m", "playwright", "install", "chromium")
    built = json.loads(VERSIONS.read_text()) if VERSIONS.exists() else {}
    for target, script, version in STEPS:
        # A file from before versions were recorded counts as version 1.
        have = built.get(target.name, 1) if target.exists() else 0
        if have == version:
            print(f"{target} is current", flush=True)
        else:
            run(script)
            built[target.name] = version
            VERSIONS.write_text(json.dumps(built, indent=1))


if __name__ == "__main__":
    main()
