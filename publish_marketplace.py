"""Import stable plugin releases one at a time and publish matching catalog snapshots."""

import os
import subprocess
import tempfile
from pathlib import Path
from datetime import datetime, timezone

from sync_marketplace import (
    INDEX, SOURCES, VERSION, fetch_release, gh, load_json, require, sha256,
    synchronize, verify_catalogs, verify_release, version,
)

REPO = "geldmacher/marketplace"
PATHS = (str(INDEX), ".cursor-plugin/marketplace.json", ".agents/plugins/marketplace.json",
         "grok-build", "codex", "opencode")


def git(*args):
    return subprocess.check_output(("git", *args), timeout=300).decode().strip()


def releases(repo):
    pages = load_json(gh("api", "--paginate", "--slurp", f"repos/{repo}/releases?per_page=100"))
    return [release for page in pages for release in page]


def pending(items, current):
    tags = {item["tag_name"] for item in items if not item["draft"] and not item["prerelease"]
            and VERSION.fullmatch(item["tag_name"]) and version(item["tag_name"]) > version(current)}
    return sorted(tags, key=version)


def check_asset(release, data):
    assets = release["assets"]
    require(len(assets) == 1 and assets[0]["name"] == str(INDEX)
            and assets[0]["state"] == "uploaded" and assets[0]["size"] == len(data)
            and assets[0]["digest"] == "sha256:" + sha256(data), "unexpected Marketplace release asset")


def verify_existing_snapshot(root, records):
    """Recover a missing release only from packages that still match their upstream proof."""
    verify_catalogs(root)
    for source in SOURCES:
        with tempfile.TemporaryDirectory() as directory:
            download = Path(directory)
            tag, commit, tree = fetch_release(source, download, records[source]["tag"])
            record, packages = verify_release(source, tag, commit, tree, download)
            require(record == records[source], f"{source} release differs from the catalog")
            for host, files in packages.items():
                base = root / host / f"geldmacher-{source}"
                paths = {p.relative_to(base) for p in base.rglob("*") if p.is_file()}
                require(paths == set(files) and all(
                    (base / path).read_bytes() == contents for path, (contents, _) in files.items()
                ), f"{source} {host} files differ from the verified release")


def publish(root, *, imported=False):
    verify_catalogs(root)
    data = (root / INDEX).read_bytes()
    records = load_json(data)
    require(set(records) == set(SOURCES), "incomplete catalog")
    commit = git("log", "-1", "--first-parent", "--format=%H", "--", *PATHS)
    require(commit and not git("status", "--porcelain", "--", *PATHS), "uncommitted catalog")
    timestamp = int(git("show", "-s", "--format=%ct", commit))
    day = datetime.fromtimestamp(timestamp, timezone.utc).strftime("%Y.%m.%d")
    tag = f"v{day}.{commit[:12]}"
    title = f"Geldmacher Marketplace {tag[1:]}"
    entries = releases(REPO)
    matches = [r for r in entries if r["tag_name"] == tag or
               (r["target_commitish"] == commit and not r["draft"] and not r["prerelease"])]
    require(len(matches) <= 1, "ambiguous release for snapshot")
    existing = matches[0] if matches else None
    if existing:
        require(existing["target_commitish"] == commit and not existing["prerelease"],
                "Marketplace release points at another snapshot")
        tag = existing["tag_name"]
    if not existing or existing["draft"]:
        if not imported:
            verify_existing_snapshot(root, records)
        require(not git("ls-remote", "--tags", "origin", f"refs/tags/{tag}"), "tag already exists")
        if existing:
            require(existing["name"] == title, "unrecognized draft")
        else:
            notes = "\n".join(f"- [{s.title()} {records[s]['tag']}](https://github.com/geldmacher/{s}"
                              f"/releases/tag/{records[s]['tag']})" for s in SOURCES)
            gh("release", "create", tag, "--repo", REPO, "--draft", "--target", commit,
               "--title", title, "--notes", f"Verified packages for Grok Build, Codex and OpenCode.\n\n{notes}")
        if not existing or not existing["assets"]:
            gh("release", "upload", tag, str(INDEX), "--repo", REPO)
        draft = load_json(gh("release", "view", tag, "--repo", REPO,
                             "--json", "assets,isDraft,targetCommitish"))
        require(draft["isDraft"] and draft["targetCommitish"] == commit, "draft target changed")
        check_asset(draft, data)
        gh("release", "edit", tag, "--repo", REPO, "--draft=false", "--latest")
    ref = load_json(gh("api", f"repos/{REPO}/git/ref/tags/{tag}"))["object"]
    require(ref["type"] == "commit" and ref["sha"] == commit, "Marketplace tag differs")
    published = load_json(gh("api", f"repos/{REPO}/releases/tags/{tag}"))
    require(not published["draft"] and not published["prerelease"], "unpublished snapshot")
    check_asset(published, data)
    actual = gh("release", "download", tag, "--repo", REPO, "--pattern", str(INDEX), "--output", "-")
    require(actual == data, "downloaded catalog differs")
    print(f"Verified {published['html_url']} at {commit}", flush=True)


def commit_catalog():
    git("add", "--", *PATHS)
    if not git("diff", "--cached", "--name-only"):
        return False
    git("commit", "-m", "Synchronize released plugin packages")
    git("push", "origin", "HEAD:main")
    return True


def run(root):
    # Finish a prior push before advancing to another version. Code-only merges keep the same snapshot.
    if not (root / INDEX).exists():
        require(synchronize(root) == 0 and commit_catalog(), "initial import failed")
        publish(root, imported=True)
        return
    publish(root)
    failures = []
    for source in SOURCES:
        record = load_json((root / INDEX).read_bytes())[source]
        current = record["tag"]
        try:
            tags = pending(releases(f"geldmacher/{source}"), current)
        except (ValueError, KeyError, TypeError, OSError, subprocess.SubprocessError):
            failures.append(source)
            continue
        # Notifications use workflow_dispatch too. Never re-import an untouched pre-transition package.
        if not tags and record.get("provenance_schema") == 3 and os.environ.get("GITHUB_EVENT_NAME") == "workflow_dispatch":
            tags = [current]  # Retain integrity checks and same-version adapter repairs on explicit sync.
        for tag in tags:
            def fetch(name, directory):
                return fetch_release(name, directory, tag)

            if synchronize(root, fetch, sources=(source,)):
                failures.append(source)
                # Advancing this source would hide the failed version from pending() on retry.
                break
            if commit_catalog():
                publish(root, imported=True)
    require(not failures, "could not synchronize " + ", ".join(failures))


if __name__ == "__main__":
    require(os.environ.get("GITHUB_REPOSITORY") == REPO and os.environ.get("GITHUB_REF") == "refs/heads/main"
            and os.environ.get("GITHUB_EVENT_NAME") in {"push", "workflow_dispatch", "schedule"},
            "publication requires the Marketplace main workflow")
    run(Path.cwd())
