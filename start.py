"""Bring the venv and data up to date, then serve the page.

The first run creates the venv and fetches everything; later runs redo only what
a pull has made outdated.
"""

import hashlib
import json
import os
import subprocess
import sys
import venv
from pathlib import Path

os.chdir(Path(__file__).parent)

VENV = Path(".venv")
PYTHON = VENV / ("Scripts/python.exe" if sys.platform == "win32" else "bin/python")

# Bump a step's version when its script's output changes shape; the next start
# redoes that step on every machine.
STEPS = [
    (Path("data/JMdict_e.xml"), "scripts/download_jmdict.py", 1),
    (Path("data/jpn-eng.tsv"), "scripts/download_tatoeba.py", 1),
    (Path("data/yomitan"), "scripts/download_yomitan.py", 1),
    (Path("data/bunpro.json"), "scripts/download_bunpro.py", 1),
    (Path("data/grammar.json"), "scripts/build_grammar.py", 4),
    (Path("data/jp.db"), "scripts/build_db.py", 2),
]
VERSIONS = Path("data/versions.json")


def run(*args):
    subprocess.run([sys.executable, *args], check=True)


def update():
    VERSIONS.parent.mkdir(exist_ok=True)
    built = json.loads(VERSIONS.read_text()) if VERSIONS.exists() else {}

    def record(key, value):
        built[key] = value
        VERSIONS.write_text(json.dumps(built, indent=1))

    deps = hashlib.sha256(Path("pyproject.toml").read_bytes()).hexdigest()
    if built.get("pyproject.toml") != deps:
        run("-m", "pip", "install", "-e", ".[dev]")
        run("-m", "playwright", "install", "chromium")
        record("pyproject.toml", deps)

    for target, script, version in STEPS:
        # A file from before versions were recorded counts as version 1.
        have = built.get(target.name, 1) if target.exists() else 0
        if have != version:
            run(script)
            record(target.name, version)


def main():
    if Path(sys.prefix).resolve() != VENV.resolve():
        if not PYTHON.exists():
            venv.create(VENV, with_pip=True)
        try:
            sys.exit(subprocess.run([PYTHON, __file__, *sys.argv[1:]]).returncode)
        except KeyboardInterrupt:
            return
    update()
    import uvicorn

    uvicorn.run("app.web.main:app")


if __name__ == "__main__":
    main()
