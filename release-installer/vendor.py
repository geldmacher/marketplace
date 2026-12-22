"""Check or update the shared GitHub release installer in a plugin source checkout."""
import argparse
import json
import os
import re
import subprocess
from pathlib import Path

HERE = Path(__file__).resolve().parent
SKILLS = {plugin: f"{plugin}-install-release" for plugin in ("design", "efficiency", "security", "workflow")}
TEST = Path("tests/release-install.test.mjs")
MODULES = ("codex-install.mjs", "install-release.mjs", "opencode-config.mjs",
           "release-archive.mjs", "release-format.mjs")
OBSOLETE = (
    "scripts/install-release-from-repo.mjs",
    ".agents/skills/install-new-release-from-repo",
    ".cursor/commands/install-new-release-from-repo.md",
    "adapters/release-compat/install-release.mjs",
    "skills/install-new-release-from-repo",
    "commands/install-new-release-from-repo.md",
)


def scripts(plugin):
    return Path("skills") / SKILLS[plugin] / "scripts"


def template(plugin):
    folder = scripts(plugin)
    files = {folder / name: (HERE / "templates" / name).read_bytes() for name in MODULES}
    design = plugin == "design"
    files[folder / "plugin.mjs"] = (
        f'export const PLUGIN_NAME = "geldmacher-{plugin}";\n'
        f'export const EXPECTED_REPOSITORY = "geldmacher/{plugin}";\n'
        f'export const RELEASE_SKILL = "{SKILLS[plugin]}";\n'
        f'export const ALLOW_HOST_AGENTS = {json.dumps(design)};\n'
    ).encode()
    files[TEST] = (HERE / "templates" / TEST.name).read_bytes()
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


# Inspect declared commands and executable entry points. Never load plugin code.
INSTALLER_NAME = re.compile(r"(?:install|upgrade)[\w.:-]*release|release[\w.:-]*(?:install|upgrade)|upgrade-from-schema", re.I)
INSTALLER_CALL = re.compile(rb"install-release\.mjs|install:release\b", re.I)


def check_entrypoints(root, skill, *, package=False, redirect=None):
    allowed = {
        Path("skills") / skill / "SKILL.md",
        Path("skills") / skill / "agents/openai.yaml",
    }
    if package:
        allowed.add(Path("commands") / f"{skill}.md")
    else:
        allowed.add(Path("targets/codex/skills") / skill / "agents/openai.yaml")
    if redirect is not None:
        allowed.add(redirect)

    def fail(error):
        raise error

    for directory, folders, files in os.walk(root, onerror=fail):
        base = Path(directory).relative_to(root)
        if base == Path("."):
            folders[:] = [f for f in folders if f not in {".git", ".build", "node_modules", ".tests", "tests"}]
        if base == Path("skills") / skill / "scripts":
            # Checked separately against the template or the exact published Git tree.
            folders.clear()
            continue
        for name in files + [f for f in folders if (root / base / f).is_symlink()]:
            relative = base / name
            path = root / relative
            if relative in allowed and not path.is_symlink():
                continue
            if INSTALLER_NAME.search(relative.as_posix()):
                raise ValueError(f"Unexpected installer entry: {path}")
            if path.suffix in {".mjs", ".js", ".cjs", ".ts", ".sh", ".py"} or (
                    path.suffix == ".md" and ("commands" in relative.parts or name == "SKILL.md")):
                if not path.is_symlink() and path.is_file() and INSTALLER_CALL.search(path.read_bytes()):
                    raise ValueError(f"Unexpected installer entry: {path}")


def check_inventory(root, folder, expected):
    allowed = {p.name for p in expected if p.parent == folder}
    for path in (root / folder).iterdir():
        if path.name not in allowed or path.is_symlink() or not path.is_file():
            raise ValueError(f"Unexpected installer entry: {path}")


def vendor(repository, plugin, *, write=False):
    manifest = regular_path(repository, Path(".cursor-plugin/plugin.json"))
    if json.loads(manifest.read_bytes())["name"] != f"geldmacher-{plugin}":
        raise ValueError(f"Expected a geldmacher-{plugin} checkout at {repository}")
    expected = template(plugin)
    changes = differences(repository, expected)
    check_inventory(repository, scripts(plugin), expected)
    package = json.loads(regular_path(repository, Path("package.json")).read_bytes())
    command = f"node {scripts(plugin).as_posix()}/install-release.mjs"
    if package["scripts"].get("install:release") != command:
        raise ValueError(f"Expected install:release to run {command}")
    for name, value in package["scripts"].items():
        if name != "install:release" and (INSTALLER_NAME.search(name) or INSTALLER_NAME.search(value)):
            raise ValueError(f"Unexpected installer entry: package.json scripts.{name}")
    check_entrypoints(repository, SKILLS[plugin])
    for obsolete in OBSOLETE:
        path = repository
        for part in Path(obsolete).parts:
            path /= part
            if path.is_symlink() or (path == repository / obsolete and path.exists()):
                raise ValueError(f"Unexpected installer entry: {path}")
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

    paths = git("ls-tree", "-r", "-z", "--name-only", commit, "--", "skills").split(b"\0")
    installers = [Path(p.decode()) for p in paths if re.fullmatch(rb"skills/[^/]+/scripts/install-release\.mjs", p)]
    if len(installers) != 1:
        raise ValueError(f"Expected exactly one released installer for {plugin} at {commit}")
    folder = installers[0].parent
    skill = folder.parent.name
    current_format = record.get("provenance_schema") == 3
    if current_format and folder != scripts(plugin):
        raise ValueError(f"Unexpected released installer path: {folder}")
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

    # Earlier Codex and Grok Build packages included one additional redirect.
    # It is valid only when the exact released commit supplies that adapter.
    adapter = "adapters/release-compat/install-release.mjs"
    redirect = Path("skills/install-new-release-from-repo/scripts/install-release.mjs")
    legacy = git("ls-tree", "-z", commit, "--", adapter)
    if legacy and current_format:
        raise ValueError(f"Unexpected released installer entry: {adapter}")
    if legacy and not legacy.startswith((b"100644 blob ", b"100755 blob ")):
        raise ValueError(f"Unexpected released installer entry: {adapter}")
    changes = {}
    for host in ("codex", "grok-build", "opencode"):
        package = root / host / f"geldmacher-{plugin}"
        if host == "opencode":
            package /= "bundle"
        if current_format:
            skill_doc = regular_path(package, folder.parent / "SKILL.md")
            if not re.search(rf"^name: {re.escape(skill)}$", skill_doc.read_text(), re.MULTILINE):
                raise ValueError(f"Unexpected release skill name: {skill_doc}")
            if host == "opencode":
                command = regular_path(package, Path("commands") / f"{skill}.md")
                if f"`{skill}`" not in command.read_text():
                    raise ValueError(f"Unexpected release command: {command}")
        changes.update(differences(package, expected))
        check_inventory(package, folder, expected)
        path = regular_path(package, redirect)
        released_redirect = redirect if legacy and host != "opencode" else None
        check_entrypoints(package, skill, package=True, redirect=released_redirect)
        if released_redirect:
            changes.update(differences(package, {redirect: git("show", f"{commit}:{adapter}")}))
        elif path.exists():
            raise ValueError(f"Unexpected installer entry: {path}")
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
