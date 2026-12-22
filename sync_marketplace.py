"""Verify and mirror the latest stable Geldmacher plugin releases."""

import hashlib
import io
import json
import re
import shutil
import stat
import subprocess
import tempfile
import unicodedata
from pathlib import Path
from zipfile import BadZipFile, ZipFile


SOURCES = ("workflow", "design", "efficiency", "security")
from opencode_packages import package as opencode_package

HOSTS = {"cursor": "grok-build", "codex": "codex", "opencode": "opencode"}
CATALOG = "geldmacher-marketplace"
INDEX = Path("releases.json")
VERSION = re.compile(r"v(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)")
SHA256 = re.compile(r"[0-9a-f]{64}")
MAX_ARCHIVE = 64 * 1024 * 1024
MAX_CONTENT = 128 * 1024 * 1024
MAX_FILES = 4000


class InvalidRelease(ValueError):
    pass


def require(condition, message):
    if not condition:
        raise InvalidRelease(message)


def version(tag):
    match = VERSION.fullmatch(tag) if isinstance(tag, str) else None
    require(match, "expected a stable vMAJOR.MINOR.PATCH tag")
    return tuple(map(int, match.groups()))


def json_bytes(value):
    return (json.dumps(value, ensure_ascii=False, sort_keys=True, indent=2) + "\n").encode()


def write_json(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(json_bytes(value))


def no_duplicate_keys(pairs):
    result = {}
    for key, value in pairs:
        require(key not in result, "duplicate JSON object key")
        result[key] = value
    return result


def load_json(contents):
    return json.loads(contents, object_pairs_hook=no_duplicate_keys)


def sha256(contents):
    return hashlib.sha256(contents).hexdigest()


def read_limited(path, limit):
    with path.open("rb") as file:
        contents = file.read(limit + 1)
    require(len(contents) <= limit, f"asset exceeds size limit: {path.name}")
    return contents


def gh(*args):
    return subprocess.check_output(("gh", *args), timeout=180)


def fetch_release(source, download, requested_tag=None):
    repo = f"geldmacher/{source}"
    plugin = f"geldmacher-{source}"
    endpoint = "latest"
    if requested_tag is not None:
        version(requested_tag)
        endpoint = f"tags/{requested_tag}"
    release = load_json(gh("api", f"repos/{repo}/releases/{endpoint}"))
    tag = release["tag_name"]
    require(requested_tag is None or tag == requested_tag, "unexpected release tag")
    version(tag)
    require(release["draft"] is False and release["prerelease"] is False, "release must be published and stable")
    names = ["SHA256SUMS", "provenance.json", "RELEASE_NOTES.md", *(f"{plugin}-{host}-{tag}.zip" for host in HOSTS)]
    for name in names:
        assets = [asset for asset in release["assets"] if asset["name"] == name]
        url = f"https://github.com/{repo}/releases/download/{tag}/{name}"
        limit = MAX_ARCHIVE if name.endswith(".zip") else 1024 * 1024
        require(len(assets) == 1 and assets[0]["browser_download_url"] == url, f"missing or ambiguous asset: {name}")
        require(0 < assets[0]["size"] <= limit, f"invalid asset size: {name}")
    ref = load_json(gh("api", f"repos/{repo}/git/ref/tags/{tag}"))["object"]
    commit = ref["sha"]
    require(ref["type"] == "commit" and re.fullmatch(r"[0-9a-f]{40}", commit), "release tag must bind a commit")
    tree = load_json(gh("api", f"repos/{repo}/git/commits/{commit}"))["tree"]["sha"]
    gh("release", "download", tag, "--repo", repo, "--dir", str(download), *(
        arg for name in names for arg in ("--pattern", name)
    ))
    return tag, commit, tree


def archive_files(archive, plugin, host, release_version, file_count):
    files = {}
    spelling = {}
    listed = set()
    parents = set()
    total = 0
    with ZipFile(io.BytesIO(archive)) as zip_file:
        members = zip_file.infolist()
        require(0 < len(members) <= MAX_FILES, "invalid number of ZIP entries")
        for info in members:
            name = info.orig_filename
            directory = info.is_dir()
            parts = (name[:-1] if directory else name).split("/")
            require(parts[0] == plugin and (len(parts) > 1 or directory), "ZIP entry is outside the expected plugin root")
            require(all(part and part not in {".", ".."} and part.casefold() != ".git" for part in parts),
                    "ZIP entry has an unsafe path component")
            require(not re.search(r'[\\:<>"|?*\x00-\x1f\x7f]', name)
                    and not any(part.endswith((".", " ")) for part in parts), "ZIP entry has an unsafe filename")
            mode = info.external_attr >> 16
            require(stat.S_IFMT(mode) in {0, stat.S_IFDIR if directory else stat.S_IFREG}, "ZIP entry has an unsafe type")
            require(mode & 0o7000 == 0, "ZIP entry has special permissions")
            path = Path(*parts[1:])
            require(path not in listed and not any(parent in files for parent in path.parents)
                    and (directory or path not in parents), "conflicting ZIP entry")
            listed.add(path)
            parents.update(path.parents)
            for entry in (path, *path.parents):
                key = unicodedata.normalize("NFC", entry.as_posix()).casefold()
                require(spelling.setdefault(key, entry) == entry, "colliding ZIP filenames")
            if directory:
                require(info.file_size == 0, "ZIP directory contains file data")
                continue
            total += info.file_size
            require(total <= MAX_CONTENT, "expanded ZIP exceeds size limit")
            with zip_file.open(info) as file:
                contents = file.read(info.file_size + 1)
            require(len(contents) == info.file_size, "ZIP entry size differs")
            files[path] = (contents, 0o755 if mode & 0o111 else 0o644)
    require(len(files) == file_count, "ZIP file count differs from provenance")
    manifest_path = Path(f".{host}-plugin/plugin.json")
    require(manifest_path in files, "ZIP lacks the platform manifest")
    manifest = load_json(files[manifest_path][0])
    require(manifest["name"] == plugin and manifest["version"] == release_version, "platform manifest identity differs")
    return files


def content_sha256(files):
    """Hash the unwrapped release tree before host-specific Marketplace transformations."""
    digest = hashlib.sha256()
    for path, (contents, mode) in sorted(files.items(), key=lambda item: item[0].as_posix().encode("utf-8")):
        digest.update(f"{path.as_posix()}\0{mode:03o}\0{sha256(contents)}\n".encode("utf-8"))
    return digest.hexdigest()


def verify_release(source, tag, commit, tree, download):
    version(tag)
    plugin = f"geldmacher-{source}"
    sums = read_limited(download / "SHA256SUMS", 1024 * 1024).decode().splitlines()

    def checked(name, limit):
        matches = [line[:64] for line in sums if line[64:] == f"  {name}"]
        require(len(matches) == 1 and SHA256.fullmatch(matches[0]), f"invalid checksum entry: {name}")
        contents = read_limited(download / name, limit)
        require(sha256(contents) == matches[0], f"SHA-256 mismatch: {name}")
        return contents

    provenance = load_json(checked("provenance.json", 1024 * 1024))
    receipt = provenance.pop("receipt_sha256")
    require(receipt == sha256(json_bytes(provenance)), "provenance receipt differs")
    require(set(provenance) == {"kind", "plugin", "published_assets", "release_gate", "release_notes_sha256",
                                "repository", "schema", "source", "tag", "targets", "version"},
            "unexpected provenance fields")
    require(type(provenance["schema"]) is int and provenance["schema"] == 3 and provenance["kind"] == "github-release-provenance"
            and provenance["plugin"] == plugin and provenance["repository"] == f"geldmacher/{source}"
            and provenance["tag"] == tag and provenance["version"] == tag[1:], "provenance identity differs")
    origin = provenance["source"]
    require(origin == {"clean": True, "commit_sha": commit, "tree_sha": tree} and origin["clean"] is True,
            "provenance source differs from the tagged tree")
    require(provenance["release_gate"] == {"commands": ["npm run release-check", "git diff --check"],
                                           "result": "passed"}, "invalid release gate")
    require(set(provenance["targets"]) == set(HOSTS), "unexpected release targets")
    assets = ["provenance.json", "RELEASE_NOTES.md", *(f"{plugin}-{host}-{tag}.zip" for host in HOSTS)]
    require(sorted(provenance["published_assets"]) == sorted([*assets, "SHA256SUMS"]), "unexpected release assets")
    require(len(sums) == len(assets), "unexpected checksum inventory")
    require(sha256(checked("RELEASE_NOTES.md", 1024 * 1024)) == provenance["release_notes_sha256"],
            "release notes differ from provenance")
    record = {"repository": f"geldmacher/{source}", "tag": tag, "commit": commit,
              "provenance_schema": provenance["schema"], "targets": {}}
    packages = {}
    for host, directory in HOSTS.items():
        target = provenance["targets"][host]
        name = f"{plugin}-{host}-{tag}.zip"
        require(set(target) == {"archive", "archive_sha256", "content_sha256", "file_count", "root_directory"}
                and SHA256.fullmatch(target["content_sha256"]), "invalid target metadata")
        require(target["archive"] == name and target["root_directory"] == plugin, "archive identity differs")
        require(type(target["file_count"]) is int and 0 < target["file_count"] <= MAX_FILES, "invalid manifest file count")
        contents = checked(name, MAX_ARCHIVE)
        checksum = sha256(contents)
        require(target["archive_sha256"] == checksum, "archive checksum differs from provenance")
        files = archive_files(contents, plugin, host, tag[1:], target["file_count"])
        require(content_sha256(files) == target["content_sha256"], f"{host} release content differs from provenance")
        packages[directory] = opencode_package(plugin, tag[1:], files) if host == "opencode" else files
        record["targets"][directory] = {"archive": name, "sha256": checksum}
    return record, packages


def publish_packages(root, source, packages):
    plugin = f"geldmacher-{source}"
    with tempfile.TemporaryDirectory(dir=root) as temporary:
        stage = Path(temporary)
        for directory, files in packages.items():
            staged = stage / directory
            for path, (contents, mode) in files.items():
                target = staged / path
                target.parent.mkdir(parents=True, exist_ok=True)
                with target.open("xb") as file:
                    file.write(contents)
                target.chmod(mode)
        changed = []
        try:
            for directory in packages:
                target = root / directory / plugin
                target.parent.mkdir(parents=True, exist_ok=True)
                backup = stage / f"previous-{directory}"
                if target.exists():
                    target.rename(backup)
                changed.append((target, backup))
                (stage / directory).rename(target)
        except OSError:
            for target, backup in reversed(changed):
                if target.exists():
                    shutil.rmtree(target)
                if backup.exists():
                    backup.rename(target)
            raise


def security_guard_needs_refresh(root, package):
    manifest = Path("package.json")
    if load_json(package[manifest][0]).get("securityGuard") is not True:
        return False
    installed = root / "opencode" / "geldmacher-security"
    for path in (manifest, Path("index.mjs")):
        current = installed / path
        if not current.is_file() or current.read_bytes() != package[path][0]:
            return True
    return False


def host_catalogs():
    names = [f"geldmacher-{source}" for source in SOURCES]
    return {
        Path(".cursor-plugin/marketplace.json"): {
            "name": CATALOG, "owner": {"name": "Geldmacher"},
            "plugins": [{"name": name, "source": f"grok-build/{name}"} for name in names],
        },
        Path(".agents/plugins/marketplace.json"): {
            "name": CATALOG, "interface": {"displayName": "Geldmacher Marketplace"},
            "plugins": [{"name": name, "source": {"source": "local", "path": f"./codex/{name}"},
                         "policy": {"installation": "AVAILABLE", "authentication": "ON_INSTALL"},
                         "category": "Productivity"} for name in names],
        },
    }


def write_catalogs(root):
    for path, catalog in host_catalogs().items():
        write_json(root / path, catalog)


def verify_catalogs(root):
    for path, catalog in host_catalogs().items():
        file = root / path
        require(file.is_file() and not file.is_symlink() and file.read_bytes() == json_bytes(catalog),
                f"missing or incorrect host catalog: {path}")
        for plugin in catalog["plugins"]:
            source = plugin["source"]
            package = root / (source if isinstance(source, str) else source["path"])
            require(package.is_dir() and not package.is_symlink(), f"missing catalog package: {package}")


def synchronize(root, fetch=fetch_release, sources=SOURCES):
    index = root / INDEX
    previous = load_json(index.read_bytes()) if index.exists() else {}
    records = dict(previous)
    failures = []
    with tempfile.TemporaryDirectory() as temporary:
        downloads = Path(temporary)
        for source in sources:
            require(source in SOURCES, "unknown plugin")
            download = downloads / source
            download.mkdir()
            try:
                tag, commit, tree = fetch(source, download)
                old = records.get(source)
                if old and version(tag) < version(old["tag"]):
                    raise InvalidRelease("latest release would downgrade the marketplace")
                record, packages = verify_release(source, tag, commit, tree, download)
                if old and tag == old["tag"]:
                    previous_record = {**record, "targets": {
                        host: record["targets"][host] for host in old["targets"]
                    }}
                    require(old == previous_record, "assets or tag of an already imported release differ")
                    if old == record:
                        if source == "security" and security_guard_needs_refresh(root, packages["opencode"]):
                            publish_packages(root, source, {"opencode": packages["opencode"]})
                            print(f"{source}: refreshed the OpenCode guard for {tag}")
                        else:
                            print(f"{source}: {tag} already current")
                        continue
            except (ValueError, KeyError, TypeError, BadZipFile, OSError,
                    json.JSONDecodeError, subprocess.SubprocessError) as error:
                failures.append(source)
                message = str(error).strip().partition("\n")[0] or type(error).__name__
                print(f"{source}: {message}")
                continue
            publish_packages(root, source, packages)
            records[source] = record
            print(f"{source}: verified and staged {tag} ({commit})")

    if set(records) != set(SOURCES):
        # Keep the first published snapshot complete.
        for source in records.keys() - previous.keys():
            for directory in HOSTS.values():
                shutil.rmtree(root / directory / f"geldmacher-{source}")
        return 1
    write_json(index, records)
    write_catalogs(root)
    return 2 if failures else 0


if __name__ == "__main__":
    raise SystemExit(synchronize(Path(__file__).resolve().parent))
