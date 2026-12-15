"""Refresh existing Geldmacher Marketplace installations on this Mac after a verified release."""

import base64
import fcntl
import hashlib
import json
import os
import plistlib
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

REPO = "geldmacher/marketplace"
URL = f"https://github.com/{REPO}"
NAME = "geldmacher-marketplace"
PLUGINS = ("workflow", "design", "efficiency", "security")
LABEL = "de.geldmacher.marketplace-update"
HOME = Path.home()
ROOT = HOME / "Library/Application Support/Geldmacher/Marketplace"
STATUS = ROOT / "status.json"
OPEN_SOURCE = "github:geldmacher/marketplace#main::path:opencode/"
GROK_CACHE = HOME / ".cursor/plugins/cache" / NAME


def require(condition, message):
    if not condition:
        raise ValueError(message)


def command(*args, timeout=120):
    # Do not log account data, credentials or command output to the agent status file.
    return subprocess.check_output(args, timeout=timeout, stderr=subprocess.PIPE, stdin=subprocess.DEVNULL)


def api(path):
    return json.loads(command("gh", "api", f"repos/{REPO}/{path}"))


def manifest(ref):
    item = api(f"contents/releases.json?ref={ref}")
    return base64.b64decode(item["content"])


def snapshot(release):
    tag = release["tag_name"]
    require(not release["draft"] and not release["prerelease"] and
            re.fullmatch(r"v\d{4}\.\d{2}\.\d{2}(?:\.[0-9a-f]{12})?", tag), "Unexpected release")
    ref = api(f"git/ref/tags/{tag}")["object"]
    commit = ref["sha"]
    require(ref["type"] == "commit" and re.fullmatch("[0-9a-f]{40}", commit) and
            release["target_commitish"] == commit, "Unexpected release target")
    assets = release["assets"]
    require(len(assets) == 1 and assets[0]["name"] == "releases.json" and
            assets[0]["state"] == "uploaded" and 0 < assets[0]["size"] < 100000, "Unexpected assets")
    raw = command("gh", "release", "download", tag, "-R", REPO, "-p", "releases.json", "-O", "-")
    require("sha256:" + hashlib.sha256(raw).hexdigest() == assets[0]["digest"] and
            raw == manifest(commit), "Catalog checksum or tagged contents differ")
    # Hosts follow main. Allow documentation and workflow changes, but wait for an unpublished import.
    head = api("commits/main")["sha"]
    if head != commit:
        require(raw == manifest(head), "Waiting for a release of the current catalog")
        def packages(revision):
            return {i["path"]: i["sha"] for i in api(f"git/trees/{revision}")["tree"]
                    if i["path"] in {"codex", "grok-build", "opencode", ".cursor-plugin", ".agents"}}
        require(packages(head) == packages(commit), "Waiting for matching host packages")
    catalog = json.loads(raw)
    require(set(catalog) == set(PLUGINS), "Unexpected plugin set")
    expected = {}
    for plugin, item in catalog.items():
        require(item["repository"] == f"geldmacher/{plugin}" and
                re.fullmatch(r"v\d+\.\d+\.\d+", item["tag"]), "Unexpected plugin source or tag")
        expected["geldmacher-" + plugin] = item["tag"][1:]
    return expected, (commit, head)


def is_marketplace(url):
    return url in {URL, URL + ".git", f"git@github.com:{REPO}.git"}


def codex(expected, revisions, state):
    def installed():
        rows = json.loads(command("codex", "plugin", "list", "-m", NAME, "--json"))["installed"]
        rows = [r for r in rows if r["name"] in expected and r["installed"] and r["enabled"]]
        require(rows and all(r["marketplaceName"] == NAME and
                r["marketplaceSource"]["sourceType"] == "git" and
                is_marketplace(r["marketplaceSource"]["source"]) for r in rows), "Unexpected Codex source")
        return {r["name"]: r["version"] for r in rows}

    before = installed()
    cache = HOME / ".codex/plugins/cache" / NAME
    if any(v != expected[n] or not (cache / n / expected[n]).is_dir() for n, v in before.items()):
        command("codex", "plugin", "marketplace", "upgrade", NAME, timeout=900)
    after = installed()
    for name in before:
        path = cache / name / expected[name] / ".codex-plugin/plugin.json"
        require(after.get(name) == expected[name] and path.is_file() and
                json.loads(path.read_bytes())["version"] == expected[name], "Waiting for Codex cache")
    return sorted(before)


def grok(expected, revisions, state):
    selected = [n for n in expected if (GROK_CACHE / n).is_dir()]
    require(selected, "No local Grok Build packages")
    def current():
        for name in selected:
            paths = [GROK_CACHE / name / rev / ".cursor-plugin/plugin.json" for rev in revisions]
            if not any(path.is_file() and json.loads(path.read_bytes())["version"] == expected[name]
                       for path in paths):
                return False
        return True
    if not current() and not state.get("reindexed"):
        sources = json.loads(command("cursor-agent", "plugin", "marketplace", "list", "--format", "json"))
        matches = [s for s in sources if s.get("name") == NAME]
        require(len(matches) == 1 and matches[0].get("scope") == "user" and
                is_marketplace(matches[0].get("gitUrl")), "Unexpected Grok Build source")
        command("cursor-agent", "plugin", "marketplace", "update", URL, timeout=600)
        state["reindexed"] = True
    require(current(), "Grok Build reindexed, waiting for desktop cache")
    return sorted(selected)


def opencode_rows(expected):
    for attempt in range(4):
        rows = {}
        for line in command("opencode", "plugin", "list").decode().splitlines():
            parts = line.split()
            if len(parts) == 3 and parts[0] in expected and parts[2] == OPEN_SOURCE + parts[0]:
                rows[parts[0]] = parts[1]
        if rows:
            return rows
        time.sleep(2)
    raise ValueError("Waiting for OpenCode registrations")


def opencode_current(name, revision, expected, revisions):
    if not re.fullmatch("[0-9a-f]{7,40}", revision):
        return False
    if any(ref.startswith(revision) for ref in revisions):
        return True
    # OpenCode can retain the previous commit for packages whose version did not change.
    for path in (HOME / ".cache/opencode/npm").glob(f"git-marketplace-*/[0-9]*/node_modules/{name}/package.json"):
        lock = path.parents[2] / "package-lock.json"
        if not lock.is_file():
            continue
        entry = json.loads(lock.read_bytes())["packages"].get("node_modules/" + name, {})
        origin = entry.get("resolved", "")
        if (f"/{REPO}.git#{revision}" in origin and origin.endswith("::path:opencode/" + name)
                and entry.get("version") == expected[name] == json.loads(path.read_bytes())["version"]):
            return True
    return False


def opencode(expected, revisions, state):
    before = opencode_rows(expected)
    for name, revision in before.items():
        if not opencode_current(name, revision, expected, revisions):
            command("opencode", "plugin", "update", OPEN_SOURCE + name, timeout=1200)
    after = opencode_rows(expected)
    require(all(opencode_current(n, after.get(n, ""), expected, revisions) for n in before),
            "Waiting for OpenCode package activation")
    return sorted(before)


HOSTS = {"codex": codex, "grok-build": grok, "opencode": opencode}


def save(state):
    temporary = STATUS.with_suffix(".tmp")
    temporary.write_text(json.dumps(state, sort_keys=True, indent=2) + "\n")
    temporary.replace(STATUS)


def failure(error):
    if isinstance(error, subprocess.CalledProcessError):
        return f"{error.cmd[0]} exited with {error.returncode}"
    if type(error) is ValueError:
        return str(error)[:160]
    return type(error).__name__


def update(state):
    release = api("releases/latest")
    tag = release["tag_name"]
    if state.get("tag") == tag and set(state.get("done", {})) == set(HOSTS):
        return
    expected, revisions = snapshot(release)
    if state.get("tag") != tag:
        state.clear()
        state.update(tag=tag, commit=revisions[0], versions=expected, done={}, errors={})
    require(state["commit"] == revisions[0], "Marketplace tag moved")
    state.pop("error", None)
    for name, refresh in HOSTS.items():
        if name in state["done"]:
            continue
        state["checking"] = name
        save(state)
        try:
            state["done"][name] = refresh(expected, revisions, state)
            state["errors"].pop(name, None)
        except Exception as error:
            state["errors"][name] = failure(error)
        state.pop("checking")
        save(state)


def run():
    with (ROOT / "update.lock").open("a") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            return 0
        state = json.loads(STATUS.read_text()) if STATUS.is_file() else {}
        try:
            state.pop("error", None)
            update(state)
        except Exception as error:
            state["error"] = failure(error)
        state["checked_at"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
        save(state)
        return int(bool(state.get("error") or state.get("errors")))


def install():
    script = ROOT / "local_updates.py"
    plist = HOME / "Library/LaunchAgents" / f"{LABEL}.plist"
    require(not script.exists() and not plist.exists(), "Agent already installed")
    plist.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(__file__, script)
    job = {
        "Label": LABEL, "RunAtLoad": True, "StartInterval": 900, "ProcessType": "Background",
        "WorkingDirectory": str(ROOT), "ProgramArguments": [sys.executable, "-I", str(script)],
        "EnvironmentVariables": {
            "PATH": f"{HOME}/.local/bin:/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin",
            "GH_PROMPT_DISABLED": "1", "GIT_TERMINAL_PROMPT": "0", "NO_COLOR": "1",
        },
    }
    with plist.open("xb") as file:
        plistlib.dump(job, file)
    subprocess.run(["launchctl", "bootstrap", f"gui/{os.getuid()}", str(plist)], check=True)


if __name__ == "__main__":
    os.umask(0o077)
    ROOT.mkdir(mode=0o700, parents=True, exist_ok=True)
    if sys.argv[1:] == ["install"]:
        install()
    elif not sys.argv[1:]:
        raise SystemExit(run())
    else:
        raise SystemExit("Usage: python3 local_updates.py [install]")
