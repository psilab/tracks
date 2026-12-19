"""Who the catalogue is for: `profile.json`, with `profile.local.json` laid over it.

The repository is public, so the committed profile starts every drive from Auckland city centre.
The real starting point sits in `profile.local.json`, which git ignores. Its top-level keys
replace the committed ones whole.
"""

import json


def load(root):
    profile = json.loads((root / "profile.json").read_text())
    local = root / "profile.local.json"
    if local.exists():
        profile.update(json.loads(local.read_text()))
    return profile
