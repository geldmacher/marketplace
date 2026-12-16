import json
import os
import plistlib
import shlex
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


REPO = Path(__file__).resolve().parent


class InstallationTests(unittest.TestCase):
    def test_codex_registration_includes_the_catalog_and_every_plugin(self):
        guide = (REPO / "README.md").read_text().replace("\\\n", " ")
        commands = [shlex.split(line) for line in guide.splitlines()
                    if line.startswith("codex plugin marketplace add ")]
        self.assertEqual(len(commands), 1)
        command = commands[0]
        self.assertEqual(command[:5], ["codex", "plugin", "marketplace", "add", "geldmacher/marketplace"])
        self.assertEqual(command[5::2], ["--sparse", "--sparse"])
        paths = command[6::2]
        self.assertCountEqual(paths, [".agents/plugins", "codex"])

        catalog = Path(".agents/plugins/marketplace.json")
        self.assertIn(str(catalog.parent), paths)
        plugins = json.loads((REPO / catalog).read_bytes())["plugins"]
        self.assertCountEqual([p["name"] for p in plugins], [
            "geldmacher-design", "geldmacher-efficiency", "geldmacher-security", "geldmacher-workflow",
        ])
        for plugin in plugins:
            with self.subTest(plugin=plugin["name"]):
                package = Path(plugin["source"]["path"])
                self.assertIn(str(package.parent), paths)
                manifest = REPO / package / ".codex-plugin/plugin.json"
                self.assertEqual(json.loads(manifest.read_bytes())["name"], plugin["name"])

    def test_existing_codex_source_uses_the_same_sparse_paths(self):
        guide = (REPO / "README.md").read_text()
        migration = guide.split("### Existing Codex marketplace", 1)[1].split("\n## ", 1)[0]
        self.assertIn("[marketplaces.geldmacher-marketplace]", migration)
        settings = [line for line in migration.splitlines() if line.startswith("sparse_paths = ")]
        self.assertEqual(len(settings), 1)
        self.assertCountEqual(json.loads(settings[0].split("=", 1)[1]), [".agents/plugins", "codex"])
        upgrades = [shlex.split(line) for line in migration.splitlines()
                    if line.startswith("codex plugin marketplace upgrade")]
        self.assertEqual(upgrades, [["codex", "plugin", "marketplace", "upgrade", "geldmacher-marketplace"]])

    def test_agent_installs_with_standard_scheduling_and_preserves_existing_setup(self):
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            label = "de.geldmacher.marketplace-update"
            root = home / "Library/Application Support/Geldmacher/Marketplace"
            plist = home / "Library/LaunchAgents" / (label + ".plist")
            config = home / ".codex/config.toml"
            config.parent.mkdir()
            config.write_text(
                '[marketplaces.geldmacher-marketplace]\nsource_type = "git"\n'
                'source = "https://github.com/geldmacher/marketplace.git"\n'
                'sparse_paths = [".agents/plugins", "codex", "docs"]\n'
                '[marketplaces.other]\nsource = "elsewhere"\n'
                '[plugins."geldmacher-design@geldmacher-marketplace"]\nenabled = false\n'
            )
            original = config.read_bytes()

            # Exercise the actual install command without contacting the user's launchd.
            launchctl = home / "launchctl"
            launchctl.write_text('#!/bin/sh\nprintf "%s\\n" "$@" >> "$HOME/bootstrap.log"\n')
            launchctl.chmod(0o755)
            env = {"HOME": str(home), "PATH": str(home), "CODEX_HOME": str(config.parent)}
            install = [sys.executable, "-I", str(REPO / "local_updates.py"), "install"]
            subprocess.run(install, env=env, cwd=home, check=True)
            job = plistlib.loads(plist.read_bytes())
            self.assertEqual(job["Label"], label)
            self.assertEqual(job["ProcessType"], "Standard")
            self.assertIs(job["RunAtLoad"], True)
            self.assertEqual(job["StartInterval"], 900)
            self.assertEqual(job["WorkingDirectory"], str(root))
            script = root / "local_updates.py"
            self.assertEqual(job["ProgramArguments"], [sys.executable, "-I", str(script)])
            self.assertEqual(script.read_bytes(), (REPO / "local_updates.py").read_bytes())

            script.write_text("# existing installation\n")
            retry = subprocess.run(install, env=env, cwd=home, capture_output=True)
            self.assertNotEqual(retry.returncode, 0)
            self.assertIn(b"Agent already installed", retry.stderr)
            self.assertEqual(script.read_text(), "# existing installation\n")
            self.assertEqual(plistlib.loads(plist.read_bytes()), job)
            self.assertEqual(config.read_bytes(), original)
            self.assertEqual((home / "bootstrap.log").read_text().splitlines(),
                             ["bootstrap", f"gui/{os.getuid()}", str(plist)])
