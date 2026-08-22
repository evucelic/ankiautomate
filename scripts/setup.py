import subprocess
import sys
from pathlib import Path

STEPS = [
    (Path("data/JMdict_e.xml"), "scripts/download_jmdict.py"),
    (Path("data/jpn-eng.tsv"), "scripts/download_tatoeba.py"),
    (Path("data/grammar.json"), "scripts/download_grammar.py"),
    (Path("data/jp.db"), "scripts/build_db.py"),
]


def run(*args):
    subprocess.run([sys.executable, *args], check=True)


def main():
    run("-m", "pip", "install", "-e", ".[dev]")
    run("-m", "playwright", "install", "chromium")
    for target, script in STEPS:
        if target.exists():
            print(f"{target} is there already", flush=True)
        else:
            run(script)


if __name__ == "__main__":
    main()
