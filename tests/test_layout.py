import re
from pathlib import Path


def test_core_imports_nothing_from_web_or_bot():
    text = "".join(path.read_text(encoding="utf-8") for path in Path("app/core").glob("*.py"))
    assert not re.search(r"app\.(web|bot)|app import", text)
