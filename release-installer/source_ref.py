"""Select paired plugin heads only for explicit same-repository coordination."""
import json
import re
import sys
from pathlib import Path

from vendor import SKILLS


def source_ref(event, plugin):
    pr = event.get("pull_request")
    if not pr or (pr["head"]["repo"] or {}).get("full_name") != "geldmacher/marketplace":
        return "main", ""
    seen = {}
    for line in (pr.get("body") or "").splitlines():
        if not line.startswith("<!-- installer-source "):
            continue
        match = re.fullmatch(r"<!-- installer-source ([a-z]+) ([1-9][0-9]*) ([0-9a-f]{40}) -->", line)
        if not match or match[1] not in SKILLS or match[1] in seen:
            raise ValueError("Invalid or duplicate installer-source directive")
        seen[match[1]] = (f"refs/pull/{match[2]}/head", match[3])
    return seen.get(plugin, ("main", ""))


if __name__ == "__main__":
    ref, expected = source_ref(json.loads(Path(sys.argv[1]).read_bytes()), sys.argv[2])
    print(f"ref={ref}")
    print(f"expected={expected}")
