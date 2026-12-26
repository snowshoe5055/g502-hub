"""Small persistent app settings in ~/.config/g502-hub/settings.json."""

import json
from . import paths

PATH = paths.config_dir() / "settings.json"


def load():
    try:
        data = json.loads(PATH.read_text())
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def update(**values):
    data = load()
    data.update(values)
    PATH.parent.mkdir(parents=True, exist_ok=True)
    tmp = PATH.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, indent=2))
    tmp.replace(PATH)
