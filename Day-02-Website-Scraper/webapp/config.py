"""Backend-only configuration; never send credentials to the browser."""
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / "output"


def setting(name):
    value = os.environ.get(name)
    if value is not None:
        return value.strip()
    path = ROOT / ".env"
    if path.exists():
        for line in path.read_text(encoding="utf-8-sig").splitlines():
            key, separator, raw = line.partition("=")
            if separator and key.strip() == name:
                return raw.strip().strip('"\'')
    return ""
