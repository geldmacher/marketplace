"""Refresh existing Geldmacher Marketplace installations on this Mac after a verified release."""

import base64
import fcntl
import hashlib
import json
import os
import plistlib
import re
import shutil
import stat
import subprocess
import sys
import time
from contextlib import contextmanager
from dataclasses import dataclass, field
from functools import lru_cache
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


def tag_commit(tag):
    ref = api(f"git/ref/tags/{tag}")["object"]
    require(ref["type"] == "commit" and re.fullmatch("[0-9a-f]{40}", ref["sha"]),
            "Unexpected release target")
    return ref["sha"]


def release_identity(release):
    tag = release["tag_name"]
    require(not release["draft"] and not release["prerelease"] and
            re.fullmatch(r"v\d{4}\.\d{2}\.\d{2}(?:\.[0-9a-f]{12})?", tag), "Unexpected release")
    commit = tag_commit(tag)
    require(release.get("target_commitish") == commit, "Unexpected release target")
    assets = release["assets"]
    require(len(assets) == 1 and assets[0]["name"] == "releases.json" and
            assets[0]["state"] == "uploaded" and 0 < assets[0]["size"] < 100000, "Unexpected assets")
    asset = assets[0]
    require(re.fullmatch("sha256:[0-9a-f]{64}", asset["digest"]), "Unexpected asset digest")
    return commit, {key: asset.get(key) for key in ("id", "size", "digest")}


def snapshot(release, *, identity=None):
    commit, asset = identity or release_identity(release)
    raw = command("gh", "release", "download", release["tag_name"], "-R", REPO, "-p", "releases.json", "-O", "-")
    require(len(raw) == asset["size"] and "sha256:" + hashlib.sha256(raw).hexdigest() == asset["digest"] and
            raw == manifest(commit), "Catalog checksum or tagged contents differ")
    # Hosts follow main. Allow documentation and workflow changes, but wait for an unpublished import.
    head = verified_head(commit, release_data=raw)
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


def check_head(commit, head, release_data=None):
    if head == commit:
        return
    if release_data is None:
        release_data = manifest(commit)
    require(manifest(head) == release_data, "Waiting for a release of the current catalog")

    def packages(revision):
        tree = api(f"git/trees/{revision}")
        require(not tree.get("truncated"), "Incomplete catalog tree")
        return {i["path"]: i["sha"] for i in tree["tree"]
                if i["path"] in {"codex", "grok-build", "opencode", ".cursor-plugin", ".agents"}}

    require(packages(head) == packages(commit), "Waiting for matching host packages")


def verified_head(commit, *, trusted=(), release_data=None):
    # The same check fences a cached decision, a fresh snapshot and each
    # native write. Only previously validated revisions can skip tree checks.
    head = api("commits/main")["sha"]
    if head not in trusted:
        check_head(commit, head, release_data)
    return head


def revalidate_source(state, revisions, *, tagged=None):
    """Validate the release tag and the branch used for this observation."""
    commit, observed = revisions[0], revisions[-1]
    stable = False
    try:
        # release_identity already resolved the tag after cached discovery.
        target = tagged if tagged is not None else tag_commit(state["tag"])
        require(target == commit, "Marketplace tag moved")
        state["head"] = verified_head(commit, trusted=revisions)
        stable = state["head"] == observed
        return stable
    finally:
        if not stable and "grok-build" in state.get("plugins", {}):
            invalidate(state, "grok-build")


@dataclass
class Inspection:
    """One local observation, including the registration behind each target."""
    checks: dict
    registration: tuple
    # Keep the registered packages for a local recheck even after some have
    # been verified. Mapping equality ignores order, scheduling preserves it.
    packages: dict
    failures: dict = field(default_factory=dict)
    targets: dict = field(init=False)

    def __post_init__(self):
        self.targets = self.packages.copy()

    def recheck(self, state, host):
        return Inspection(pending_checks(state, host, self.checks), self.registration, self.packages)

    def match(self, name):
        self.checks[name] = "verified"
        del self.targets[name]

    def confirm(self, state, host, name, revisions):
        # Record the reference digest, never a second read of a mutable local folder.
        record = state["proofs"][host].setdefault(name, {})
        record.update(verified=revisions, sha256=state["references"][host][name])
        self.match(name)

    def fail(self, name, error):
        self.failures[name] = failure(error)
        del self.targets[name]

    def for_batch(self):
        # Codex and Grok can only update the whole marketplace. A single
        # unreadable package blocks that action, but not sibling inspection.
        require_no_failures(self.failures)
        return self

    def confirmed(self, message):
        require_no_failures(self.failures)
        require(all(s in {"verified", "disabled", "removed"} for s in self.checks.values()), message)
        return sorted(name for name, status in self.checks.items() if status == "verified")


def decide_update(state, revisions, select, registration):
    """Authorize one native action for a stable registration and target set.

    Tag and main must be validated between matching client registrations.
    Only local reads may narrow the targets after the closing registration.
    The clients and GitHub have no shared lock. A later change is covered by
    post-command validation and can never authorize the next write.
    """
    commit = revisions[0]
    package_files(commit)
    revalidate_source(state, revisions)
    for _ in range(2):
        current = (commit, state["head"])
        first = select(current)
        if not revalidate_source(state, current):
            continue
        latest = select(current)
        if not revalidate_source(state, current) or first != latest:
            continue
        # Neither an earlier listing nor an earlier source check can stand
        # in for either end of this window. A change requires a fresh plan.
        before = registration()
        if not revalidate_source(state, current) or before != latest.registration:
            continue
        if registration() != before:
            continue
        final = select(current, registered=latest)
        if (final.registration == latest.registration and
                final.targets.keys() <= latest.targets.keys()):
            return final
    raise ValueError("Waiting for a stable update target")


@contextmanager
def native_update(state, commit):
    # A native command may change any package, even when it fails. Expire
    # positive evidence before persisting the inventory and retry reservation.
    # Keep explicit removals, disabled entries and rejected revisions intact.
    for host, checks in state.get("plugins", {}).items():
        pending_checks(state, host, checks)
        state.get("done", {}).pop(host, None)
    save(state)
    try:
        yield
    finally:
        revalidate_source(state, (commit, state["head"]))


@lru_cache(maxsize=1)
def package_files(commit):
    # The catalog records upstream ZIP hashes. The tagged Git tree also covers generated adapters.
    tree = api(f"git/trees/{commit}?recursive=1")
    require(tree.get("truncated") is False, "Incomplete release file list")
    files = {}
    for item in tree["tree"]:
        parts = item["path"].split("/", 2)
        if len(parts) != 3 or parts[0] not in HOSTS or item["type"] == "tree":
            continue
        host, name, path = parts
        require(item["type"] == "blob" and item["mode"] in ("100644", "100755"),
                "Unexpected package file type")
        files.setdefault((host, name), {})[path] = (item["mode"], item["sha"])
    return files


def tree_digest(files):
    # Both sides use exactly the same ordered (relative path, mode, Git blob ID) records.
    raw = json.dumps(sorted(files.items()), separators=(",", ":")).encode()
    return hashlib.sha256(raw).hexdigest()


def release_digest(host, name, commit):
    files = package_files(commit).get((host, name))
    require(files, f"No verified package for {name} on {host}")
    return tree_digest(files)


def local_digest(base, host):
    try:
        mode = base.lstat().st_mode
    except FileNotFoundError:
        return None
    if not stat.S_ISDIR(mode):
        return None
    files = {}
    # rglob can suppress directory read errors. A partial tree has no digest.
    directories = [base]
    while directories:
        with os.scandir(directories.pop()) as entries:
            for entry in entries:
                info = entry.stat(follow_symlinks=False)
                path = Path(entry.path)
                if stat.S_ISDIR(info.st_mode):
                    directories.append(path)
                    continue
                if not stat.S_ISREG(info.st_mode):
                    return None
                relative = path.relative_to(base).as_posix()
                if host == "grok-build" and relative == ".cache-complete":
                    continue
                blob = hashlib.sha1(f"blob {info.st_size}\0".encode())
                with path.open("rb") as stream:
                    for chunk in iter(lambda: stream.read(1024 * 1024), b""):
                        blob.update(chunk)
                files[relative] = ("100755" if info.st_mode & 0o111 else "100644", blob.hexdigest())
    return tree_digest(files)


def restore_references(state):
    # Compare both persisted digests before observation expires local proofs.
    # A conflict identifies neither value as authoritative. Only a fresh
    # release tree can resolve it, even if the local folder is still readable.
    legacy = "references" not in state
    stored = state.get("references", state["proofs"])
    state["references"] = {}
    if not isinstance(stored, dict):
        return
    for host, records in stored.items():
        if not isinstance(records, dict):
            continue
        proofs = state["proofs"].get(host, {})
        references = state["references"][host] = {}
        for name, value in records.items():
            proof = proofs.get(name, {})
            if not isinstance(proof, dict):
                continue
            digest = proof.get("sha256") if legacy else value
            if (name in state["versions"] and isinstance(digest, str)
                    and re.fullmatch("[0-9a-f]{64}", digest) and proof.get("sha256", digest) == digest):
                references[name] = digest


def reference(state, host, name, commit, *, cached):
    # These are properties of a verified release, independent of the current
    # installation, read errors, and the outcome of any other plugin's check.
    references = state.setdefault("references", {}).setdefault(host, {})
    if not cached:
        references[name] = release_digest(host, name, commit)
    return references.get(name)


def package_matches(base, host, digest):
    return digest is not None and digest == local_digest(base, host)


def remember(state, host, selections):
    # Inventory survives releases. Absence from a partial list is not an uninstall.
    inventory = state.setdefault("inventory", {}).setdefault(host, {})
    for name, selection in selections.items():
        if selection == "removed":
            inventory.pop(name, None)
        else:
            inventory[name] = selection
    return inventory


def progress(state, host, selections):
    inventory = remember(state, host, selections)
    return pending_checks(state, host, {**inventory, **selections})


def retained_rejections(records, checks):
    # Rejection belongs to a pending package for the lifetime of the release.
    return {name: {"rejected": record["rejected"]} for name, record in records.items()
            if isinstance(record, dict) and "rejected" in record and checks.get(name) == "pending"}


def pending_checks(state, host, selections):
    # A new observation and a native write expire the same package evidence.
    checks = {name: "pending" if status in {"active", "configured", "verified"} else status
              for name, status in selections.items()}
    state.setdefault("plugins", {})[host] = checks
    previous = state.setdefault("proofs", {}).get(host, {})
    state["proofs"][host] = retained_rejections(previous, checks)
    return checks


def require_no_failures(failures):
    require(not failures, ", ".join(f"{n}: {reason}" for n, reason in failures.items()))


def codex_inventory(expected):
    listing = json.loads(command("codex", "plugin", "list", "-m", NAME, "--json", "--available"))
    rows = {}
    for row in listing["installed"] + listing.get("available", []):
        name = row["name"]
        if name not in expected:
            continue
        require(name not in rows and row["marketplaceName"] == NAME and
                isinstance(row["enabled"], bool) and isinstance(row["installed"], bool) and
                row["marketplaceSource"]["sourceType"] == "git" and
                is_marketplace(row["marketplaceSource"]["source"]), "Unexpected Codex source")
        rows[name] = row
    require(rows, "Waiting for Codex registration")
    return rows


def codex_selection(rows):
    # Only an explicit uninstalled row from --available confirms removal.
    return {name: "removed" if not row["installed"] else "active" if row["enabled"] else "disabled"
            for name, row in rows.items()}


def codex_path(name, version):
    return HOME / ".codex/plugins/cache" / NAME / name / version


def codex_registration(rows):
    return tuple(sorted((name, row["installed"], row["enabled"], row.get("version"),
                         row["marketplaceSource"]["source"]) for name, row in rows.items()))


def inspect_codex(expected, revisions, state, *, cached=False, registered=None):
    if registered is None:
        rows = codex_inventory(expected)
        checks = progress(state, "codex", codex_selection(rows))
        targets = {name: row["version"] for name, row in rows.items() if checks[name] == "pending"}
        result = Inspection(checks, codex_registration(rows), targets)
    else:
        result = registered.recheck(state, "codex")
    for name, version in result.packages.items():
        digest = reference(state, "codex", name, revisions[0], cached=cached)
        try:
            if version == expected[name] and package_matches(codex_path(name, version), "codex", digest):
                result.confirm(state, "codex", name, [version])
        except OSError as error:
            result.fail(name, error)
    return result


def codex(expected, revisions, state):
    def select(current, *, registered=None):
        return inspect_codex(expected, current, state, registered=registered).for_batch()

    def registration():
        return codex_registration(codex_inventory(expected))

    result = select(revisions)
    if result.targets:
        result = decide_update(state, revisions, select, registration)
        if result.targets:
            with native_update(state, revisions[0]):
                command("codex", "plugin", "marketplace", "upgrade", NAME, timeout=900)
            result = select((revisions[0], state["head"]))
    return result.confirmed("Waiting for Codex cache")


def directory_entries(directory):
    # An absent cache is a normal inventory result. Never suppress errors
    # while opening or enumerating an existing directory.
    try:
        entries = os.scandir(directory)
    except FileNotFoundError:
        return
    with entries:
        yield from entries


def grok_inventory(expected):
    inventory, failures = {}, {}
    for name in expected:
        root = GROK_CACHE / name
        try:
            # An installed plugin can have an empty revision directory.
            with os.scandir(root) as entries:
                inventory[name] = sorted(entry.name for entry in entries
                                         if re.fullmatch("[0-9a-f]{40}", entry.name))
        except FileNotFoundError:
            continue
        except OSError as error:
            failures[name] = failure(error)
    return inventory, failures


def grok_evidence(name, revisions, available, digest, rejected):
    """Report matching revisions or a disproved target without changing state."""
    # The desktop follows main. Prefer a validated main over the release.
    # An older copy alone can neither establish nor clear a rejection.
    preferred = next((rev for rev in reversed(revisions) if rev in available), None)
    if rejected and not preferred:
        return [], None
    candidates = [preferred] if preferred else available
    for rev in candidates:
        folder = GROK_CACHE / name / rev
        actual = local_digest(folder, "grok-build")
        if actual != digest:
            if preferred and (actual is not None or folder.exists() or folder.is_symlink()):
                return [], preferred
            return [], None
    return candidates, None


def grok_registration(visible):
    return tuple(sorted((name, tuple(revs)) for name, revs in visible.items()))


def inspect_grok(expected, revisions, state, *, cached=False, registered=None, rejections_only=False):
    # The desktop inventory is local. Rescan it even after an empty observation.
    host = "grok-build"
    visible, failures = grok_inventory(expected)
    checks = progress(state, host, dict.fromkeys(visible, "active"))
    result = Inspection(checks, grok_registration(visible), visible, failures)
    records = state["proofs"][host]
    repairs = []
    for name, available in visible.items():
        record = records.get(name, {})
        if not rejections_only:
            records[name] = record
        if not available:
            continue
        digest = reference(state, host, name, revisions[0], cached=cached)
        if digest is None:
            continue
        rejected = record.get("rejected")
        try:
            matches, mismatch = grok_evidence(name, revisions, available, digest, rejected)
        except OSError as error:
            result.fail(name, error)
            continue
        if mismatch and mismatch != rejected:
            # Persist the rejection before any other interruptible operation.
            record["rejected"] = mismatch
            records[name] = record
            state.get("done", {}).pop(host, None)
            save(state)
        if rejections_only:
            continue
        if matches and rejected and registered is None:
            # Cancel an unnecessary write, but only the stable final check
            # can replace a rejection with a durable positive proof.
            repairs.append(name)
            continue
        record.update(available=available, verified=matches)
        if matches:
            record.pop("rejected", None)
            result.confirm(state, host, name, matches)
    if repairs:
        result.checks = checks.copy()
        for name in repairs:
            result.match(name)
    return result


def grok_source():
    sources = json.loads(command("cursor-agent", "plugin", "marketplace", "list", "--format", "json"))
    matches = [s for s in sources if s.get("name") == NAME]
    require(len(matches) == 1 and matches[0].get("scope") == "user" and
            is_marketplace(matches[0].get("gitUrl")), "Unexpected Grok Build source")
    return matches[0]["gitUrl"]


def grok(expected, revisions, state):
    def registration():
        source = grok_source()
        visible, failures = grok_inventory(expected)
        require_no_failures(failures)
        return source, grok_registration(visible)

    def select(current, *, registered=None):
        # Re-read the desktop directories even when the source was just checked.
        source = grok_source() if registered is None else registered.registration[0]
        result = inspect_grok(expected, current, state).for_batch()
        result.registration = (source, result.registration)
        return result

    result = inspect_grok(expected, revisions, state).for_batch()
    require(result.checks, "No local Grok Build packages")
    if "pending" in result.checks.values():
        require(result.targets, "Waiting for Grok Build desktop cache")
        retry = state.get("grok_retry", {"attempts": 0, "next": 0})
        require(retry["attempts"] < 4, "Grok Build retry limit reached, waiting for desktop cache")
        require(time.time() >= retry["next"], "Waiting for Grok Build desktop cache")
        grok_source()
        result = decide_update(state, revisions, select, registration)
        if result.targets:
            retry["next"] = time.time() + 900 * 2 ** retry["attempts"]
            retry["attempts"] += 1
            state["grok_retry"] = retry
            with native_update(state, revisions[0]):
                command("cursor-agent", "plugin", "marketplace", "update", URL, timeout=600)
            result = inspect_grok(expected, (revisions[0], state["head"]), state)
    return result.confirmed("Grok Build reindexed, waiting for desktop cache")


def configured_opencode(expected):
    config = HOME / ".config/opencode/opencode.json"
    if not config.is_file():
        return None
    document = json.loads(config.read_bytes())
    sources = document.get("plugins") if isinstance(document, dict) else None
    if not isinstance(sources, list) or not all(isinstance(s, str) for s in sources):
        return None
    return {name for name in expected if OPEN_SOURCE + name in sources}


def opencode_listing(expected):
    rows = {}
    for line in command("opencode", "plugin", "list").decode().splitlines():
        parts = line.split()
        if len(parts) == 3 and parts[0] in expected and parts[2] == OPEN_SOURCE + parts[0]:
            name, revision, _ = parts
            # Keep conflicting sources visible, but never let line order pick
            # a revision. Once ambiguous, later duplicates cannot resolve it.
            if name in rows and rows[name] != revision:
                rows[name] = None
            else:
                rows[name] = revision
    return rows


def opencode_rows(expected, configured):
    wanted = set(configured or ())
    # OpenCode can return a non-empty subset while its plugins are registering.
    previous = None
    for attempt in range(4):
        rows = opencode_listing(expected)
        wanted.update(rows)
        stable = rows.keys() >= wanted and (rows == previous or rows.keys() == expected.keys())
        if stable:
            break
        previous = rows
        if attempt < 3:
            time.sleep(2)
    return rows, wanted, stable


def opencode_inventory(expected, state):
    configured = configured_opencode(expected)
    for _ in range(3):
        rows, wanted, stable = opencode_rows(expected, configured)
        current = configured_opencode(expected)
        if configured == current:
            break
        configured = current
    else:
        raise ValueError("Waiting for a stable OpenCode configuration")

    # Only a source previously seen in an explicit configuration can be
    # unregistered this way. A CLI-only installation may have another owner.
    known = state.get("inventory", {}).get("opencode", {})
    selections = {name: "configured" if configured and name in configured else known.get(name, "active")
                  for name in wanted}
    confirmed = stable and configured is not None
    if confirmed:
        # Removing a source immediately drops it from inventory. Repeated
        # observations of the same absence must still mean the same thing.
        previous = state.get("plugins", {}).get("opencode", {})
        configured_before = {n for n, origin in known.items() if origin == "configured"}
        configured_before.update(n for n, status in previous.items() if status == "removed")
        selections.update(dict.fromkeys(configured_before - wanted, "removed"))
    return rows, selections, confirmed and not wanted, configured


class IncompleteCache(ValueError):
    pass


class InvalidLockfile(IncompleteCache):
    pass


def cache_name_matches(entry, name):
    # Use the volume's lookup semantics for case variants. Never follow a
    # symlink or treat denied access as evidence that the package is absent.
    if entry.name == name:
        return True
    if entry.name.casefold() != name.casefold():
        return False
    try:
        requested = Path(entry.path).with_name(name).lstat()
    except FileNotFoundError:
        return False
    return os.path.samestat(requested, entry.stat(follow_symlinks=False))


def opencode_cache_roots():
    # Path.glob can silently omit an inaccessible, newer installation.
    cache = HOME / ".cache/opencode/npm"
    prefix = "git-marketplace-"
    for owner in directory_entries(cache):
        canonical = prefix + owner.name[len(prefix):]
        if not cache_name_matches(owner, canonical) or not owner.is_dir(follow_symlinks=False):
            continue
        for entry in directory_entries(owner.path):
            if entry.name[0].isdigit() and entry.is_dir(follow_symlinks=False):
                yield Path(entry.path)


def matches_opencode_origin(origin, name, revision):
    return (isinstance(origin, str) and f"/{REPO}.git#{revision}" in origin and
            origin.endswith("::path:opencode/" + name))


def opencode_cache():
    cache = []
    for root in opencode_cache_roots():
        try:
            packages = json.loads((root / "package-lock.json").read_bytes())["packages"]
        except (OSError, ValueError, KeyError, TypeError) as error:
            packages = error
        cache.append((root, packages))
    return cache


def opencode_entry(root, packages, name):
    key = "node_modules/" + name
    try:
        if isinstance(packages, Exception):
            raise packages
        entry = packages[key]
        origin = entry["resolved"]
        if not isinstance(origin, str) or not origin or not isinstance(entry["version"], str):
            raise ValueError("Invalid package metadata")
        return entry
    except (OSError, ValueError, KeyError, TypeError) as error:
        # A partial lock can still list unrelated dependencies. The bundle
        # itself must be absent before we can ignore a missing package entry.
        try:
            (root / key).lstat()
        except FileNotFoundError:
            return None
        except PermissionError:
            # Search and enumeration permissions are independent. Only a
            # successful current listing can establish absence when lstat
            # is denied. A previous listing says nothing about a replacement.
            with os.scandir(root / "node_modules") as entries:
                if not any(cache_name_matches(entry, name) for entry in entries):
                    return None
            raise
        if isinstance(error, OSError):
            raise
        raise InvalidLockfile() from error


def opencode_candidates(cache, name, revision):
    if not re.fullmatch("[0-9a-f]{7,40}", revision):
        return []
    candidates = []
    for root, packages in cache:
        folder = root / "node_modules" / name
        entry = opencode_entry(root, packages, name)
        if entry is None or not matches_opencode_origin(entry["resolved"], name, revision):
            continue
        try:
            modified = (folder / "package.json").stat().st_mtime_ns
        except FileNotFoundError as error:
            # The lock still identifies this exact installation. A partial
            # replacement must not make an older checkout authoritative.
            raise IncompleteCache("Missing package manifest") from error
        candidates.append((modified, folder, entry["version"]))
    latest = max((stamp for stamp, _, _ in candidates), default=None)
    return [(folder, version) for stamp, folder, version in candidates if stamp == latest]


def opencode_current(cache, name, revision, expected, digest):
    candidates = opencode_candidates(cache, name, revision)
    if not candidates:
        return False
    matches = [version == expected[name] and package_matches(folder, "opencode", digest)
               for folder, version in candidates]
    if len(matches) > 1 and not all(matches):
        raise IncompleteCache("Ambiguous package copies")
    return all(matches)


def inspect_opencode(expected, revisions, state, *, cached=False, registered=None):
    if registered is None:
        rows, selections, empty, configured = opencode_inventory(expected, state)
        checks = progress(state, "opencode", selections)
        require(checks or empty, "Waiting for OpenCode package activation")
        registration = (configured, tuple(sorted(rows.items())))
        result = Inspection(checks, registration, rows)
    else:
        result = registered.recheck(state, "opencode")
    cache = opencode_cache() if result.packages else []
    for name, revision in result.packages.items():
        if revision is None:
            result.fail(name, ValueError("Conflicting OpenCode revisions"))
            continue
        # Shared release lookup errors must stop the batch before any writes.
        digest = reference(state, "opencode", name, revisions[0], cached=cached)
        try:
            if opencode_current(cache, name, revision, expected, digest):
                result.confirm(state, "opencode", name, [revision])
        except (OSError, IncompleteCache) as error:
            result.fail(name, error)
    return result


def opencode(expected, revisions, state):
    attempted, failures = set(), {}

    def registration():
        rows = opencode_listing(expected)
        return configured_opencode(expected), tuple(sorted(rows.items()))

    def select(current, *, registered=None):
        result = inspect_opencode(expected, current, state, registered=registered)
        failures.update(result.failures)
        for name in attempted | failures.keys():
            result.targets.pop(name, None)
        return result

    result = select(revisions)
    while result.targets:
        result = decide_update(state, revisions, select, registration)
        if not result.targets:
            break
        name = next(iter(result.targets))
        require(configured_opencode(expected) == result.registration[0], "OpenCode configuration changed")
        attempted.add(name)
        with native_update(state, revisions[0]):
            try:
                command("opencode", "plugin", "update", OPEN_SOURCE + name, timeout=1200)
            except (OSError, subprocess.SubprocessError) as error:
                failures[name] = failure(error)
        revisions = (revisions[0], state["head"])
        result = select(revisions)
    require_no_failures(failures)
    return result.confirmed("Waiting for OpenCode package activation")


INSPECT = {"codex": inspect_codex, "opencode": inspect_opencode, "grok-build": inspect_grok}

# Only Grok Build selects a local directory by main. Inspect it last so it
# sees any branch movement verified during the other clients' updates.
HOSTS = {"codex": codex, "opencode": opencode, "grok-build": grok}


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


def invalidate(state, host):
    state.get("done", {}).pop(host, None)
    progress(state, host, {})


def observe(state, head):
    # A fresh download and a cached snapshot use the same local observations.
    # A new main is not a trusted target until its catalog and trees are checked.
    revisions = (state["commit"],)
    if head and head == state.get("head"):
        revisions += (head,)
    unchanged = set()
    for host in HOSTS:
        # Keep observing Grok targets even if a previous outage invalidated
        # every local success. The release references remain valid for this tag.
        if host not in state["done"] and not (host == "grok-build" and state["references"].get(host)):
            continue
        previous = state["plugins"].get(host, {})
        proofs = state["proofs"].get(host, {})
        inspect = INSPECT.get(host)
        try:
            if inspect:
                result = inspect(state["versions"], revisions, state, cached=True)
                require_no_failures(result.failures)
            if (host in state["done"] and previous == state["plugins"].get(host, {})
                    and proofs == state["proofs"].get(host, {})):
                unchanged.add(host)
                continue
        except (OSError, subprocess.SubprocessError, ValueError, KeyError, TypeError):
            pass  # The host refresh will report a persistent error independently.
        invalidate(state, host)
    return unchanged


def complete(state, unchanged):
    # The fast path must be able to check a package that registers during
    # confirmation. Older status files only covered previously active names.
    if unchanged != HOSTS.keys() or state["errors"]:
        return False
    return all(state["versions"].keys() <= state["references"].get(host, {}).keys() for host in HOSTS)


def start_release(state, tag, commit, expected):
    # Keep the existing status fields for readers. Inventory alone outlives
    # the release, while package proofs and retry counters belong to its tag.
    same_release = state.get("tag") == tag
    if "inventory" not in state:
        # Migrate older status files without trusting their success flags.
        for host in HOSTS:
            names = dict.fromkeys(state.get("done", {}).get(host, []), "active")
            for name, status in state.get("plugins", {}).get(host, {}).items():
                names[name] = "active" if status in ("pending", "verified") else status
            remember(state, host, {name: s for name, s in names.items() if name in expected})
    inventory = state.get("inventory", {})
    retry = state.get("grok_retry") if same_release else None
    previous = state.get("grok_cache", {}) if same_release else {}
    state.clear()
    state.update(inventory=inventory, proofs={}, references={}, tag=tag, commit=commit,
                 versions=expected, done={}, errors={}, plugins={})
    if retry:
        state["grok_retry"] = retry
    if previous:
        state["proofs"]["grok-build"] = previous
    for host in inventory:
        progress(state, host, {})


def refresh_hosts(state, expected, unchanged, previous_head):
    commit = state["commit"]
    previous, state["done"] = state["done"], {}
    ready = {}
    refreshed = False

    for name, refresh in HOSTS.items():
        # Grok selects by main and runs last. Re-read the source after the
        # other clients, before inspecting even a partially readable cache.
        if name == "grok-build" and refreshed:
            revalidate_source(state, (commit, state["head"]))

        state["checking"] = name
        save(state)
        try:
            reusable = (not refreshed and name in previous and name in unchanged and
                        (name != "grok-build" or previous_head == state["head"]))
            references = state["references"].get(name, {})
            if reusable and all(release_digest(name, plugin, commit) == digest
                                for plugin, digest in references.items()):
                ready[name] = previous[name]
            else:
                refreshed = True
                ready[name] = refresh(expected, (commit, state["head"]), state)
            state["errors"].pop(name, None)
        except Exception as error:
            state["errors"][name] = failure(error)
        state.pop("checking")
        save(state)
    return ready


def confirm_packages(state, expected, ready, *, cached):
    """Collect clients in host order, validate the source, then verify local bytes."""
    commit = state["commit"]
    current = (commit, state["head"])
    observations = {}
    state["done"] = {}
    # The refresh outcome gates host success, never package observation.
    # A failed or empty inventory can still expose new evidence on either pass.
    for host in HOSTS:
        if host not in INSPECT:
            continue
        pending_checks(state, host, state["plugins"].get(host, {}))
        if not cached:
            try:
                state["references"][host] = {
                    name: release_digest(host, name, commit) for name in expected
                }
            except (OSError, subprocess.SubprocessError, ValueError, KeyError, TypeError) as error:
                # Still observe the installation. Packages without a trusted
                # reference remain pending and cannot acquire a rejection.
                state["errors"].setdefault(host, failure(error))
        try:
            observations[host] = INSPECT[host](expected, current, state, cached=True)
        except Exception as error:
            state["errors"].setdefault(host, failure(error))

    # All CLI discovery and tree downloads must finish before this check.
    # An equivalent main change only affects Grok's directory selection.
    stable = revalidate_source(state, current)
    confirmed = {host: ready[host] for host in HOSTS if host not in INSPECT and host in ready}
    for host in HOSTS:
        if host == "grok-build" and not stable:
            # The new head has matching release trees, but was not stable for
            # this observation. Only disprove targets, never certify a repair.
            state["errors"][host] = "Waiting for a stable Marketplace main"
            inspect_grok(expected, (commit, state["head"]), state, cached=True, rejections_only=True)
            continue
        if host not in observations:
            continue
        observed = observations[host]
        try:
            result = INSPECT[host](expected, current, state, cached=True, registered=observed)
            result.failures.update(observed.failures)
            names = result.confirmed(f"Waiting for {host} packages")
            if host not in state["errors"]:
                confirmed[host] = names
        except Exception as error:
            state["errors"].setdefault(host, failure(error))
    state["done"] = confirmed


def expire_unconfirmed_successes(state):
    # Partial runs cannot supply positive proofs. For a completed host,
    # invalidate only the packages without consistent release evidence.
    changed = False
    for host, checks in state["plugins"].items():
        completed = host in state["done"]
        references = state["references"].get(host, {})
        proofs = state["proofs"].get(host, {})
        expired = {}
        for name, status in checks.items():
            proof = proofs.get(name, {})
            if isinstance(proof, dict):
                if status != "verified" and "sha256" not in proof and not proof.get("verified"):
                    continue
                if (completed and status == "verified" and name in references
                        and proof.get("sha256") == references[name] and "rejected" not in proof):
                    continue
            if status == "verified":
                checks[name] = "pending"
            expired[name] = proofs.pop(name, {})
        if expired:
            state["done"].pop(host, None)
            proofs.update(retained_rejections(expired, checks))
            changed = True
    if changed:
        # A new release may fail to download or the first request may never return.
        save(state)


def update(state):
    # Older agents persisted directory metadata as proof of exclusive ownership.
    state.pop("opencode_owners", None)
    initialized = all(k in state for k in ("inventory", "plugins", "proofs", "versions", "commit"))
    if initialized:
        restore_references(state)
        expire_unconfirmed_successes(state)

    # Take the initial main reading before local discovery. Check the tag and
    # main again at the decision boundary, after potentially slow CLI calls.
    unchanged = None
    try:
        release = api("releases/latest")
        tag = release["tag_name"]
        same_release = state.get("tag") == tag
        if initialized and same_release:
            head = api("commits/main")["sha"]
            unchanged = observe(state, head)
        identity = release_identity(release)
        commit, asset = identity
        if same_release:
            require(state["commit"] == commit, "Marketplace tag moved")
        if unchanged is not None:
            if state.get("asset") != asset:
                for host in unchanged:
                    invalidate(state, host)
                unchanged.clear()
            if head != state.get("head"):
                if "grok-build" in unchanged:
                    invalidate(state, "grok-build")
                    unchanged.remove("grok-build")
            elif not revalidate_source(state, (state["commit"], head), tagged=commit):
                unchanged.discard("grok-build")
            elif complete(state, unchanged):
                confirm_packages(state, state["versions"], state["done"], cached=True)
                return
            save(state)  # Keep negative evidence even if the download is interrupted.
    except (OSError, subprocess.SubprocessError, ValueError, KeyError, TypeError):
        if initialized:
            # Even the first network request may fail while a desktop target
            # is being replaced. Preserve local rejections across the outage.
            if unchanged is None:
                observe(state, state.get("head"))
            for host in HOSTS:
                invalidate(state, host)
        raise

    expected, revisions = snapshot(release, identity=identity)
    if not initialized or not same_release:
        start_release(state, tag, commit, expected)
        unchanged = set()
    state.pop("error", None)
    previous_head = state.get("head")
    state.update(head=revisions[-1], asset=asset)
    # Keep successful host results provisional until the final tag and main
    # checks succeed. Interrupted polls retain inventory and negative evidence.
    try:
        ready = refresh_hosts(state, expected, unchanged, previous_head)
        revalidate_source(state, (commit, state["head"]))
        confirm_packages(state, expected, ready, cached=False)
    except (OSError, subprocess.SubprocessError, ValueError, KeyError, TypeError) as error:
        for host in HOSTS:
            invalidate(state, host)
        state["error"] = failure(error)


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
