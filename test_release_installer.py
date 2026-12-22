"""Exercise the actual installer CLI against local plugin and release fixtures."""
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parent


class InstallerTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.cli = self.root / "release-installer/vendor.py"
        shutil.copytree(ROOT / "release-installer", self.cli.parent)

    def checkout(self, plugin):
        repo = self.root / plugin
        skill = f"{plugin}-install-release"
        scripts = repo / "skills" / skill / "scripts"
        scripts.mkdir(parents=True)
        (repo / "tests").mkdir()
        (repo / ".cursor-plugin").mkdir()
        (repo / ".cursor-plugin/plugin.json").write_text(json.dumps({"name": f"geldmacher-{plugin}"}))
        (repo / "package.json").write_text(json.dumps({
            "scripts": {"install:release": f"node skills/{skill}/scripts/install-release.mjs"}
        }))
        return repo, scripts

    def execute(self, repo, *args, error=None):
        result = subprocess.run([sys.executable, self.cli, repo.name, repo, *args],
                                text=True, capture_output=True)
        if error is None:
            self.assertEqual(result.returncode, 0, result.stderr)
        else:
            self.assertNotEqual(result.returncode, 0)
            self.assertIn(error, result.stderr)
        return result.stderr

    def test_only_explicit_same_repository_pairs_override_main(self):
        def select(body, repo="geldmacher/marketplace", *, error=False):
            event = self.root / "event.json"
            pr = {"head": {"repo": {"full_name": repo}}, "body": body}
            event.write_text(json.dumps({"pull_request": pr} if body is not None else {}))
            result = subprocess.run([sys.executable, self.cli.with_name("source_ref.py"), event, "design"],
                                    text=True, capture_output=True)
            self.assertEqual(result.returncode == 0, not error, result.stderr)
            return result.stdout.splitlines()

        sha = "a" * 40
        marker = f"<!-- installer-source design 45 {sha} -->"
        default = ["ref=main", "expected="]
        self.assertEqual(select(None), default)
        self.assertEqual(select(marker, "someone/fork"), default)
        self.assertEqual(select(marker.replace("design", "workflow")), default)
        self.assertEqual(select(marker), ["ref=refs/pull/45/head", f"expected={sha}"])
        for invalid in [marker.replace(sha, "main"), marker.replace("45", "../other"),
                        marker.replace("design", "unknown"), marker + "\n" + marker]:
            select(invalid, error=True)

    def test_round_trip_preserves_host_and_plugin_differences(self):
        for plugin in ("design", "efficiency", "security", "workflow"):
            with self.subTest(plugin=plugin):
                repo, scripts = self.checkout(plugin)
                self.execute(repo, error="install-release.mjs")
                self.assertFalse((scripts / "install-release.mjs").exists())
                self.execute(repo, "--write")
                self.execute(repo, "--check")
                identity = (scripts / "plugin.mjs").read_text()
                self.assertIn(f'"geldmacher-{plugin}"', identity)
                self.assertIn(f'"geldmacher/{plugin}"', identity)
                self.assertIn(f'"{scripts.parent.name}"', identity)
                self.assertNotIn("MAX_EXPANDED_MIB", identity)
                self.assertNotIn("RELEASE_GATE_FORMAT", identity)
                self.assertIn(f'ALLOW_HOST_AGENTS = {json.dumps(plugin == "design")}', identity)
                self.assertIn("128 * 1024 * 1024", (scripts / "release-archive.mjs").read_text())
                for source in (ROOT / "release-installer/templates").iterdir():
                    self.assertEqual(source.suffix, ".mjs")
                    target = repo / "tests" if source.name.endswith(".test.mjs") else scripts
                    self.assertEqual((target / source.name).read_bytes(), source.read_bytes())

    def test_retired_commands_and_helpers_cannot_return(self):
        repo, scripts = self.checkout("efficiency")
        self.execute(repo, "--write")
        for path in (scripts / "upgrade-from-schema1.mjs", repo / "scripts/install-release-from-repo.mjs",
                     repo / ".agents/skills/install-new-release-from-repo/SKILL.md",
                     repo / ".cursor/commands/install-new-release-from-repo.md",
                     repo / "adapters/release-compat/install-release.mjs"):
            path.parent.mkdir(parents=True, exist_ok=True)
            path.touch()
            self.execute(repo, "--check", error="Unexpected installer entry")
            path.unlink()
            if path.name == "SKILL.md":
                path.parent.rmdir()
        (repo / "package.json").write_text('{"scripts":{"install:release":"node old.mjs"}}')
        self.execute(repo, "--write", error="Expected install:release")

    def test_other_wrappers_aliases_and_npm_lifecycle_hooks_are_rejected(self):
        repo, scripts = self.checkout("workflow")
        self.execute(repo, "--write")
        for name, content in (
            ("scripts/install-release-alternate.mjs", ""),
            ("tools/alternate.mjs", 'import "../skills/install-release/scripts/install-release.mjs";'),
            ("skills/custom-installer/SKILL.md", "Run npm run install:release"),
            (".cursor/commands/install-release-again.md", "Run another installer"),
        ):
            path = repo / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(content)
            self.execute(repo, "--check", error="Unexpected installer entry")
            path.unlink()
        manifest = repo / "package.json"
        original = json.loads(manifest.read_text())
        for alias, command in (
            ("install:release:legacy", "node scripts/alternate.mjs"),
            ("preinstall:release", "node scripts/alternate.mjs"),
            ("postinstall:release", "node scripts/alternate.mjs"),
            ("custom", original["scripts"]["install:release"]),
            ("custom", "npm run install:release"),
        ):
            entry = {**original["scripts"], alias: command}
            manifest.write_text(json.dumps({"scripts": entry}))
            self.execute(repo, "--check", error="Unexpected installer entry")
            self.execute(repo, "--write", error="Unexpected installer entry")
        manifest.write_text(json.dumps(original))
        self.execute(repo, "--check")

    def test_check_reports_all_changes_without_repairing_them(self):
        repo, scripts = self.checkout("security")
        self.execute(repo, "--write")
        test = repo / "tests/release-install.test.mjs"
        test.unlink()
        (scripts / "plugin.mjs").write_bytes(b"wrong identity")
        (scripts / "codex-install.mjs").write_bytes(b"truncated")
        error = self.execute(repo, "--check", error="release-install.test.mjs")
        self.assertIn("plugin.mjs", error)
        self.assertIn("codex-install.mjs", error)
        self.assertFalse(test.exists())
        self.assertEqual((scripts / "plugin.mjs").read_bytes(), b"wrong identity")
        self.execute(repo, "--write")
        self.execute(repo)
        (scripts / "upgrade-from-schema1.mjs").touch()
        self.execute(repo, error="Unexpected installer entry")

    def test_write_rejects_mismatched_repository_and_symlinks_before_changing_files(self):
        repo, scripts = self.checkout("design")
        manifest = repo / ".cursor-plugin/plugin.json"
        original = manifest.read_bytes()
        manifest.write_text('{"name":"geldmacher-security"}')
        self.execute(repo, "--write", error="Expected a geldmacher-design checkout")
        manifest.write_bytes(original)
        (repo / "tests/release-install.test.mjs").symlink_to(manifest)
        self.execute(repo, "--write", error="Unexpected symlink")
        self.assertEqual(manifest.read_bytes(), original)
        self.assertEqual(list(scripts.iterdir()), [])

    def test_released_skill_name_comes_from_the_tagged_source_only(self):
        repo, scripts = self.checkout("workflow")
        self.execute(repo, "--write")
        old = repo / "skills/install-release/scripts"
        old.parent.mkdir()
        shutil.copytree(scripts, old)
        self.execute(repo, "--check", error="Unexpected installer entry")
        subprocess.run(["git", "init", "--quiet"], cwd=repo, check=True)
        subprocess.run(["git", "add", "skills/install-release"], cwd=repo, check=True)
        subprocess.run(["git", "-c", "user.name=Test", "-c", "user.email=test@example.com",
                        "commit", "--quiet", "--no-gpg-sign", "-m", "Released source"], cwd=repo, check=True)
        commit = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=repo, text=True).strip()
        (self.root / "releases.json").write_text(json.dumps({
            "workflow": {"repository": "geldmacher/workflow", "commit": commit}
        }))
        for host in ("codex", "grok-build", "opencode"):
            package = self.root / host / "geldmacher-workflow"
            if host == "opencode":
                package /= "bundle"
            shutil.copytree(old, package / old.relative_to(repo))
        shutil.rmtree(old.parent)
        self.execute(repo, "--check")
        self.execute(repo, "--check-packages")
        catalog = self.root / "releases.json"
        previous = catalog.read_bytes()
        new = json.loads(previous)
        new["workflow"]["provenance_schema"] = 3
        catalog.write_text(json.dumps(new))
        self.execute(repo, "--check-packages", error="Unexpected released installer path")
        catalog.write_bytes(previous)
        shutil.copytree(scripts, package / scripts.relative_to(repo))
        self.execute(repo, "--check-packages", error="Unexpected installer entry")

    def test_current_packages_require_one_skill_and_the_opencode_command(self):
        repo, scripts = self.checkout("workflow")
        self.execute(repo, "--write")
        skill = scripts.parent.name
        subprocess.run(["git", "init", "--quiet"], cwd=repo, check=True)
        subprocess.run(["git", "add", "skills"], cwd=repo, check=True)
        subprocess.run(["git", "-c", "user.name=Test", "-c", "user.email=test@example.com",
                        "commit", "--quiet", "--no-gpg-sign", "-m", "New installer"], cwd=repo, check=True)
        commit = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=repo, text=True).strip()
        (self.root / "releases.json").write_text(json.dumps({
            "workflow": {"repository": "geldmacher/workflow", "commit": commit, "provenance_schema": 3}
        }))
        for host in ("codex", "grok-build", "opencode"):
            package = self.root / host / "geldmacher-workflow"
            if host == "opencode":
                package /= "bundle"
            shutil.copytree(scripts, package / scripts.relative_to(repo))
            doc = package / "skills" / skill / "SKILL.md"
            doc.write_text(f"---\nname: {skill}\n---\n")
        command = package / "commands" / f"{skill}.md"
        command.parent.mkdir()
        command.write_text(f"Load the `{skill}` skill.")
        self.execute(repo, "--check-packages")
        command.write_text("Load the `install-release` skill.")
        self.execute(repo, "--check-packages", error="Unexpected release command")
        doc.write_text("name: install-release")
        self.execute(repo, "--check-packages", error="Unexpected release skill name")

    def test_package_checks_follow_the_release_commit_even_when_main_moves(self):
        repo, scripts = self.checkout("efficiency")
        self.execute(repo, "--write")
        bridge = scripts / "upgrade-from-schema1.mjs"
        bridge.write_bytes(b"released compatibility script")

        def git(*args):
            return subprocess.check_output(["git", "-C", repo, *args], text=True).strip()

        git("init", "--quiet")
        adapter = repo / "adapters/release-compat/install-release.mjs"
        adapter.parent.mkdir(parents=True)
        adapter.write_bytes(b"released adapter")
        git("add", "skills", "adapters")
        git("-c", "user.name=Test", "-c", "user.email=test@example.com",
            "commit", "--quiet", "--no-gpg-sign", "-m", "Released installer")
        record = {"repository": "geldmacher/efficiency", "commit": git("rev-parse", "HEAD")}
        (self.root / "releases.json").write_text(json.dumps({"efficiency": record}))
        packages = []
        for host in ("codex", "grok-build", "opencode"):
            target = self.root / host / "geldmacher-efficiency"
            if host == "opencode":
                target /= "bundle"
            directory = target / scripts.relative_to(repo)
            shutil.copytree(scripts, directory)
            packages.append(directory)
            if host != "opencode":
                redirect = target / "skills/install-new-release-from-repo/scripts/install-release.mjs"
                redirect.parent.mkdir(parents=True)
                shutil.copyfile(adapter, redirect)
        (scripts / "install-release.mjs").write_bytes(b"future source change")
        git("-c", "user.name=Test", "-c", "user.email=test@example.com",
            "commit", "--quiet", "--no-gpg-sign", "-am", "Prepare next version")
        self.execute(repo, "--check-packages")
        for directory in packages:
            package = directory.parents[2]
            for name in ("skills/install-new-release-from-repo/SKILL.md",
                         "commands/install-release-alternate.md", "scripts/install-release-other.mjs"):
                extra = package / name
                extra.parent.mkdir(parents=True, exist_ok=True)
                extra.write_text("obsolete")
                self.execute(repo, "--check-packages", error="Unexpected installer entry")
                extra.unlink()
        self.execute(repo, "--check-packages")
        redirect.write_bytes(b"wrong redirect")
        self.execute(repo, "--check-packages", error="install-new-release-from-repo")
        shutil.copyfile(adapter, redirect)
        for directory in packages:
            (directory / bridge.name).write_bytes(b"wrong version")
        error = self.execute(repo, "--check-packages", error=bridge.name)
        for directory in packages:
            self.assertIn(str(directory), error)
        (packages[0] / "extra.mjs").touch()
        self.execute(repo, "--check-packages", error="Unexpected installer entry")
