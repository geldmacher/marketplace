import io
import json
import stat
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from zipfile import ZipFile, ZipInfo

from opencode_packages import SECURITY_GUARD, SECURITY_MANIFEST, package as opencode_package
from sync_marketplace import (
    HOSTS, INDEX, MAX_ARCHIVE, MAX_CONTENT, MAX_FILES, SOURCES, InvalidRelease, archive_files, content_sha256,
    json_bytes, sha256, synchronize, verify_release,
)


COMMIT = "a" * 40
TREE = "b" * 40


def zip_bytes(plugin, host, release_version, extra=None, *, security_guard=False):
    data = io.BytesIO()
    with ZipFile(data, "w") as archive:
        manifest = {"name": plugin, "version": release_version}
        if security_guard:
            manifest["securityGuard"] = True
            archive.writestr(ZipInfo(f"{plugin}/{SECURITY_GUARD}"), "Packaged guard.")
        archive.writestr(ZipInfo(f"{plugin}/.{host}-plugin/plugin.json"), json_bytes(manifest))
        if host == "opencode":
            archive.writestr(ZipInfo(f"{plugin}/skills/example/SKILL.md"),
                             "---\nname: example\ndescription: Example.\ndisable-model-invocation: true\n---\n\nRead [reference](reference.md).\n")
            archive.writestr(ZipInfo(f"{plugin}/skills/example/reference.md"), "Reference")
            archive.writestr(ZipInfo(f"{plugin}/commands/example.md"),
                             '---\ndescription: "Example."\n---\n\nLoad the `example` skill.\n')
        if extra is not None:
            archive.writestr(extra, "invalid file")
    return data.getvalue()


def declare_uncompressed_size(archive, name, size):
    """Rewrite one central-directory uncompressed size without storing that many bytes."""
    raw = bytearray(archive)
    signature = b"PK\x01\x02"
    encoded = name.encode()
    start = 0
    while True:
        index = raw.find(signature, start)
        if index < 0:
            raise AssertionError(f"missing central directory entry: {name}")
        name_length = int.from_bytes(raw[index + 28:index + 30], "little")
        if raw[index + 46:index + 46 + name_length] == encoded:
            raw[index + 24:index + 28] = size.to_bytes(4, "little")
            return bytes(raw)
        start = index + 4


def make_release(source, directory, tag="v1.0.0", *, security_guard=False, schema=3, gate=None, wrong_hash_for=None):
    plugin = f"geldmacher-{source}"
    provenance = {
        "schema": schema, "kind": "github-release-provenance", "plugin": plugin,
        "repository": f"geldmacher/{source}", "tag": tag, "version": tag[1:],
        "source": {"clean": True, "commit_sha": COMMIT, "tree_sha": TREE},
        "release_gate": gate or {"commands": ["npm run release-check", "git diff --check"], "result": "passed"}, "targets": {},
    }
    assets = {"RELEASE_NOTES.md": b"Verified notes"}
    provenance["release_notes_sha256"] = sha256(assets["RELEASE_NOTES.md"])
    for host in HOSTS:
        name = f"{plugin}-{host}-{tag}.zip"
        declare_guard = security_guard and source == "security" and host == "opencode"
        contents = zip_bytes(plugin, host, tag[1:], security_guard=declare_guard)
        assets[name] = contents
        count = (4 if host == "opencode" else 1) + int(declare_guard)
        files = archive_files(contents, plugin, host, tag[1:], count)
        provenance["targets"][host] = {
            "archive": name, "archive_sha256": sha256(contents), "root_directory": plugin,
            "content_sha256": "c" * 64 if host == wrong_hash_for else content_sha256(files), "file_count": count,
        }
    provenance["published_assets"] = [*assets, "provenance.json", "SHA256SUMS"]
    provenance["receipt_sha256"] = sha256(json_bytes(provenance))
    assets["provenance.json"] = json_bytes(provenance)
    for name, contents in assets.items():
        (directory / name).write_bytes(contents)
    (directory / "SHA256SUMS").write_text("".join(f"{sha256(contents)}  {name}\n" for name, contents in assets.items()))
    return tag, COMMIT, TREE


class MarketplaceTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)

    def test_native_opencode_selection_overrides_portable_frontmatter(self):
        skill = Path("skills/example/SKILL.md")
        for flag, disabled in (("true", "true"), ("false", "false")):
            with self.subTest(flag=flag):
                header = f"""---
name: example
description: Example.
disable-model-invocation: {disabled}
metadata:
  opencode/autoinvoke: {flag}
---

Reference.
"""
                files = opencode_package("geldmacher-workflow", "1.0.0", {skill: (header.encode(), 0o644)})
                inventory = json.loads(files[Path("inventory.json")][0])
                self.assertEqual(inventory[0]["autoinvoke"], flag == "true")

    def test_only_declared_security_releases_enable_the_open_code_guard(self):
        skill = Path("skills/example/SKILL.md")
        for plugin, declared, enabled in (
            ("geldmacher-security", False, False),
            ("geldmacher-security", True, True),
            ("geldmacher-workflow", True, False),
        ):
            with self.subTest(plugin=plugin, declared=declared):
                manifest = {"name": plugin}
                if declared:
                    manifest["securityGuard"] = True
                files = {
                    SECURITY_MANIFEST: (json_bytes(manifest), 0o644),
                    SECURITY_GUARD: (b"Packaged guard.", 0o644),
                    skill: (b"---\nname: example\ndescription: Example.\n---\n", 0o644),
                }
                wrapped = opencode_package(plugin, "1.0.0", files)
                self.assertEqual("securityGuard" in json.loads(wrapped[Path("package.json")][0]), enabled)
                self.assertEqual(wrapped[Path("bundle") / SECURITY_GUARD][0], b"Packaged guard.")
                if enabled:
                    del files[SECURITY_GUARD]
                    with self.assertRaisesRegex(ValueError, "guard text is missing"):
                        opencode_package(plugin, "1.0.0", files)

    def test_import_and_repeat_does_not_change_the_snapshot(self):
        self.assertEqual(synchronize(self.root, make_release), 0)
        self.assertEqual(set(json.loads((self.root / INDEX).read_bytes())), set(SOURCES))
        files = {path.relative_to(self.root): path.read_bytes() for path in self.root.rglob("*") if path.is_file()}
        self.assertEqual(len(json.loads(files[Path(".cursor-plugin/marketplace.json")])["plugins"]), 4)
        self.assertEqual(len(json.loads(files[Path(".agents/plugins/marketplace.json")])["plugins"]), 4)
        package = Path("opencode/geldmacher-workflow")
        self.assertEqual(json.loads(files[package / "package.json"])["version"], "1.0.0")
        self.assertEqual(json.loads(files[package / "inventory.json"]),
                         [{"name": "example", "description": "Example.", "command": True, "autoinvoke": False}])
        self.assertEqual(files[package / "bundle/skills/example/reference.md"], b"Reference")
        self.assertEqual(synchronize(self.root, make_release), 0)
        self.assertEqual(files, {path.relative_to(self.root): path.read_bytes() for path in self.root.rglob("*") if path.is_file()})

    def test_repairs_the_open_code_guard_for_an_already_verified_tag(self):
        manifest = Path("package.json")
        entrypoint = Path("index.mjs")

        def guarded_release(source, directory):
            return make_release(source, directory, security_guard=True)

        def legacy_wrapper(plugin, version, files):
            packaged = opencode_package(plugin, version, files)
            if plugin == "geldmacher-security":
                previous = json.loads(packaged[manifest][0])
                del previous["securityGuard"]
                packaged[manifest] = json_bytes(previous), 0o644
                packaged[entrypoint] = b"// Legacy adapter without the guard", 0o644
            return packaged

        with patch("sync_marketplace.opencode_package", side_effect=legacy_wrapper):
            self.assertEqual(synchronize(self.root, guarded_release), 0)
        installed = self.root / "opencode/geldmacher-security"
        self.assertNotIn("securityGuard", json.loads((installed / manifest).read_bytes()))
        before = {path: path.read_bytes() for path in self.root.rglob("*") if path.is_file()}

        self.assertEqual(synchronize(self.root, make_release), 2)
        self.assertEqual(before, {path: path.read_bytes() for path in before})
        self.assertEqual(synchronize(self.root, guarded_release), 0)
        self.assertIs(json.loads((installed / manifest).read_bytes())["securityGuard"], True)
        self.assertEqual((installed / entrypoint).read_bytes(), Path(__file__).with_name("opencode_adapter.mjs").read_bytes())
        self.assertEqual(before.keys(), {path for path in self.root.rglob("*") if path.is_file()})
        self.assertEqual({path for path, data in before.items() if path.read_bytes() != data},
                         {installed / manifest, installed / entrypoint})

        with patch("sync_marketplace.publish_packages") as publish:
            self.assertEqual(synchronize(self.root, guarded_release), 0)
            publish.assert_not_called()

    def test_release_content_matches_the_shared_utf8_vector(self):
        files = {
            Path("a/file"): (b"\x00\xff", 0o755), Path("a.md"): (b"", 0o644), Path("I.md"): (b"I", 0o644),
            Path("Z.md"): (b"Z", 0o644), Path("İ.md"): (b"i", 0o644), Path("ico.md"): (b"icon", 0o644),
        }
        expected = "5e0b65d01f6aa02690eb26bf493d78dc4051d87deecc5506d692c8adc5e5c452"
        self.assertEqual(content_sha256(files), expected)
        for replacement in ((b"\x00\xff", 0o644), (b"edited", 0o755)):
            self.assertNotEqual(content_sha256({**files, Path("a/file"): replacement}), expected)

    def test_wrong_content_hash_with_valid_archive_receipt_and_sums_preserves_snapshot(self):
        for host in HOSTS:
            with self.subTest(host=host), self.assertRaisesRegex(InvalidRelease, f"{host} release content"):
                args = make_release("design", self.root, wrong_hash_for=host)
                verify_release("design", *args, self.root)

        self.assertEqual(synchronize(self.root, make_release), 0)

        def snapshot():
            return {path: path.read_bytes() for path in self.root.rglob("*") if path.is_file()}

        before = snapshot()
        self.assertEqual(synchronize(self.root, lambda source, download:
                                     make_release(source, download, "v1.1.0", wrong_hash_for="opencode")), 2)
        self.assertEqual(snapshot(), before)

    def test_invalid_archive_preserves_its_pair_while_valid_plugin_advances(self):
        self.assertEqual(synchronize(self.root, make_release), 0)

        def fetch(source, download):
            result = make_release(source, download, "v1.1.0")
            if source == "security":
                (download / "geldmacher-security-opencode-v1.1.0.zip").write_bytes(b"corrupt")
            return result

        self.assertEqual(synchronize(self.root, fetch), 2)
        records = json.loads((self.root / INDEX).read_bytes())
        self.assertEqual(records["security"]["tag"], "v1.0.0")
        self.assertEqual(records["efficiency"]["tag"], "v1.1.0")
        self.assertEqual(json.loads((self.root / "grok-build/geldmacher-security/.cursor-plugin/plugin.json").read_bytes())["version"], "1.0.0")
        self.assertEqual(json.loads((self.root / "opencode/geldmacher-security/package.json").read_bytes())["version"], "1.0.0")

    def test_missing_platform_keeps_the_first_catalog_unpublished(self):
        def fetch(source, download):
            result = make_release(source, download)
            if source == "design":
                (download / "geldmacher-design-codex-v1.0.0.zip").unlink()
            return result

        self.assertEqual(synchronize(self.root, fetch), 1)
        self.assertFalse((self.root / INDEX).exists())
        self.assertFalse(any((self.root / "grok-build").iterdir()))

    def test_only_complete_schema_three_releases_are_imported(self):
        for schema in (1, 2, "3", 3.0, 4):
            with self.subTest(schema=schema), self.assertRaisesRegex(InvalidRelease, "identity"):
                verify_release("workflow", *make_release("workflow", self.root, schema=schema), self.root)
        for gate in ({"command": "npm run release-check", "result": "passed"},
                     {"commands": ["npm run release-check"], "result": "passed"},
                     {"commands": ["npm run release-check", "git diff --check"], "result": "failed"}):
            with self.subTest(gate=gate), self.assertRaisesRegex(InvalidRelease, "release gate"):
                verify_release("design", *make_release("design", self.root, gate=gate), self.root)
        args = make_release("design", self.root)
        (self.root / "RELEASE_NOTES.md").write_bytes(b"edited")
        with self.assertRaisesRegex(InvalidRelease, "SHA-256 mismatch"):
            verify_release("design", *args, self.root)

    def test_shared_content_limit_accepts_boundary_and_rejects_one_byte_over(self):
        self.assertEqual(MAX_ARCHIVE, 64 * 1024 * 1024)
        self.assertEqual(MAX_CONTENT, 128 * 1024 * 1024)
        self.assertEqual(MAX_FILES, 4000)

        plugin = "geldmacher-design"
        release_version = "0.32.0"
        manifest_name = f"{plugin}/.cursor-plugin/plugin.json"
        payload_name = f"{plugin}/payload.bin"
        manifest = json_bytes({"name": plugin, "version": release_version})

        def build(payload):
            data = io.BytesIO()
            with ZipFile(data, "w") as archive:
                archive.writestr(ZipInfo(manifest_name), manifest)
                archive.writestr(payload_name, payload)
            return data.getvalue()

        accepted = build(b"\0" * (MAX_CONTENT - len(manifest)))
        files = archive_files(accepted, plugin, "cursor", release_version, 2)
        self.assertEqual(len(files[Path("payload.bin")][0]), MAX_CONTENT - len(manifest))

        declared = MAX_CONTENT - len(manifest) + 1
        oversized = declare_uncompressed_size(build(b"\0"), payload_name, declared)
        with self.assertRaisesRegex(InvalidRelease, "expanded ZIP exceeds size limit"):
            archive_files(oversized, plugin, "cursor", release_version, 2)

    def test_refuses_path_escape_and_symbolic_link(self):
        plugin = "geldmacher-security"
        with self.assertRaises(InvalidRelease):
            archive_files(zip_bytes(plugin, "cursor", "1.0.0", f"{plugin}/../outside"), plugin, "cursor", "1.0.0", 2)
        data = io.BytesIO()
        linked = ZipInfo(f"{plugin}/link")
        linked.create_system = 3
        linked.external_attr = (stat.S_IFLNK | 0o777) << 16
        with ZipFile(data, "w") as archive:
            archive.writestr(linked, "outside")
        with self.assertRaises(InvalidRelease):
            archive_files(data.getvalue(), plugin, "cursor", "1.0.0", 1)


if __name__ == "__main__":
    unittest.main()
