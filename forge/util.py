"""Small shared helpers: crash-safe JSON files."""
import json
import os
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
HOSTED = os.environ.get("BOOKFORGE_HOSTED") == "1"  # running on a server, not on your own computer
DATA = Path(os.environ.get("BOOKFORGE_DATA") or ROOT / "projects")  # books, presets and styles live here


def read_json(path, default=None):
    """Read a JSON file. A missing or damaged file gives `default` (a damaged one is kept as .bad for inspection
    instead of crashing the whole app)."""
    p = Path(path)
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return default
    except (ValueError, OSError):
        try:
            os.replace(p, str(p) + ".bad")
        except OSError:
            pass
        return default


def write_json(path, value):
    """Write atomically (temp file + rename): if the app is stopped mid-save, the old file is still intact."""
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=p.name + ".", suffix=".tmp", dir=str(p.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(value, f, indent=1, ensure_ascii=False)
        for attempt in range(6):  # Windows: antivirus or a file viewer can hold the file for a moment
            try:
                os.replace(tmp, p)
                break
            except PermissionError:
                if attempt == 5:
                    raise
                time.sleep(.1 * (attempt + 1))
    except BaseException:
        try:
            os.remove(tmp)
        except OSError:
            pass
        raise
    return value
