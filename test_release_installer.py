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
        skill = "install-release" if plugin == "workflow" else f"{plugin}-install-release"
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
                limit = 160 if plugin == "design" else 128
                self.assertIn(f"MAX_EXPANDED_MIB = {limit};", identity)
                gate = "commands" if plugin == "design" else "command"
                self.assertIn(f'RELEASE_GATE_FORMAT = "{gate}"', identity)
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
