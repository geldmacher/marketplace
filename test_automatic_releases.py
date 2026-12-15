import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

import local_updates as local
import publish_marketplace as pub
from sync_marketplace import INDEX, InvalidRelease, json_bytes, sha256, synchronize
from test_sync_marketplace import make_release

COMMIT = "d" * 40


def release(tag, **extra):
    return {"tag_name": tag, "draft": False, "prerelease": False, **extra}


def asset(data):
    return {"name": "releases.json", "size": len(data), "state": "uploaded", "digest": "sha256:" + sha256(data)}


class PublisherTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        synchronize(self.root, make_release)
        self.data = (self.root / INDEX).read_bytes()

    def test_stable_backlog_is_sorted_and_deduplicated(self):
        items = [release(t) for t in ("v1.0.10", "v1.0.2", "v1.0.2", "v1.0.0", "v0.9.4", "v1.1.0-beta")]
        items.extend([release("v1.0.3", draft=True), release("v1.0.4", prerelease=True)])
        self.assertEqual(pub.pending(items, "v1.0.0"), ["v1.0.2", "v1.0.10"])

    def test_one_snapshot_per_version_and_no_changes_to_invalid_plugin(self):
        snapshots = []
        def sources(repo):
            if repo.endswith("/design"):
                return [release("v1.2.0"), release("v1.1.0")]
            return [release("v1.1.0")] if repo.endswith("/workflow") else []

        def fetch(name, path, tag):
            if name == "workflow":
                raise InvalidRelease("incomplete")
            return make_release(name, path, tag)

        def record(root, **kwargs):
            snapshots.append(json.loads((root / INDEX).read_bytes()))

        with patch.dict(os.environ, GITHUB_EVENT_NAME="schedule"), patch.object(pub, "publish", record), \
                patch.object(pub, "releases", sources), patch.object(pub, "fetch_release", fetch), \
                patch.object(pub, "commit_catalog", return_value=True) as commit:
            with self.assertRaisesRegex(InvalidRelease, "workflow"):
                pub.run(self.root)
        self.assertEqual(commit.call_count, 2)
        self.assertEqual([s["design"]["tag"] for s in snapshots], ["v1.0.0", "v1.1.0", "v1.2.0"])
        self.assertTrue(all(s["workflow"]["tag"] == "v1.0.0" for s in snapshots))

    def test_publication_retry_resumes_draft_and_no_op_never_republishes(self):
        entries = []
        calls = []

        def github(*args):
            if args[0] == "api":
                if "/git/ref/" in args[1]:
                    return json_bytes({"object": {"type": "commit", "sha": COMMIT}})
                return json_bytes(entries[0])
            verb = args[1]
            calls.append(verb)
            if verb == "create":
                entries.append(release(args[2], draft=True, name=args[args.index("--title") + 1],
                                       target_commitish=COMMIT, assets=[], html_url="example"))
            elif verb == "upload":
                if calls.count(verb) == 1:
                    raise OSError("interrupted upload")
                entries[0]["assets"] = [asset(self.data)]
            elif verb == "view":
                return json_bytes({"isDraft": True, "targetCommitish": COMMIT, "assets": entries[0]["assets"]})
            elif verb == "edit":
                entries[0]["draft"] = False
            elif verb == "download":
                return self.data
            else:
                self.fail(args)

        with patch.object(pub, "git", side_effect=lambda op, *a: {"log": COMMIT, "show": "1700000000"}.get(op, "")), \
                patch.object(pub, "releases", return_value=entries), patch.object(pub, "gh", github), \
                patch.object(pub, "verify_existing_snapshot") as verify:
            with self.assertRaisesRegex(OSError, "interrupted"):
                pub.publish(self.root, imported=True)
            pub.publish(self.root)
            pub.publish(self.root)
            verify.assert_called_once()
            self.assertEqual(calls, ["create", "upload", "upload", "view", "edit", "download", "download"])
            entries[0]["assets"][0]["digest"] = "sha256:wrong"
            with self.assertRaises(InvalidRelease):
                pub.publish(self.root)
            entries[0]["target_commitish"] = "a" * 40
            with self.assertRaises(InvalidRelease):
                pub.publish(self.root)
            self.assertEqual(calls.count("edit"), 1)

    def test_recovery_rechecks_upstream_and_packaged_bytes(self):
        records = json.loads(self.data)
        with patch.object(pub, "fetch_release", make_release):
            pub.verify_existing_snapshot(self.root, records)
            (self.root / "opencode/geldmacher-design/index.mjs").write_text("changed")
            with self.assertRaisesRegex(InvalidRelease, "files differ"):
                pub.verify_existing_snapshot(self.root, records)

    def test_no_release_after_failed_push(self):
        with patch.dict(os.environ, GITHUB_EVENT_NAME="schedule"), \
                patch.object(pub, "releases", return_value=[release("v2.0.0")]), \
                patch.object(pub, "fetch_release", make_release), patch.object(pub, "publish") as publish, \
                patch.object(pub, "commit_catalog", side_effect=OSError("rejected")):
            with self.assertRaises(OSError):
                pub.run(self.root)
            publish.assert_called_once_with(self.root)


class LocalTests(unittest.TestCase):
    def test_release_must_match_tag_and_main_packages(self):
        data = json_bytes({k: {"tag": "v1.0.0", "repository": "geldmacher/" + k} for k in pub.SOURCES})
        info = release("v2026.12.15.dddddddddddd", target_commitish=COMMIT, assets=[asset(data)])
        ref = {"object": {"sha": COMMIT, "type": "commit"}}
        with patch.object(local, "api", side_effect=[ref, {"sha": "a" * 40},
                {"tree": [{"path": "codex", "sha": "c"}]}, {"tree": [{"path": "codex", "sha": "d"}]},
                ref, ref, {"sha": COMMIT}]), patch.object(local, "command", return_value=data), \
                patch.object(local, "manifest", return_value=data):
            with self.assertRaisesRegex(ValueError, "matching host packages"):
                local.snapshot(info)
            with self.assertRaisesRegex(ValueError, "checksum"):
                local.snapshot({**info, "assets": [asset(b"wrong")]})
            self.assertEqual(local.snapshot(info)[0]["geldmacher-security"], "1.0.0")

    def test_successful_hosts_not_repeated_and_later_release_rechecks(self):
        state = {}
        first = Mock(return_value=["a"])
        retry = Mock(side_effect=[OSError(), ["b"], ["b"]])
        info = release("v2026.12.15")
        with patch.object(local, "HOSTS", {"a": first, "b": retry}), patch.object(local, "save"), \
                patch.object(local, "api", return_value=info), \
                patch.object(local, "snapshot", return_value=({}, (COMMIT, COMMIT))):
            local.update(state)
            self.assertEqual(state["errors"], {"b": "OSError"})
            local.update(state)
            local.update(state)
            self.assertEqual(state["errors"], {})
            first.assert_called_once()
            self.assertEqual(retry.call_count, 2)
            info["tag_name"] = "v2026.12.16"
            local.update(state)
            self.assertEqual(first.call_count, 2)

    def test_only_exact_opencode_sources_are_updated(self):
        name = "geldmacher-design"
        def cli(*args, **kwargs):
            if "list" in args:
                rev = COMMIT[:7] if updated else "aaaaaaa"
                return (f"{name} {rev} {local.OPEN_SOURCE}{name}\n"
                        "geldmacher-security aaaaaaa github:someone/else\n").encode()
            updated.append(args)
        updated = []
        with patch.object(local, "command", cli), patch.object(local, "HOME", Path("/nonexistent")):
            local.opencode({name: "1.0.0", "geldmacher-security": "1.0.0"}, (COMMIT,), {})
        self.assertEqual(updated, [("opencode", "plugin", "update", local.OPEN_SOURCE + name)])

    def test_unrelated_codex_and_grok_sources_are_never_modified(self):
        with patch.object(local, "command", return_value=json_bytes({"installed": [{
                "name": "geldmacher-design", "enabled": True, "installed": True, "marketplaceName": local.NAME,
                "marketplaceSource": {"sourceType": "git", "source": "https://example.com/other"}
        }]})) as cmd:
            with self.assertRaises(ValueError):
                local.codex({"geldmacher-design": "1.0.0"}, (COMMIT,), {})
            cmd.assert_called_once()
        with tempfile.TemporaryDirectory() as home, patch.object(local, "GROK_CACHE", Path(home)), \
                patch.object(local, "command", return_value=json_bytes([{"name": local.NAME, "scope": "team"}])) as cmd:
            (Path(home) / "geldmacher-design").mkdir()
            with self.assertRaises(ValueError):
                local.grok({"geldmacher-design": "1.0.0"}, (COMMIT,), {})
            cmd.assert_called_once()
