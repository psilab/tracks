"""Who the catalogue is for: `profile.json`.

The starting point of every drive is the suburb named there, at its centre. The walkers chose
to name it; a street address never goes in.
"""

import json


def load(root):
    return json.loads((root / "profile.json").read_text())
