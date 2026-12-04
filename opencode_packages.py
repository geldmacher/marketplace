import json
import re
from pathlib import Path


SDK_VERSION = "2.1.2"
SKILL_ID = re.compile(r"[a-z0-9][a-z0-9-]{0,63}")
HEADER = re.compile(r"^---\r?\n(.*?)\r?\n---\r?\n", re.S)


def json_file(value):
    return (json.dumps(value, ensure_ascii=False, indent=2, sort_keys=True) + "\n").encode(), 0o644


def frontmatter(data):
    header = HEADER.match(data.decode("utf-8"))
    if not header:
        raise ValueError("OpenCode skill or command lacks frontmatter")
    return header[1]


def package(plugin, version, files):
    inventory = []
    commands = {path.stem for path in files if path.parent == Path("commands") and path.suffix == ".md"}
    for path in sorted(files):
        if len(path.parts) != 3 or path.parts[0] != "skills" or path.name != "SKILL.md":
            continue
        name = path.parent.name
        if not SKILL_ID.fullmatch(name):
            raise ValueError(f"invalid OpenCode skill ID: {name}")
        skill_header = frontmatter(files[path][0])
        present = name in commands
        header = frontmatter(files[Path("commands", f"{name}.md")][0]) if present else skill_header
        description = re.search(r"^description:[ \t]+([^\r\n]+)", header, re.M)
        if not description:
            raise ValueError(f"OpenCode skill lacks a description: {name}")
        summary = description[1].strip()
        if summary.startswith('"'):
            summary = json.loads(summary)
        elif summary.startswith("'") and summary.endswith("'"):
            summary = summary[1:-1].replace("''", "'")
        if not isinstance(summary, str) or not summary:
            raise ValueError(f"invalid OpenCode skill description: {name}")
        selection = re.search(r"^[ \t]+opencode/autoinvoke:[ \t]*(true|false)[ \t]*$", skill_header, re.M)
        autoinvoke = selection[1] == "true" if selection else not re.search(
            r"^disable-model-invocation:[ \t]*true[ \t]*$", skill_header, re.M)
        inventory.append({
            "name": name, "description": summary, "command": present,
            "autoinvoke": autoinvoke,
        })
    if not inventory or commands - {item["name"] for item in inventory}:
        raise ValueError("OpenCode command and skill inventory differs from the release")
    return {
        **{Path("bundle") / path: entry for path, entry in files.items()},
        Path("package.json"): json_file({
            "name": plugin, "version": version, "type": "module", "exports": {".": "./index.mjs"},
            "dependencies": {"@opencode/plugin": SDK_VERSION},
        }),
        Path("inventory.json"): json_file(inventory),
        Path("index.mjs"): (Path(__file__).with_name("opencode_adapter.mjs").read_bytes(), 0o644),
    }
