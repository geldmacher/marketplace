"""Check or update the shared GitHub release installer in a plugin source checkout."""
import argparse
import json
import re
import subprocess
from pathlib import Path

HERE = Path(__file__).resolve().parent
SKILLS = {
    "design": "design-install-release",
    "efficiency": "efficiency-install-release",
    "security": "security-install-release",
    "workflow": "install-release",
}
TEST = Path("tests/release-install.test.mjs")
MODULES = ("codex-install.mjs", "install-release.mjs", "opencode-config.mjs",
           "release-archive.mjs.in", "release-format.mjs.in")


def render(name, plugin):
    data = (HERE / "templates" / name).read_bytes()
    if not name.endswith(".in"):
        return data
    # Each variant file has exactly one small Design-specific section.
    markers = (b"{{design}}\n", b"{{default}}\n", b"{{end}}\n")
    if any(data.count(marker) != 1 for marker in markers):
        raise ValueError(f"Invalid variant markers in {name}")
    before, variants = data.split(markers[0])
    design, rest = variants.split(markers[1])
    default, after = rest.split(markers[2])
    return before + (design if plugin == "design" else default) + after


def scripts(plugin):
    return Path("skills") / SKILLS[plugin] / "scripts"


def template(plugin):
    folder = scripts(plugin)
    files = {folder / name.removesuffix(".in"): render(name, plugin) for name in MODULES}
    files[folder / "plugin.mjs"] = (
        f'export const PLUGIN_NAME = "geldmacher-{plugin}";\n'
        f'export const EXPECTED_REPOSITORY = "geldmacher/{plugin}";\n'
        f'export const RELEASE_SKILL = "{SKILLS[plugin]}";\n'
    ).encode()
    files[TEST] = render(TEST.name + ".in", plugin)
    return files


def regular_path(root, relative):
    path = root
    for part in relative.parts:
        path /= part
        if path.is_symlink():
            raise ValueError(f"Unexpected symlink: {path}")
    if path.exists() and not path.is_file():
        raise ValueError(f"Expected a regular file: {path}")
    return path


def differences(root, expected):
    changes = {}
    for relative, data in expected.items():
        path = regular_path(root, relative)
        if not path.exists() or path.read_bytes() != data:
            changes[path] = data
    return changes


def check_inventory(root, plugin, expected, *, source=False):
    folder = scripts(plugin)
    allowed = {p.name for p in expected if p.parent == folder}
    if source and plugin == "efficiency":
        # Owned by Efficiency, outside the shared installer.
        allowed.add("upgrade-from-schema1.mjs")
    for path in (root / folder).iterdir():
        if path.name not in allowed or path.is_symlink() or not path.is_file():
            raise ValueError(f"Unexpected installer entry: {path}")


def vendor(repository, plugin, *, write=False):
    manifest = regular_path(repository, Path(".cursor-plugin/plugin.json"))
    if json.loads(manifest.read_bytes())["name"] != f"geldmacher-{plugin}":
        raise ValueError(f"Expected a geldmacher-{plugin} checkout at {repository}")
    expected = template(plugin)
    changes = differences(repository, expected)
    check_inventory(repository, plugin, expected, source=True)
    if write:
        # Validate all destinations before replacing any file.
        for path in changes:
            if not path.parent.is_dir():
                raise ValueError(f"Missing directory: {path.parent}")
        for path, data in changes.items():
            path.write_bytes(data)
        return differences(repository, expected)
    return changes


def check_packages(root, repository, plugin):
    """Read the released source tree without switching the plugin's branch."""
    record = json.loads((root / "releases.json").read_bytes())[plugin]
    commit = record["commit"]
    if record["repository"] != f"geldmacher/{plugin}" or not re.fullmatch("[0-9a-f]{40}", commit):
        raise ValueError(f"Invalid release source for {plugin}")

    def git(*args):
        return subprocess.check_output(["git", "-C", repository, *args])

    folder = scripts(plugin)
    entries = git("ls-tree", "-z", f"{commit}:{folder.as_posix()}").split(b"\0")
    expected = {}
    for entry in filter(None, entries):
        metadata, name = entry.split(b"\t", 1)
        mode, kind, oid = metadata.split()
        if kind != b"blob" or mode not in (b"100644", b"100755"):
            raise ValueError(f"Unexpected released installer entry: {name!r}")
        expected[folder / name.decode()] = git("cat-file", "blob", oid.decode())
    if folder / "install-release.mjs" not in expected:
        raise ValueError(f"No installer for {plugin} at {commit}")

    changes = {}
    for host in ("codex", "grok-build", "opencode"):
        package = root / host / f"geldmacher-{plugin}"
        if host == "opencode":
            package /= "bundle"
        changes.update(differences(package, expected))
        check_inventory(package, plugin, expected)
    return changes


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("plugin", choices=SKILLS)
    parser.add_argument("repository", type=Path)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--check", action="store_true", help="compare source files with the template (default)")
    mode.add_argument("--write", action="store_true", help="update managed files in the source checkout")
    mode.add_argument("--check-packages", action="store_true", help="compare the three packages with releases.json")
    args = parser.parse_args()
    try:
        if args.check_packages:
            changes = check_packages(HERE.parent, args.repository, args.plugin)
        else:
            changes = vendor(args.repository, args.plugin, write=args.write)
    except (OSError, KeyError, ValueError, subprocess.CalledProcessError) as error:
        raise SystemExit(f"{args.plugin}: {error}") from error
    if changes:
        raise SystemExit("\n".join(f"Installer differs or is missing: {path}" for path in changes))
    print(f"{args.plugin}: {'packages' if args.check_packages else 'source and test'} match")


if __name__ == "__main__":
    main()
