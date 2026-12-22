import base64
import hashlib
import json
import os
import shutil
import subprocess
import tempfile
import unittest
from contextlib import ExitStack, contextmanager, nullcontext
from itertools import product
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

    def test_dispatch_preserves_existing_packages_and_stops_unverifiable_recovery(self):
        records = json.loads(self.data)
        for record in records.values():
            record.pop("provenance_schema")
        (self.root / INDEX).write_bytes(json_bytes(records))
        updated = "workflow"
        def releases(repo):
            return [release("v1.1.0")] if repo.endswith("/" + updated) else []

        with patch.dict(os.environ, GITHUB_EVENT_NAME="workflow_dispatch"), \
                patch.object(pub, "releases", releases), patch.object(pub, "publish"), \
                patch.object(pub, "fetch_release", side_effect=make_release) as fetch, \
                patch.object(pub, "commit_catalog", return_value=True):
            pub.run(self.root)
        self.assertEqual([call.args[0] for call in fetch.call_args_list], [updated])
        mixed = json.loads((self.root / INDEX).read_bytes())
        self.assertEqual(mixed[updated]["provenance_schema"], 3)
        for name in set(records) - {updated}:
            self.assertEqual(mixed[name], records[name])

        def fetch_mixed(name, path, tag):
            return make_release(name, path, tag, schema=3 if name == updated else 2)

        with patch.object(pub, "fetch_release", fetch_mixed), patch.object(pub, "gh") as cli:
            with self.assertRaisesRegex(InvalidRelease, "provenance identity"):
                pub.verify_existing_snapshot(self.root, mixed)
            cli.assert_not_called()
        self.assertEqual(json.loads((self.root / INDEX).read_bytes()), mixed)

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

    def test_timeout_keeps_the_same_plugins_backlog_for_the_next_run(self):
        self.check_failed_import(TimeoutError("temporary download failure"))

    def test_errors_without_messages_do_not_block_other_plugins(self):
        for error in (TimeoutError(), OSError()):
            with self.subTest(error=type(error).__name__):
                self.check_failed_import(error)

    def check_failed_import(self, error):
        for blocked in pub.SOURCES:
            with self.subTest(source=blocked), tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                self.assertEqual(synchronize(root, make_release), 0)
                other = next(s for s in pub.SOURCES if s != blocked)
                attempts, promotions = [], []

                def releases(repo):
                    if repo == "geldmacher/" + blocked:
                        return [release("v1.2.0"), release("v1.1.0")]
                    return [release("v1.1.0")] if repo == "geldmacher/" + other else []

                def fetch(name, path, tag):
                    if name == blocked:
                        attempts.append(tag)
                        if len(attempts) == 1:
                            raise error
                    return make_release(name, path, tag)

                def record(folder, imported=False):
                    if imported:
                        catalog = json.loads((folder / INDEX).read_bytes())
                        promotions.append((catalog[blocked]["tag"], catalog[other]["tag"]))

                with patch.dict(os.environ, GITHUB_EVENT_NAME="schedule"), \
                        patch.object(pub, "releases", releases), patch.object(pub, "fetch_release", fetch), \
                        patch.object(pub, "commit_catalog", return_value=True), patch.object(pub, "publish", record):
                    with self.assertRaisesRegex(InvalidRelease, blocked):
                        pub.run(root)
                    self.assertEqual(promotions, [("v1.0.0", "v1.1.0")])
                    pub.run(root)
                    pub.run(root)
                self.assertEqual(attempts, ["v1.1.0", "v1.1.0", "v1.2.0"])
                self.assertEqual(promotions, [("v1.0.0", "v1.1.0"), ("v1.1.0", "v1.1.0"), ("v1.2.0", "v1.1.0")])

    def test_invalid_host_catalog_blocks_recovery_and_fresh_publication(self):
        for relative in (".cursor-plugin/marketplace.json", ".agents/plugins/marketplace.json"):
            path = self.root / relative
            original = path.read_bytes()
            wrong = json.loads(original)
            wrong["plugins"][0]["source"] = wrong["plugins"][1]["source"]
            duplicate = json.loads(original)
            duplicate["plugins"].append(duplicate["plugins"][0])
            for bad in (None, b"", b'{"plugins":[]}', json_bytes(wrong), json_bytes(duplicate)):
                with self.subTest(relative=relative, bad=str(bad)[:40]):
                    if bad is None:
                        path.unlink()
                    else:
                        path.write_bytes(bad)
                    with patch.object(pub, "fetch_release", make_release), patch.object(pub, "gh") as cli:
                        with self.assertRaisesRegex(InvalidRelease, "catalog"):
                            pub.verify_existing_snapshot(self.root, json.loads(self.data))
                        with self.assertRaisesRegex(InvalidRelease, "catalog"):
                            pub.publish(self.root, imported=True)
                        cli.assert_not_called()
                    path.write_bytes(original)

    def test_no_release_after_failed_push(self):
        with patch.dict(os.environ, GITHUB_EVENT_NAME="schedule"), \
                patch.object(pub, "releases", return_value=[release("v2.0.0")]), \
                patch.object(pub, "fetch_release", make_release), patch.object(pub, "publish") as publish, \
                patch.object(pub, "commit_catalog", side_effect=OSError("rejected")):
            with self.assertRaises(OSError):
                pub.run(self.root)
            publish.assert_called_once_with(self.root)


class ClientTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        local.package_files.cache_clear()
        self.addCleanup(local.package_files.cache_clear)
        self.home = Path(folder.name)
        self.grok = self.home / "grok"
        self.expected = {"geldmacher-" + key: "1.0.0" for key in pub.SOURCES}
        self.catalog = json_bytes({k: {"tag": "v1.0.0", "repository": "geldmacher/" + k} for k in pub.SOURCES})
        self.tag = "v2026.12.15.dddddddddddd"
        self.state = {"tag": self.tag}
        self.old = "a" * 40
        self.head = COMMIT
        self.calls = []
        self.tree = []
        self.files = {}
        for host, manifest in (("codex", ".codex-plugin/plugin.json"),
                               ("grok-build", ".cursor-plugin/plugin.json"), ("opencode", "package.json")):
            for name in self.expected:
                files = {manifest: json_bytes({"name": name, "version": self.expected[name]}),
                         "index.mjs": b"// verified adapter\n"}
                if host == "opencode" and name == "geldmacher-security":
                    files[manifest] = json_bytes({"name": name, "version": self.expected[name], "securityGuard": True})
                self.files[host, name] = files
                for path, data in files.items():
                    blob = b"blob %d\0" % len(data) + data
                    self.tree.append({"path": f"{host}/{name}/{path}", "mode": "100644", "type": "blob",
                                      "sha": hashlib.sha1(blob).hexdigest()})
        for mock in (patch.object(local, "HOME", self.home), patch.object(local, "GROK_CACHE", self.grok),
                     patch.object(local, "ROOT", self.home), patch.object(local, "STATUS", self.home / "status.json"),
                     patch.object(local, "api", self.api),
                     patch.object(local, "command", self.cli), patch.object(local.time, "sleep")):
            mock.start()
            self.addCleanup(mock.stop)
        self.rows = {}
        self.codex_rows = []
        self.on_update = lambda: None

    def api(self, path):
        if path == "releases/latest":
            return release(self.tag, target_commitish=COMMIT, assets=[asset(self.catalog)])
        if path == f"git/ref/tags/{self.tag}":
            return {"object": {"type": "commit", "sha": COMMIT}}
        if path == "commits/main":
            return {"sha": self.head}
        if path == f"git/trees/{COMMIT}?recursive=1":
            return {"tree": self.tree, "truncated": False}
        if path.startswith("contents/releases.json?ref="):
            return {"content": base64.b64encode(self.catalog).decode()}
        if path.startswith("git/trees/"):
            return {"tree": [{"path": "codex", "sha": path.split("/")[-1]}]}
        self.fail(path)

    def cli(self, *args, **kwargs):
        if args[:3] == ("gh", "release", "download"):
            return self.catalog
        if "list" in args:
            if args[0] == "opencode":
                return "".join(f"{n} {rev[:7]} {local.OPEN_SOURCE}{n}\n" for n, rev in self.rows.items()).encode()
            if args[0] == "codex":
                return json_bytes({"installed": self.codex_rows})
            return json_bytes([{"name": local.NAME, "scope": "user", "gitUrl": local.URL}])
        self.assertIn(args[0], ("opencode", "codex", "cursor-agent"))
        self.calls.append(args)
        self.on_update()
        return b""

    def populate(self, host, name, folder):
        for relative, data in self.files[host, name].items():
            file = folder / relative
            file.parent.mkdir(parents=True, exist_ok=True)
            file.write_bytes(data)
        return folder

    def isolate_host(self, name):
        hosts = patch.object(local, "HOSTS", {name: local.HOSTS[name]})
        snapshot = patch.object(local, "snapshot", return_value=(self.expected, (COMMIT, COMMIT)))
        hosts.start()
        self.addCleanup(hosts.stop)
        self.addCleanup(snapshot.stop)
        return snapshot.start()

    def poll(self, tick, *, success=False):
        # A LaunchAgent starts a fresh process and recovers only what reached disk.
        local.package_files.cache_clear()
        with patch.object(local.time, "time", return_value=tick * 900):
            self.assertEqual(local.run(), 0 if success else 1)
        return json.loads(local.STATUS.read_bytes())

    def open_package(self, name, rev, stale=False):
        folder = self.home / ".cache/opencode/npm" / ("git-marketplace-" + name) / str(int(rev[:7], 16))
        bundle = self.populate("opencode", name, folder / "node_modules" / name)
        if stale:
            (bundle / "index.mjs").write_text("// legacy adapter without guard")
        source = f"git+ssh://git@github.com/{local.REPO}.git#{rev}::path:opencode/{name}"
        (folder / "package-lock.json").write_bytes(json_bytes({"packages": {
            "node_modules/" + name: {"version": self.expected[name], "resolved": source}
        }}))
        self.rows[name] = rev
        return bundle

    def test_replaced_packages_are_rechecked_and_repaired_across_all_hosts(self):
        name, codex_folder = self.codex_cache()
        self.codex_rows = [{**self.codex_rows[0], "name": n} for n in self.expected]
        for plugin in self.expected:
            self.populate("codex", plugin, codex_folder.parents[1] / plugin / "1.0.0")
            self.populate("grok-build", plugin, self.grok / plugin / COMMIT)
            self.open_package(plugin, COMMIT)
        name = "geldmacher-security"
        codex_folder = codex_folder.parents[1] / name / "1.0.0"
        grok_folder = self.grok / name / COMMIT

        def repair():
            client = self.calls[-1][0]
            if client == "codex":
                self.populate("codex", name, codex_folder)
            elif client == "cursor-agent":
                self.populate("grok-build", name, grok_folder)
            elif client == "opencode":
                self.assertEqual(self.calls[-1][-1], local.OPEN_SOURCE + name)
                self.open_package(name, COMMIT)

        with patch.object(local, "snapshot", return_value=(self.expected, (COMMIT, COMMIT))) as snapshot:
            self.poll(0, success=True)
            self.poll(1, success=True)
            self.assertEqual(snapshot.call_count, 1)
            for host, folder in (("codex", codex_folder), ("grok-build", grok_folder)):
                folder.rename(self.home / ("old-" + host))
                self.populate(host, name, folder)
                adapter = folder / "index.mjs"
                original = adapter.stat()
                adapter.write_bytes(b"x" * original.st_size)
                os.utime(adapter, ns=(original.st_atime_ns, original.st_mtime_ns))
            self.open_package(name, self.old, stale=True)
            state = self.poll(2)
            self.assertEqual(state["done"], {})
            for host in local.HOSTS:
                self.assertEqual(state["plugins"][host][name], "pending")
                self.assertFalse(state["proofs"][host].get(name, {}).get("sha256"))
            self.on_update = repair
            fixed = self.poll(3, success=True)
            self.assertEqual(set(fixed["done"]), set(local.HOSTS))
            for host in local.HOSTS:
                self.assertEqual(fixed["plugins"][host][name], "verified")
                self.assertRegex(fixed["proofs"][host][name]["sha256"], "^[0-9a-f]{64}$")
            self.poll(4, success=True)
            self.assertEqual(snapshot.call_count, 3)
            self.assertCountEqual([c[0] for c in self.calls], ["codex", "cursor-agent", "opencode"] * 2)

    def test_opencode_switches_revision_with_identical_bytes_then_changes_in_place(self):
        snapshot = self.isolate_host("opencode")
        for name in self.expected:
            self.open_package(name, COMMIT)
        self.poll(0, success=True)
        folder = self.open_package(name, self.old)
        state = self.poll(1, success=True)
        self.assertEqual(snapshot.call_count, 2)
        self.assertEqual(state["proofs"]["opencode"][name]["verified"], [self.old[:7]])
        self.assertFalse(self.calls)
        (folder / "index.mjs").chmod(0o755)
        self.assertEqual(self.poll(2)["plugins"]["opencode"][name], "pending")
        self.assertEqual(len(self.calls), 1)
        (folder / "index.mjs").chmod(0o644)
        self.poll(3, success=True)
        self.assertEqual(len(self.calls), 1)

    def test_inventory_survives_interrupted_codex_write_and_new_release(self):
        snapshot = self.isolate_host("codex")
        name, folder = self.codex_cache()
        self.populate("codex", name, folder)
        missing = "geldmacher-security"
        row = {**self.codex_rows[0], "name": missing}
        self.codex_rows.append(row)
        self.on_update = Mock(side_effect=SystemExit(137))
        with self.assertRaises(SystemExit):
            self.poll(0)
        disk = json.loads(local.STATUS.read_bytes())
        self.assertIn(missing, disk["inventory"]["codex"])
        self.assertEqual(disk["plugins"]["codex"][missing], "pending")
        self.codex_rows.remove(row)
        self.poll(1)
        self.head = "e" * 40
        self.tag = "v2026.12.16.eeeeeeeeeeee"
        snapshot.return_value = (self.expected, (self.head, self.head))
        with patch(__name__ + ".COMMIT", self.head):
            state = self.poll(2)
            self.assertEqual(state["tag"], self.tag)
            self.assertEqual(state["plugins"]["codex"][missing], "pending")
            self.assertNotIn("codex", state["done"])
            self.assertEqual(len(self.calls), 1)
            self.codex_rows.append(row)
            self.on_update = lambda: self.populate("codex", missing, folder.parents[1] / missing / "1.0.0")
            self.assertIn(missing, self.poll(3, success=True)["done"]["codex"])
        self.assertEqual(len(self.calls), 2)

    def test_interrupted_opencode_batch_keeps_unseen_plugins_pending(self):
        self.isolate_host("opencode")
        names = sorted(self.expected)
        for name in names:
            self.open_package(name, self.old, stale=True)
        self.on_update = Mock(side_effect=SystemExit(137))
        with self.assertRaises(SystemExit):
            self.poll(0)
        disk = json.loads(local.STATUS.read_bytes())
        self.assertEqual(sorted(disk["inventory"]["opencode"]), names)
        self.rows.pop(names[-1])
        self.on_update = lambda: self.open_package(self.calls[-1][-1].split("/")[-1], COMMIT)
        self.assertEqual(self.poll(1)["plugins"]["opencode"][names[-1]], "pending")
        self.open_package(names[-1], self.old, stale=True)
        self.assertEqual(self.poll(2, success=True)["done"]["opencode"], names)

    def test_grok_tag_change_keeps_missing_installation_and_resets_release_evidence(self):
        snapshot = self.isolate_host("grok-build")
        for name in self.expected:
            self.populate("grok-build", name, self.grok / name / COMMIT)
        missing = "geldmacher-security"
        folder = self.grok / missing
        (folder / COMMIT / "index.mjs").write_text("stale")
        self.poll(0)
        folder.rename(self.home / "away")
        self.poll(1)
        self.head = "e" * 40
        self.tag = "v2026.12.16.eeeeeeeeeeee"
        snapshot.return_value = (self.expected, (self.head, self.head))
        with patch(__name__ + ".COMMIT", self.head):
            state = self.poll(2)
            self.assertEqual(state["plugins"]["grok-build"][missing], "pending")
            self.assertNotIn("rejected", state["proofs"]["grok-build"].get(missing, {}))
            self.assertNotIn("grok_retry", state)
            self.assertEqual(len(self.calls), 1)
            self.populate("grok-build", missing, folder / self.head)
            self.assertIn(missing, self.poll(3, success=True)["done"]["grok-build"])
        self.assertEqual(len(self.calls), 1)

    def test_grok_verified_main_recovers_rejected_tag_without_accepting_arbitrary_cache(self):
        name = "geldmacher-security"
        folder = self.grok / name
        target = self.populate("grok-build", name, folder / COMMIT)
        (target / "index.mjs").write_text("bad")
        data = json_bytes({k: {"tag": "v1.0.0", "repository": "geldmacher/" + k} for k in pub.SOURCES})
        info = release(self.tag, target_commitish=COMMIT, assets=[asset(data)])

        def api(path):
            if path == "releases/latest":
                return info
            if path.startswith("git/trees/") and "?" not in path:
                return {"tree": [{"path": "grok-build", "sha": "a" * 40}]}
            return self.api(path)

        def cli(*args, **kwargs):
            return data if args[:3] == ("gh", "release", "download") else self.cli(*args, **kwargs)

        with patch.object(local, "HOSTS", {"grok-build": local.grok}), patch.object(local, "api", api), \
                patch.object(local, "command", cli), patch.object(local, "manifest", return_value=data):
            self.poll(0)
            target.rename(self.home / "rejected")
            self.populate("grok-build", name, folder / self.old)
            for tick in (1, 3, 7, 15):
                self.assertEqual(self.poll(tick)["plugins"]["grok-build"][name], "pending")
            self.head = "f" * 40
            checked = self.populate("grok-build", name, folder / self.head)
            (checked / "index.mjs").write_text("bad")
            self.poll(16)
            self.populate("grok-build", name, checked)
            state = self.poll(17, success=True)
            self.assertEqual(state["proofs"]["grok-build"][name]["verified"], [self.head])
            self.assertNotIn("rejected", state["proofs"]["grok-build"][name])
            self.assertEqual(len(self.calls), 4)

    def test_grok_verified_main_recovers_even_when_bad_tag_directory_remains(self):
        snapshot = self.isolate_host("grok-build")
        name = "geldmacher-design"
        target = self.populate("grok-build", name, self.grok / name / COMMIT)
        (target / "index.mjs").write_text("stale")
        self.poll(0)
        self.head = "f" * 40
        self.populate("grok-build", name, self.grok / name / self.head)
        snapshot.return_value = (self.expected, (COMMIT, self.head))
        recovered = self.poll(1, success=True)
        self.assertEqual(recovered["proofs"]["grok-build"][name]["verified"], [self.head])
        self.assertEqual(len(self.calls), 1)
        self.poll(2, success=True)
        self.assertEqual(snapshot.call_count, 2)

    def test_disproved_success_is_invalidated_before_a_failed_release_lookup(self):
        snapshot = self.isolate_host("codex")
        name, folder = self.codex_cache()
        self.populate("codex", name, folder)
        self.poll(0, success=True)
        (folder / "index.mjs").write_text("changed")
        snapshot.side_effect = OSError("release unavailable")
        state = self.poll(1)
        self.assertNotIn("codex", state["done"])
        self.assertEqual(state["plugins"]["codex"][name], "pending")
        self.assertNotIn(name, state["proofs"]["codex"])
        self.assertFalse(self.calls)
        snapshot.side_effect = None
        self.on_update = lambda: self.populate("codex", name, folder)
        self.assertEqual(self.poll(2, success=True)["done"]["codex"], [name])
        self.assertEqual(len(self.calls), 1)

    def test_previous_status_migrates_pending_inventory_and_keeps_same_release_budget(self):
        self.isolate_host("grok-build")
        name = "geldmacher-design"
        missing = "geldmacher-security"
        self.populate("grok-build", name, self.grok / name / COMMIT)
        local.save(dict(tag=self.tag, commit=COMMIT, versions=self.expected, done={}, errors={},
                        plugins={"grok-build": {name: "verified", missing: "pending"}},
                        grok_retry={"attempts": 4, "next": 14400},
                        grok_cache={missing: {"rejected": COMMIT}}))
        state = self.poll(0)
        self.assertIn(missing, state["inventory"]["grok-build"])
        self.assertEqual(state["plugins"]["grok-build"][missing], "pending")
        self.assertEqual(state["grok_retry"]["attempts"], 4)
        self.populate("grok-build", missing, self.grok / missing / self.old)
        self.poll(1)
        self.populate("grok-build", missing, self.grok / missing / COMMIT)
        self.assertIn(missing, self.poll(2, success=True)["done"]["grok-build"])
        self.assertFalse(self.calls)

    def compare_polls(self, tick, *, success=False):
        # Replay the same disk state and unchanged packages, bypassing only the
        # shortcut. Compare both the durable decision and any native actions.
        before = local.STATUS.read_bytes()
        start = len(self.calls)
        normal = self.poll(tick, success=success)
        actions = self.calls[start:]
        del self.calls[start:]
        local.STATUS.write_bytes(before)
        with patch.object(local, "complete", return_value=False):
            full = self.poll(tick, success=success)
        self.assertEqual(self.calls[start:], actions)
        for result in (normal, full):
            self.assertNotIn("opencode_owners", result)
        for key in ("inventory", "plugins", "proofs", "references", "asset", "done", "errors",
                    "error", "grok_retry", "head"):
            self.assertEqual(normal.get(key), full.get(key), key)
        return normal

    def equivalent_api(self, path):
        if path.startswith("git/trees/") and "?" not in path:
            return {"tree": [{"path": host, "sha": "b" * 40} for host in local.HOSTS], "truncated": False}
        return self.api(path)

    def populate_clients(self):
        _, folder = self.codex_cache()
        self.codex_rows = [{**self.codex_rows[0], "name": name} for name in self.expected]
        for name in self.expected:
            self.populate("codex", name, folder.parents[1] / name / self.expected[name])
            self.populate("grok-build", name, self.grok / name / COMMIT)
            self.open_package(name, COMMIT)
        self.configure_opencode(self.rows)

    def test_release_identity_is_checked_even_when_all_packages_are_unchanged(self):
        self.populate_clients()
        with patch.object(local, "command", wraps=self.cli) as cli:
            self.poll(0, success=True)
            cli.reset_mock()
            self.poll(1, success=True)
            self.assertFalse(any(c.args[:3] == ("gh", "release", "download") for c in cli.call_args_list))
        baseline = local.STATUS.read_bytes()
        for change in ("missing", "digest", "size", "tag", "target", "draft", "prerelease"):
            def api(path):
                item = self.api(path)
                if path == "releases/latest":
                    if change == "missing":
                        item["assets"] = []
                    elif change == "digest":
                        item["assets"][0]["digest"] = "sha256:" + "1" * 64
                    elif change == "size":
                        item["assets"][0]["size"] += 1
                    elif change == "target":
                        item.pop("target_commitish")
                    elif change in ("draft", "prerelease"):
                        item[change] = True
                if change == "tag" and path.startswith("git/ref/tags/"):
                    item["object"]["sha"] = self.old
                return item

            with self.subTest(change=change), patch.object(local, "api", api):
                local.STATUS.write_bytes(baseline)
                state = self.compare_polls(2)
                self.assertIn("error", state)
                self.assertEqual(state["done"], {})
            self.poll(3, success=True)
        self.assertFalse(self.calls)

    def test_grok_independent_reference_survives_two_outages_and_a_missing_target(self):
        self.populate_clients()
        host, first, second = "grok-build", "geldmacher-design", "geldmacher-security"
        self.populate(host, second, self.grok / second / self.old)
        self.poll(0, success=True)
        first_target, second_target = (self.grok / name / COMMIT for name in (first, second))
        reference = local.release_digest(host, second, COMMIT)

        def offline(*args, **kwargs):
            if args[:3] == ("gh", "release", "download"):
                raise OSError("offline")
            return self.cli(*args, **kwargs)

        with patch.object(local, "command", offline):
            (first_target / "index.mjs").write_text("first mismatch")
            failed = self.poll(1)
            self.assertEqual(failed["proofs"][host][first], {"rejected": COMMIT})
            self.assertEqual(failed["references"][host][second], reference)
            (second_target / "index.mjs").write_text("second mismatch")
            failed = self.poll(2)
            for name in (first, second):
                self.assertEqual(failed["proofs"][host][name], {"rejected": COMMIT})
        self.assertFalse(self.calls)
        self.populate(host, first, first_target)
        second_target.rename(self.home / "replacing")
        state = self.poll(3)
        self.assertEqual(state["plugins"][host][second], "pending")
        self.assertEqual(state["proofs"][host][second]["rejected"], COMMIT)
        self.populate(host, second, second_target)
        self.compare_polls(4, success=True)
        self.assertEqual(len(self.calls), 1)

    def test_forced_download_never_bypasses_local_rejection_before_outage(self):
        host, name = "grok-build", "geldmacher-security"
        target = self.populate(host, name, self.grok / name / COMMIT)
        self.populate(host, name, self.grok / name / self.old)
        with patch.object(local, "HOSTS", {host: local.grok}):
            self.poll(0, success=True)
            (target / "index.mjs").write_text("changed")
            with patch.object(local, "snapshot", side_effect=OSError("offline")):
                failed = self.compare_polls(1)
            self.assertEqual(failed["proofs"][host][name], {"rejected": COMMIT})
            target.rename(self.home / "gone")
            self.assertEqual(self.compare_polls(2)["plugins"][host][name], "pending")

    def test_incomplete_directory_scan_is_neither_a_match_nor_a_content_mismatch(self):
        self.populate_clients()
        host, name = "grok-build", "geldmacher-security"
        folder = self.grok / name / COMMIT
        self.populate(host, name, self.grok / name / self.old)
        self.poll(0, success=True)
        for nested in (False, True):
            with self.subTest(nested=nested):
                blocked = folder / "unreadable" if nested else folder
                if nested:
                    blocked.mkdir()
                    (blocked / "extra.txt").write_text("extra file")
                mode = blocked.stat().st_mode
                try:
                    blocked.chmod(0o100)
                    if os.access(blocked, os.R_OK):
                        self.skipTest("Process can bypass file permissions")
                    with self.assertRaises(PermissionError):
                        os.listdir(blocked)
                    state = self.compare_polls(1)
                    self.assertNotIn(host, state["done"])
                    self.assertEqual(state["plugins"][host][name], "pending")
                    self.assertNotIn("rejected", state["proofs"][host].get(name, {}))
                    self.assertNotIn("grok_retry", state)
                    self.assertFalse(self.calls)
                finally:
                    blocked.chmod(mode)
                if nested:
                    state = self.poll(2)
                    self.assertEqual(state["proofs"][host][name]["rejected"], COMMIT)
                    blocked.rename(self.home / "extra")
                self.poll(3, success=True)

    def test_opencode_source_added_during_listing_cannot_be_ignored(self):
        self.populate_clients()
        name = "geldmacher-efficiency"
        self.rows.pop(name)
        self.configure_opencode(self.rows)
        self.poll(0, success=True)
        before = local.STATUS.read_bytes()
        decisions = []

        def registering(*args, **kwargs):
            if args == ("opencode", "plugin", "list"):
                self.configure_opencode(self.expected)
            return self.cli(*args, **kwargs)

        for forced in (False, True):
            self.configure_opencode(self.rows)
            local.STATUS.write_bytes(before)
            with patch.object(local, "command", registering), \
                    (patch.object(local, "complete", return_value=False) if forced else nullcontext()):
                state = self.poll(1)
                self.assertEqual(state["plugins"]["opencode"][name], "pending")
                self.assertNotIn("opencode", state["done"])
                decisions.append(state["inventory"]["opencode"])
        self.assertEqual(decisions[0], decisions[1])
        self.rows[name] = COMMIT
        self.compare_polls(2, success=True)
        self.assertFalse(self.calls)

    def test_grok_main_moves_during_reindex_with_good_tag_and_partial_main(self):
        snapshot = self.isolate_host("grok-build")
        snapshot.side_effect = lambda release, **kwargs: (self.expected, (COMMIT, self.head))
        design, security = "geldmacher-design", "geldmacher-security"
        for name in self.expected:
            self.populate("grok-build", name, self.grok / name / COMMIT)
        (self.grok / design / COMMIT / "index.mjs").write_text("stale")

        def reindex():
            self.populate("grok-build", design, self.grok / design / COMMIT)
            self.head = "f" * 40
            for name in self.expected:
                self.populate("grok-build", name, self.grok / name / self.head)
            (self.grok / security / self.head / "index.mjs").write_text("partial copy")

        self.on_update = reindex
        with patch.object(local, "api", self.equivalent_api):
            state = self.poll(0)
        self.assertEqual(state["proofs"]["grok-build"][security]["rejected"], self.head)
        self.assertEqual(state["proofs"]["grok-build"][design]["verified"], [self.head])
        self.assertNotIn("grok-build", state["done"])
        self.on_update = lambda: None
        self.poll(1)
        self.populate("grok-build", security, self.grok / security / self.head)
        self.poll(2, success=True)
        self.compare_polls(3, success=True)
        self.assertEqual(len(self.calls), 2)

    def test_grok_fast_and_full_follow_main_with_unchanged_directories(self):
        snapshot = self.isolate_host("grok-build")
        snapshot.side_effect = lambda release, **kwargs: (self.expected, (COMMIT, self.head))
        name = "geldmacher-security"
        tag = self.populate("grok-build", name, self.grok / name / COMMIT)
        other = self.populate("grok-build", name, self.grok / name / self.old)
        (other / "index.mjs").write_text("bad main")
        self.poll(0, success=True)
        self.poll(1, success=True)
        self.assertEqual(snapshot.call_count, 1)
        self.head = self.old
        rejected = self.compare_polls(2)
        self.assertEqual(rejected["proofs"]["grok-build"][name]["rejected"], self.head)
        self.populate("grok-build", name, other)
        (tag / "index.mjs").write_text("bad tag")
        self.poll(3, success=True)
        self.compare_polls(4, success=True)
        self.head = COMMIT
        self.assertEqual(self.compare_polls(5)["plugins"]["grok-build"][name], "pending")
        self.assertEqual(len(self.calls), 2)

    def test_grok_local_rejections_survive_failed_snapshot_and_disappearing_targets(self):
        snapshot = self.isolate_host("grok-build")
        for name in self.expected:
            self.populate("grok-build", name, self.grok / name / COMMIT)
            self.populate("grok-build", name, self.grok / name / self.old)
        self.poll(0, success=True)
        changed = ["geldmacher-design", "geldmacher-security"]
        for name in changed:
            (self.grok / name / COMMIT / "index.mjs").write_text("changed")
        snapshot.side_effect = OSError("release unavailable")
        failed = self.poll(1)
        self.assertNotIn("grok-build", failed["done"])
        for name in changed:
            self.assertEqual(failed["proofs"]["grok-build"][name], {"rejected": COMMIT})
            (self.grok / name / COMMIT).rename(self.home / name)
        self.assertFalse(self.calls)
        snapshot.side_effect = None
        for tick in (2, 3):
            state = self.poll(tick)
            for name in changed:
                self.assertEqual(state["plugins"]["grok-build"][name], "pending")
                self.assertEqual(state["proofs"]["grok-build"][name]["rejected"], COMMIT)
        for name in changed:
            self.populate("grok-build", name, self.grok / name / COMMIT)
        fixed = self.poll(4, success=True)
        for name in changed:
            self.assertNotIn("rejected", fixed["proofs"]["grok-build"][name])
        self.assertEqual(len(self.calls), 2)

    def test_grok_pending_plugin_does_not_hide_another_local_rejection_during_outage(self):
        snapshot = self.isolate_host("grok-build")
        name, pending = "geldmacher-security", "geldmacher-design"
        target = self.populate("grok-build", name, self.grok / name / COMMIT)
        self.populate("grok-build", name, self.grok / name / self.old)
        other = self.populate("grok-build", pending, self.grok / pending / COMMIT)
        (other / "index.mjs").write_text("stale")
        first = self.poll(0)
        self.assertNotIn("grok-build", first["done"])
        self.assertEqual(first["plugins"]["grok-build"][name], "verified")
        (target / "index.mjs").write_text("changed")
        snapshot.side_effect = OSError("offline")
        failed = self.poll(1)
        for plugin in (name, pending):
            self.assertEqual(failed["proofs"]["grok-build"][plugin], {"rejected": COMMIT})
            self.assertEqual(failed["plugins"]["grok-build"][plugin], "pending")
        snapshot.side_effect = None
        target.rename(self.home / "gone")
        self.populate("grok-build", pending, other)
        self.assertEqual(self.poll(2)["plugins"]["grok-build"][name], "pending")
        self.populate("grok-build", name, target)
        self.poll(3, success=True)
        self.assertEqual(len(self.calls), 2)

    def test_grok_read_failure_and_snapshot_outage_are_not_content_mismatches(self):
        snapshot = self.isolate_host("grok-build")
        name = "geldmacher-security"
        target = self.populate("grok-build", name, self.grok / name / COMMIT)
        self.poll(0, success=True)
        snapshot.side_effect = OSError("offline")
        with patch.object(local, "local_digest", side_effect=PermissionError()):
            state = self.poll(1)
        self.assertNotIn("rejected", state["proofs"]["grok-build"].get(name, {}))
        snapshot.side_effect = None
        target.rename(self.grok / name / self.old)
        self.poll(2, success=True)
        self.assertFalse(self.calls)

    def configure_opencode(self, names):
        config = self.home / ".config/opencode/opencode.json"
        config.parent.mkdir(parents=True, exist_ok=True)
        config.write_bytes(json_bytes({"plugins": [local.OPEN_SOURCE + n for n in names]}))
        return config

    def test_opencode_confirmed_removal_survives_restart_release_and_reinstallation(self):
        snapshot = self.isolate_host("opencode")
        for name in self.expected:
            self.open_package(name, COMMIT)
        self.configure_opencode(self.rows)
        self.poll(0, success=True)
        name = "geldmacher-efficiency"
        self.rows.pop(name)
        self.assertEqual(self.compare_polls(1)["plugins"]["opencode"][name], "pending")
        self.rows[name] = COMMIT
        self.poll(2, success=True)
        self.configure_opencode(set(self.rows) - {name})
        self.assertIn(name, self.compare_polls(3, success=True)["done"]["opencode"])
        self.rows.pop(name)
        for tick in (4, 5):
            state = self.compare_polls(tick, success=True)
            self.assertEqual(state["done"]["opencode"], sorted(self.rows))
            self.assertNotIn(name, state["inventory"]["opencode"])
            self.assertNotIn(name, state["proofs"]["opencode"])
        self.head = "e" * 40
        self.tag = "v2026.12.16.eeeeeeeeeeee"
        snapshot.return_value = (self.expected, (self.head, self.head))
        with patch(__name__ + ".COMMIT", self.head):
            state = self.poll(6, success=True)
            self.assertNotIn(name, state["inventory"]["opencode"])
            self.configure_opencode(self.expected)
            self.assertEqual(self.poll(7)["plugins"]["opencode"][name], "pending")
            self.open_package(name, self.head, stale=True)
            self.on_update = lambda: self.open_package(name, self.head)
            self.assertEqual(self.poll(8, success=True)["done"]["opencode"], sorted(self.expected))
        self.assertEqual([cmd[-1] for cmd in self.calls], [local.OPEN_SOURCE + name])

    def test_opencode_removal_requires_reliable_configuration_and_stable_list(self):
        self.isolate_host("opencode")
        first, second = "geldmacher-design", "geldmacher-security"
        for name in (first, second):
            self.open_package(name, COMMIT)
        config = self.configure_opencode([first])
        self.poll(0, success=True)
        self.rows.clear()
        for tick, raw in enumerate((None, b"{}", b'{"plugins":null}', b"{"), 1):
            if raw is None:
                config.unlink()
            else:
                config.write_bytes(raw)
            state = self.poll(tick)
            self.assertEqual(set(state["inventory"]["opencode"]), {first, second})
        self.configure_opencode([])
        state = self.poll(5)
        self.assertNotIn(first, state["inventory"]["opencode"])
        self.assertEqual(state["plugins"]["opencode"][second], "pending")
        self.configure_opencode([second])
        self.rows[second] = COMMIT
        self.poll(6, success=True)
        self.configure_opencode([])
        self.rows.clear()
        self.assertEqual(self.compare_polls(7, success=True)["done"]["opencode"], [])
        self.compare_polls(8, success=True)
        self.assertFalse(self.calls)

    def test_grok_former_main_is_an_ordinary_copy_after_main_returns_to_tag(self):
        snapshot = self.isolate_host("grok-build")
        snapshot.side_effect = lambda release, **kwargs: (self.expected, (COMMIT, self.head))
        name = "geldmacher-security"
        self.head = "f" * 40
        previous = self.populate("grok-build", name, self.grok / name / self.head)
        self.populate("grok-build", name, self.grok / name / self.old)
        self.poll(0, success=True)
        self.head = COMMIT
        (previous / "index.mjs").write_text("stale")
        state = self.compare_polls(1)
        self.assertNotIn("rejected", state["proofs"]["grok-build"][name])
        previous.rename(self.home / "old-main")
        self.assertEqual(self.poll(2, success=True)["done"]["grok-build"], [name])
        self.assertEqual(len(self.calls), 1)

    def test_grok_latest_release_outage_keeps_local_mismatch_until_repaired(self):
        self.isolate_host("grok-build")
        name = "geldmacher-security"
        target = self.populate("grok-build", name, self.grok / name / COMMIT)
        self.populate("grok-build", name, self.grok / name / self.old)
        self.poll(0, success=True)
        (target / "index.mjs").write_text("changed")
        with patch.object(local, "api", side_effect=OSError("offline")):
            state = self.poll(1)
        self.assertNotIn("grok-build", state["done"])
        self.assertEqual(state["proofs"]["grok-build"][name], {"rejected": COMMIT})
        target.rename(self.home / "replacing")
        self.poll(2)
        self.populate("grok-build", name, target)
        self.poll(3, success=True)
        self.assertEqual(len(self.calls), 1)

    def test_grok_rechecks_new_snapshot_when_another_host_needs_repair(self):
        name, folder = self.codex_cache()
        self.populate("codex", name, folder)
        self.open_package(name, COMMIT)
        self.populate("grok-build", name, self.grok / name / COMMIT)
        other = self.populate("grok-build", name, self.grok / name / self.old)
        (other / "index.mjs").write_text("incomplete")
        with patch.object(local, "snapshot", return_value=(self.expected, (COMMIT, COMMIT))) as snapshot:
            self.poll(0, success=True)
            self.compare_polls(1, success=True)
            (folder / "index.mjs").write_text("changed")

            def advance(release, **kwargs):
                self.head = self.old
                return self.expected, (COMMIT, self.head)

            snapshot.side_effect = advance
            state = self.poll(2)
            self.assertEqual(set(state["done"]), {"opencode"})
            self.assertEqual(state["proofs"]["grok-build"][name]["rejected"], self.head)
            self.assertEqual([cmd[0] for cmd in self.calls], ["codex", "cursor-agent"])
            self.populate("codex", name, folder)
            self.populate("grok-build", name, other)
            self.poll(3, success=True)
            self.compare_polls(4, success=True)

    def test_opencode_fluctuating_list_does_not_confirm_removal(self):
        self.isolate_host("opencode")
        for name in self.expected:
            self.open_package(name, COMMIT)
        self.configure_opencode(self.rows)
        self.poll(0, success=True)
        missing = "geldmacher-efficiency"
        self.rows.pop(missing)
        self.configure_opencode(self.rows)
        reads = []

        def unstable(*args, **kwargs):
            rows = self.cli(*args, **kwargs)
            reads.append(rows)
            return rows if len(reads) % 2 else rows.splitlines(keepends=True)[0]

        with patch.object(local, "command", unstable):
            state = self.poll(1)
        self.assertIn(missing, state["inventory"]["opencode"])
        self.assertEqual(state["plugins"]["opencode"][missing], "pending")
        self.assertNotIn(missing, self.poll(2, success=True)["inventory"]["opencode"])
        self.assertFalse(self.calls)

    def test_grok_fast_and_full_decision_matrix(self):
        self.populate_clients()
        name, other = "geldmacher-security", "f" * 40
        revisions = (COMMIT, other, self.old)
        heads = (COMMIT, other)
        contents = ("missing", "valid", "stale")
        cases = product(heads, heads, contents, contents, contents)
        for i, (previous, current, tag, branch, older) in enumerate(cases):
            root = self.home / str(i)
            with self.subTest(previous=previous, current=current, caches=(tag, branch, older)), \
                    patch.object(local, "api", self.equivalent_api), \
                    patch.object(local, "GROK_CACHE", root), patch.object(local, "STATUS", root / "status.json"):
                self.head = previous
                for revision in revisions:
                    self.populate("grok-build", name, root / name / revision)
                self.poll(0, success=True)
                self.head = current
                for revision, content in zip(revisions, (tag, branch, older)):
                    folder = root / name / revision
                    if content == "missing":
                        folder.rename(root / revision)
                    elif content == "stale":
                        (folder / "index.mjs").write_text("stale")
                selected = branch if current == other and branch != "missing" else tag
                if selected == "missing":
                    # Without a known target, every remaining copy must agree.
                    ok = "valid" in (branch, older) and "stale" not in (branch, older)
                else:
                    ok = selected == "valid"
                self.compare_polls(1, success=ok)

    def test_opencode_fast_and_full_decision_matrix(self):
        self.populate_clients()
        name, other = "geldmacher-security", "geldmacher-design"
        cases = product((False, True), ("missing", "absent", "present"), ("missing", "valid", "stale"),
                        (False, True))
        for i, (configured, config, package, keep_other) in enumerate(cases):
            with self.subTest(configured=configured, config=config, package=package, keep_other=keep_other), \
                    patch.object(local, "STATUS", self.home / f"status-{i}.json"):
                self.rows.clear()
                self.open_package(name, COMMIT)
                if keep_other:
                    self.open_package(other, COMMIT)
                remaining = set(self.rows) - {name}
                path = self.configure_opencode(self.rows if configured else remaining)
                self.poll(0, success=True)
                if config == "missing":
                    path.unlink()
                else:
                    self.configure_opencode(self.rows if config == "present" else remaining)
                if package == "missing":
                    self.rows.pop(name)
                elif package == "stale":
                    self.open_package(name, COMMIT, stale=True)
                removed = configured and config == "absent" and package == "missing"
                for tick in (1, 2):
                    state = self.compare_polls(tick, success=removed or package == "valid")
                    self.assertEqual(name not in state["inventory"]["opencode"], removed)

    def test_codex_fast_and_full_decision_matrix(self):
        name = "geldmacher-security"
        cases = product(("missing", "active", "removed", "disabled"), ("missing", "valid", "stale"))
        for i, (selection, content) in enumerate(cases):
            with self.subTest(selection=selection, content=content), \
                    patch.object(local, "STATUS", self.home / f"status-{i}.json"):
                self.populate_clients()
                self.poll(0, success=True)
                row = next(r for r in self.codex_rows if r["name"] == name)
                if selection == "missing":
                    self.codex_rows.remove(row)
                elif selection == "removed":
                    row.update(installed=False, enabled=False)
                elif selection == "disabled":
                    row["enabled"] = False
                folder = local.codex_path(name, self.expected[name])
                if content == "missing":
                    folder.rename(self.home / f"removed-{i}")
                elif content == "stale":
                    (folder / "index.mjs").write_text("stale")
                ok = selection in ("disabled", "removed") or (selection == "active" and content == "valid")
                self.compare_polls(1, success=ok)

    def test_opencode_configuration_must_settle_before_removal_or_update(self):
        self.populate_clients()
        name = "geldmacher-efficiency"
        self.poll(0, success=True)
        self.open_package(name, COMMIT, stale=True)
        reduced = set(self.rows) - {name}
        reads = []

        def changing(*args, **kwargs):
            if args == ("opencode", "plugin", "list"):
                reads.append(True)
                self.configure_opencode(reduced if len(reads) % 2 else self.rows)
            return self.cli(*args, **kwargs)

        with patch.object(local, "command", changing):
            state = self.compare_polls(1)
        self.assertIn("stable OpenCode configuration", state["errors"]["opencode"])
        self.assertIn(name, state["inventory"]["opencode"])
        self.assertFalse(self.calls)
        self.rows.pop(name)
        self.configure_opencode(reduced)
        self.assertNotIn(name, self.compare_polls(2, success=True)["inventory"]["opencode"])

    def test_cached_check_skips_download_and_full_check_confirms_tag_after_tree_lookup(self):
        self.populate_clients()
        self.poll(0, success=True)
        events = []

        def api(path):
            events.append(path)
            return self.api(path)

        def command(*args, **kwargs):
            events.append("download" if args[0] == "gh" else "client")
            return self.cli(*args, **kwargs)

        with patch.object(local, "command", command), patch.object(local, "api", api):
            self.compare_polls(1, success=True)
        tag, tree = f"git/ref/tags/{self.tag}", f"git/trees/{COMMIT}?recursive=1"
        split = events.index("releases/latest", 1)
        for forced, calls in enumerate((events[:split], events[split:])):
            self.assertEqual(calls.count("download"), forced)
            self.assertEqual(calls.count(tree), forced)
            if forced:
                self.assertLess(calls.index(tag), calls.index(tree))
                self.assertLess(calls.index(tree), len(calls) - 2)
            self.assertIn("client", calls)
            self.assertEqual(calls[-2:], [tag, "commits/main"])
        self.assertFalse(self.calls)

    def test_previous_proofs_supply_references_until_the_next_verified_download(self):
        self.populate_clients()
        host, name = "grok-build", "geldmacher-security"
        state = self.poll(0, success=True)
        digest = state["proofs"][host][name]["sha256"]
        state.pop("asset")
        state.pop("references")
        local.save(state)
        (self.grok / name / COMMIT / "index.mjs").write_text("changed")
        with patch.object(local, "snapshot", side_effect=OSError("offline")):
            failed = self.compare_polls(1)
        self.assertEqual(failed["references"][host][name], digest)
        self.assertEqual(failed["proofs"][host][name], {"rejected": COMMIT})
        self.assertNotIn("asset", failed)
        self.populate(host, name, self.grok / name / COMMIT)
        self.assertIn("asset", self.poll(2, success=True))
        self.assertFalse(self.calls)

    def test_branch_moves_during_inventory_with_unchanged_grok_directories(self):
        self.populate_clients()
        name, host, moved = "geldmacher-security", "grok-build", "f" * 40
        folder = self.populate(host, name, self.grok / name / moved)
        (folder / "index.mjs").write_text("partial copy")
        self.poll(0, success=True)
        before = local.STATUS.read_bytes()
        decisions = []

        def listing(*args, **kwargs):
            if args == ("opencode", "plugin", "list"):
                self.head = moved
            return self.cli(*args, **kwargs)

        for forced in (False, True):
            with self.subTest(forced=forced), patch.object(local, "api", self.equivalent_api), \
                    patch.object(local, "command", listing), \
                    (patch.object(local, "complete", return_value=False) if forced else nullcontext()):
                self.head = COMMIT
                self.calls.clear()
                local.STATUS.write_bytes(before)
                state = self.poll(1)
                self.assertEqual(state["head"], moved)
                self.assertEqual(state["proofs"][host][name]["rejected"], moved)
                self.assertNotIn(host, state["done"])
                self.assertEqual([cmd[0] for cmd in self.calls], ["cursor-agent"])
                state = self.poll(2)
                self.assertEqual(state["grok_retry"]["attempts"], 2)
                decisions.append((state["plugins"], state["proofs"], state["grok_retry"], self.calls[:]))
        self.assertEqual(len(decisions), 2)
        self.assertEqual(decisions[0], decisions[1])
        self.populate(host, name, folder)
        with patch.object(local, "api", self.equivalent_api):
            self.compare_polls(3, success=True)

    def test_first_poll_rechecks_main_after_client_discovery(self):
        self.populate_clients()
        name, host, moved = "geldmacher-security", "grok-build", "f" * 40
        folder = self.populate(host, name, self.grok / name / moved)
        (folder / "index.mjs").write_text("stale")

        def advance(*args, **kwargs):
            if args == ("opencode", "plugin", "list"):
                self.head = moved
            return self.cli(*args, **kwargs)

        with patch.object(local, "api", self.equivalent_api), patch.object(local, "command", advance):
            state = self.poll(0)
            self.assertEqual(state["head"], moved)
            self.assertEqual(state["proofs"][host][name]["rejected"], moved)
            self.assertEqual([cmd[0] for cmd in self.calls], ["cursor-agent"])
            self.populate(host, name, folder)
            self.compare_polls(1, success=True)

    def test_codex_and_grok_reassess_an_update_after_source_validation(self):
        self.populate_clients()
        self.poll(0, success=True)
        name = "geldmacher-security"
        row = next(r for r in self.codex_rows if r["name"] == name)
        (local.codex_path(name, "1.0.0") / "index.mjs").write_text("stale")
        target = self.grok / name / COMMIT
        (target / "index.mjs").write_text("stale")
        checks = []

        def change_local_state(path):
            if path == f"git/ref/tags/{self.tag}":
                checks.append(path)
                if len(checks) == 2:
                    row["enabled"] = False
            return self.api(path)

        def desktop(*args, **kwargs):
            if args[0] == "cursor-agent" and "list" in args:
                self.populate("grok-build", name, target)
            return self.cli(*args, **kwargs)

        with patch.object(local, "api", change_local_state), patch.object(local, "command", desktop):
            state = self.poll(1, success=True)
        self.assertEqual(state["plugins"]["codex"][name], "disabled")
        self.assertEqual(state["plugins"]["grok-build"][name], "verified")
        self.assertEqual(state.get("grok_retry", {}).get("attempts", 0), 0)
        self.assertFalse(self.calls)
        self.compare_polls(2, success=True)

    def test_unpublished_main_during_listing_cannot_confirm_or_write(self):
        self.populate_clients()
        self.poll(0, success=True)

        def listing(*args, **kwargs):
            if args == ("opencode", "plugin", "list"):
                self.head = self.old
            return self.cli(*args, **kwargs)

        with patch.object(local, "command", listing):
            state = self.poll(1)
        self.assertIn("matching host packages", state["error"])
        self.assertNotIn("grok-build", state["done"])
        self.assertFalse(self.calls)
        self.head = COMMIT
        self.poll(2, success=True)

    @contextmanager
    def unreadable_directory(self, folder):
        mode = folder.stat().st_mode
        try:
            folder.chmod(0)
            if os.access(folder, os.R_OK):
                self.skipTest("Process can bypass file permissions")
            with self.assertRaises(PermissionError):
                os.listdir(folder)
            yield
        finally:
            folder.chmod(mode)

    def test_grok_unreadable_inventory_does_not_mask_another_rejected_target(self):
        self.populate_clients()
        host, name, blocked = "grok-build", "geldmacher-security", "geldmacher-design"
        root = self.grok / name
        self.populate(host, name, root / self.old)
        self.poll(0, success=True)
        (root / COMMIT / "index.mjs").write_text("wrong")
        with self.unreadable_directory(self.grok / blocked):
            state = self.compare_polls(1)
            self.assertIn(blocked, state["errors"][host])
            self.assertEqual(state["plugins"][host][blocked], "pending")
            self.assertNotIn("rejected", state["proofs"][host].get(blocked, {}))
            self.assertEqual(state["proofs"][host][name]["rejected"], COMMIT)
            self.assertEqual(state["plugins"][host]["geldmacher-workflow"], "verified")
            self.assertFalse(self.calls)
            with patch.object(local, "snapshot", side_effect=OSError("offline")):
                self.assertEqual(self.poll(2)["proofs"][host][name]["rejected"], COMMIT)
        (root / COMMIT).rename(self.home / "gone")
        self.assertEqual(self.compare_polls(3)["plugins"][host][name], "pending")
        self.populate(host, name, root / COMMIT)
        self.compare_polls(4, success=True)
        self.assertEqual(len(self.calls), 1)

    def test_opencode_incomplete_cache_search_never_uses_an_older_copy_or_writes(self):
        self.populate_clients()
        name = "geldmacher-security"
        folder = self.open_package(name, COMMIT)
        self.poll(0, success=True)
        for duplicate in (False, True):
            if duplicate:
                old = folder.parents[1]
                newer = old.parent / "999999999"
                shutil.copytree(old, newer)
                folder = newer / "node_modules" / name
                (folder / "index.mjs").write_text("incomplete")
                later = (old / "node_modules" / name / "package.json").stat().st_mtime + 10
                os.utime(folder / "package.json", (later, later))
            for blocked in (folder, folder.parent, folder.parents[2]):
                with self.subTest(duplicate=duplicate, blocked=blocked.name), self.unreadable_directory(blocked):
                    state = self.compare_polls(1)
                    self.assertIn("PermissionError", state["errors"]["opencode"])
                    self.assertEqual(state["plugins"]["opencode"][name], "pending")
                    self.assertNotIn(name, state["proofs"]["opencode"])
                    self.assertFalse(self.calls)
                    # Only a blocked package leaves its siblings discoverable.
                    status = "verified" if blocked == folder else "pending"
                    self.assertEqual(state["plugins"]["opencode"]["geldmacher-design"], status)
            if not duplicate:
                self.poll(2, success=True)
        self.assertEqual(self.compare_polls(3)["plugins"]["opencode"][name], "pending")
        self.assertEqual([cmd[-1] for cmd in self.calls], [local.OPEN_SOURCE + name])
        self.populate("opencode", name, folder)
        self.compare_polls(4, success=True)

    def test_opencode_replans_after_removal_repair_and_new_registration_during_update(self):
        self.populate_clients()
        first, removed, repaired, added = list(self.rows)
        self.rows.pop(added)
        self.configure_opencode(self.rows)
        self.poll(0, success=True)
        for name in (first, removed, repaired):
            self.open_package(name, COMMIT, stale=True)

        def refresh():
            name = self.calls[-1][-1].split("/")[-1]
            self.assertIn(name, self.rows)
            self.assertIn(name, local.configured_opencode(self.expected))
            self.open_package(name, COMMIT)
            if name == first:
                self.rows.pop(removed)
                self.open_package(repaired, self.old)
                self.open_package(added, COMMIT, stale=True)
                self.configure_opencode(self.rows)

        self.on_update = refresh
        state = self.poll(1, success=True)
        self.assertEqual([cmd[-1] for cmd in self.calls], [local.OPEN_SOURCE + n for n in (first, added)])
        self.assertNotIn(removed, state["inventory"]["opencode"])
        self.assertEqual(state["done"]["opencode"], sorted(self.rows))
        self.compare_polls(2, success=True)
        self.assertEqual(len(self.calls), 2)

    def test_unpublished_main_during_final_inventory_prevents_native_write(self):
        self.populate_clients()
        self.poll(0, success=True)
        self.open_package("geldmacher-security", COMMIT, stale=True)
        checks = []

        def api(path):
            if path == f"git/ref/tags/{self.tag}":
                checks.append(path)
            return self.api(path)

        def listing(*args, **kwargs):
            if len(checks) >= 2 and args == ("opencode", "plugin", "list"):
                self.head = self.old
            return self.cli(*args, **kwargs)

        with patch.object(local, "api", api), patch.object(local, "command", listing):
            state = self.poll(1)
        self.assertIn("matching host packages", state["errors"]["opencode"])
        self.assertFalse(self.calls)
        self.head = COMMIT
        self.on_update = lambda: self.open_package("geldmacher-security", COMMIT)
        self.poll(2, success=True)
        self.assertEqual(len(self.calls), 1)

    def test_grok_defers_a_branch_that_keeps_moving_during_inspection(self):
        self.populate_clients()
        reads = []

        def moving(path):
            if path == "commits/main":
                reads.append(path)
                self.head = self.old if len(reads) % 2 == 0 else COMMIT
            return self.equivalent_api(path)

        with patch.object(local, "api", moving):
            state = self.poll(0)
        self.assertNotIn("grok-build", state["done"])
        self.assertIn("stable Marketplace main", state["errors"]["grok-build"])
        self.assertEqual(set(state["plugins"]["grok-build"].values()), {"pending"})
        self.assertEqual(state["proofs"]["grok-build"], {})
        self.assertLessEqual(len(reads), 4)
        self.assertFalse(self.calls)
        self.head = COMMIT
        self.poll(1, success=True)

    def test_opencode_revalidates_first_target_after_remote_check(self):
        self.populate_clients()
        self.poll(0, success=True)
        name = "geldmacher-design"
        self.open_package(name, COMMIT, stale=True)
        looked_up = []

        def api(path):
            if path == f"git/ref/tags/{self.tag}":
                looked_up.append(path)
                if len(looked_up) == 2:
                    self.rows.pop(name)
                    self.configure_opencode(self.rows)
            return self.api(path)

        with patch.object(local, "api", api):
            state = self.poll(1, success=True)
        self.assertFalse(self.calls)
        self.assertNotIn(name, state["inventory"]["opencode"])

    def test_grok_branch_change_and_partial_inventory_survive_restart(self):
        self.populate_clients()
        host, name, moved = "grok-build", "geldmacher-security", "f" * 40
        root = self.grok / name
        self.populate(host, name, root / self.old)
        self.populate(host, name, root / moved)
        (root / moved / "index.mjs").write_text("partial copy")
        self.poll(0, success=True)
        baseline = local.STATUS.read_bytes()

        def advance(*args, **kwargs):
            if args == ("opencode", "plugin", "list") and (cold or self.calls):
                self.head = moved
            return self.cli(*args, **kwargs)

        with patch.object(local, "api", self.equivalent_api), patch.object(local, "command", advance):
            for cold in (True, False):
                with self.subTest(cold=cold):
                    self.head = COMMIT
                    self.calls.clear()
                    if cold:
                        local.STATUS.unlink()
                    else:
                        local.STATUS.write_bytes(baseline)
                        self.open_package(name, COMMIT, stale=True)
                        self.on_update = lambda: self.open_package(name, COMMIT)
                    with self.unreadable_directory(self.grok / "geldmacher-design"):
                        state = self.poll(1)
                    self.assertIn("PermissionError", state["errors"][host])
                    self.assertEqual(state["head"], moved)
                    self.assertEqual(state["plugins"][host][name], "pending")
                    self.assertEqual(state["proofs"][host][name]["rejected"], moved)
                    self.assertEqual([cmd[0] for cmd in self.calls], [] if cold else ["opencode"])
                    for rev in (COMMIT, moved):
                        (root / rev).rename(self.home / rev)
                    self.on_update = lambda: None
                    state = self.poll(2)
                    self.assertNotIn(host, state["done"])
                    self.assertEqual(state["proofs"][host][name]["rejected"], moved)
                    for rev in (COMMIT, moved):
                        (self.home / rev).rename(root / rev)

    def test_partial_grok_scan_rechecks_late_main_without_repeating_a_write(self):
        self.populate_clients()
        name, host, moved = "geldmacher-security", "grok-build", "f" * 40
        root = self.grok / name
        self.populate(host, name, root / self.old)
        self.populate(host, name, root / moved)
        (root / moved / "index.mjs").write_text("partial")
        inventory = local.grok_inventory
        scans = []

        def advance(expected):
            result = inventory(expected)
            scans.append(self.head)
            self.head = moved
            return result

        with patch.object(local, "api", self.equivalent_api):
            with self.unreadable_directory(self.grok / "geldmacher-design"), \
                    patch.object(local, "grok_inventory", advance):
                state = self.poll(0)
            # The partial observation must also be confirmed after the last source read.
            self.assertEqual(scans, [COMMIT, moved, moved])
            self.assertIn("PermissionError", state["errors"][host])
            self.assertEqual(state["head"], moved)
            self.assertEqual(state["proofs"][host][name]["rejected"], moved)
            self.assertNotIn(host, state["done"])
            self.assertNotIn("grok_retry", state)
            self.assertFalse(self.calls)
            for rev in (COMMIT, moved):
                (root / rev).rename(self.home / rev)
            self.assertEqual(self.poll(1)["proofs"][host][name]["rejected"], moved)
            self.populate(host, name, root / moved)
            self.compare_polls(2, success=True)
            self.assertEqual(len(self.calls), 1)

    def test_registration_changes_during_last_remote_check_cancel_each_native_write(self):
        self.populate_clients()
        name = "geldmacher-security"
        baseline = self.poll(0, success=True)
        for host, folder in (("codex", local.codex_path(name, "1.0.0")),
                             ("opencode", self.open_package(name, COMMIT)),
                             ("grok-build", self.grok / name / COMMIT)):
            for change_at in (2, 3, 4):
                with self.subTest(host=host, tag_read=change_at):
                    local.save(baseline)
                    self.calls.clear()
                    self.populate_clients()
                    row = next(r for r in self.codex_rows if r["name"] == name)
                    (folder / "index.mjs").write_text("old")
                    reads = []

                    def change(path):
                        if path == f"git/ref/tags/{self.tag}":
                            reads.append(path)
                            if len(reads) == change_at:
                                if host == "codex":
                                    row["enabled"] = False
                                if host == "opencode":
                                    self.rows.pop(name)
                                    self.configure_opencode(self.rows)
                        return self.api(path)

                    def listing(*args, **kwargs):
                        if host == "grok-build" and args[0] == "cursor-agent" and "list" in args:
                            if len(reads) >= change_at:
                                return b"[]"
                        return self.cli(*args, **kwargs)

                    with patch.object(local, "api", change), patch.object(local, "command", listing):
                        state = self.poll(1, success=host != "grok-build")
                    self.assertGreaterEqual(len(reads), change_at)
                    self.assertFalse(self.calls)
                    self.assertEqual(state.get("grok_retry", {}).get("attempts", 0), 0)
                    if host == "grok-build":
                        self.assertIn("source", state["errors"][host])
                    else:
                        status = "disabled" if host == "codex" else "removed"
                        self.assertEqual(state["plugins"][host][name], status)
                    row["enabled"] = True
                    self.populate(host, name, folder)
                    self.rows[name] = COMMIT
                    self.configure_opencode(self.rows)
                    self.poll(2, success=True)

    def test_codex_write_invalidates_later_hosts_even_when_main_is_unchanged(self):
        self.populate_clients()
        name, host = "geldmacher-security", "grok-build"
        root = self.grok / name
        self.populate(host, name, root / self.old)
        self.poll(0, success=True)
        folder = local.codex_path(name, "1.0.0")
        (folder / "index.mjs").write_text("old")

        def concurrent_changes():
            if self.calls[-1][0] == "codex":
                self.populate("codex", name, folder)
                (root / COMMIT / "index.mjs").write_text("partial")
                self.open_package(name, COMMIT, stale=True)

        self.on_update = concurrent_changes
        state = self.poll(1)
        self.assertEqual([cmd[0] for cmd in self.calls], ["codex", "opencode", "cursor-agent"])
        self.assertEqual(set(state["done"]), {"codex"})
        self.assertEqual(state["plugins"]["opencode"][name], "pending")
        self.assertEqual(state["proofs"][host][name]["rejected"], COMMIT)
        (root / COMMIT).rename(self.home / "gone")
        self.open_package(name, COMMIT)
        self.assertEqual(self.poll(2)["proofs"][host][name]["rejected"], COMMIT)
        self.populate(host, name, root / COMMIT)
        self.compare_polls(3, success=True)

    def test_opencode_conflicting_copies_with_same_timestamp_are_order_independent(self):
        self.populate_clients()
        name = "geldmacher-security"
        folder = self.open_package(name, COMMIT)
        self.poll(0, success=True)
        original = folder.parents[1]
        duplicate = original.parent / "999999999"
        shutil.copytree(original, duplicate)
        other = duplicate / "node_modules" / name
        (other / "index.mjs").write_text("wrong")
        self.assertEqual((folder / "package.json").stat().st_mtime_ns, (other / "package.json").stat().st_mtime_ns)
        roots = list(local.opencode_cache_roots())
        before = local.STATUS.read_bytes()
        for reverse in (False, True):
            with self.subTest(reverse=reverse), patch.object(
                    local, "opencode_cache_roots", lambda: iter(sorted(roots, reverse=reverse))):
                local.STATUS.write_bytes(before)
                state = self.compare_polls(1)
                self.assertEqual(state["plugins"]["opencode"][name], "pending")
                self.assertNotIn(name, state["proofs"]["opencode"])
                self.assertFalse(self.calls)
        self.populate("opencode", name, other)
        shutil.copystat(folder / "package.json", other / "package.json")
        self.compare_polls(2, success=True)
        self.assertFalse(self.calls)

    def test_opencode_partial_replacement_never_revives_old_duplicate(self):
        self.populate_clients()
        name = "geldmacher-security"
        folder = self.open_package(name, COMMIT)
        self.poll(0, success=True)
        original = folder.parents[1]
        duplicate = original.parent / "999999999"
        shutil.copytree(original, duplicate)
        other = duplicate / "node_modules" / name
        (other / "index.mjs").write_text("wrong")
        later = (folder / "package.json").stat().st_mtime + 10
        os.utime(other / "package.json", (later, later))
        self.poll(1)
        self.assertEqual(len(self.calls), 1)
        for path in (other / "package.json", duplicate / "package-lock.json"):
            with self.subTest(missing=path.name):
                path.rename(self.home / "replacing")
                try:
                    for tick in (2, 3):
                        state = self.compare_polls(tick)
                        self.assertEqual(state["plugins"]["opencode"][name], "pending")
                        self.assertNotIn(name, state["proofs"]["opencode"])
                        self.assertEqual(len(self.calls), 1)
                finally:
                    (self.home / "replacing").rename(path)
        lock = duplicate / "package-lock.json"
        original_lock = lock.read_bytes()
        for packages in ({}, {"node_modules/" + name: {}}):
            with self.subTest(packages=packages):
                lock.write_bytes(json_bytes({"packages": packages}))
                state = self.compare_polls(3)
                self.assertEqual(state["plugins"]["opencode"][name], "pending")
                self.assertEqual(len(self.calls), 1)
        lock.write_bytes(original_lock)
        self.on_update = lambda: self.populate("opencode", name, other)
        self.poll(4, success=True)
        self.assertEqual(len(self.calls), 2)
        self.compare_polls(5, success=True)

    def test_tag_change_during_discovery_blocks_initial_cached_and_resumed_success(self):
        self.populate_clients()
        name = "geldmacher-security"
        healthy = self.poll(0, success=True)
        self.open_package(name, COMMIT, stale=True)
        pending = self.poll(1)
        self.open_package(name, COMMIT)
        self.calls.clear()
        for phase, before in (("resume", pending), ("cached", healthy), ("initial", None)):
            with self.subTest(phase=phase):
                if before is None:
                    local.STATUS.unlink()
                else:
                    local.save(before)
                moved = []

                def listing(*args, **kwargs):
                    if args == ("opencode", "plugin", "list"):
                        moved.append(True)
                    return self.cli(*args, **kwargs)

                def changed(path):
                    if moved and path == f"git/ref/tags/{self.tag}":
                        return {"object": {"type": "commit", "sha": self.old}}
                    return self.api(path)

                with patch.object(local, "api", changed), patch.object(local, "command", listing):
                    state = self.poll(2)
                self.assertTrue(moved)
                self.assertFalse(state["done"])
                self.assertTrue(state.get("error"))
                self.assertFalse(self.calls)
                self.poll(3, success=True)

    def test_completion_is_not_persisted_before_the_final_source_confirmation(self):
        self.populate_clients()
        inspected = []
        original = local.grok_inventory

        def discovery(expected):
            inspected.append(True)
            return original(expected)

        def interrupted(path):
            if inspected and path == f"git/ref/tags/{self.tag}":
                raise SystemExit(137)
            return self.api(path)

        with patch.object(local, "grok_inventory", discovery), patch.object(local, "api", interrupted):
            with self.assertRaises(SystemExit):
                self.poll(0)
        disk = json.loads(local.STATUS.read_bytes())
        self.assertEqual(disk["done"], {})
        self.assertEqual(set(disk["inventory"]), set(local.HOSTS))
        self.assertEqual(set(self.poll(1, success=True)["done"]), set(local.HOSTS))
        self.assertFalse(self.calls)

    def test_last_selection_cannot_authorize_an_unpublished_branch(self):
        self.populate_clients()
        name = "geldmacher-security"
        self.poll(0, success=True)
        baseline = local.STATUS.read_bytes()
        for change, tag_read in (("branch", 3), ("rediscover", 3), ("revision", 3), ("registration", 4)):
            with self.subTest(change=change):
                local.STATUS.write_bytes(baseline)
                self.calls.clear()
                self.head = COMMIT
                self.populate_clients()
                self.open_package(name, COMMIT, stale=True)
                tags, switched = [], []

                def api(path):
                    if path == f"git/ref/tags/{self.tag}":
                        tags.append(path)
                    return self.api(path)

                def listing(*args, **kwargs):
                    if args == ("opencode", "plugin", "list") and len(tags) == tag_read and not switched:
                        switched.append(True)
                        self.head = self.old
                        if change == "rediscover":
                            self.rows.pop("geldmacher-design")
                            self.configure_opencode(self.rows)
                        if change == "revision":
                            self.open_package(name, self.old, stale=True)
                    return self.cli(*args, **kwargs)

                with patch.object(local, "api", api), patch.object(local, "command", listing):
                    state = self.poll(1)
                self.assertTrue(switched)
                self.assertFalse(self.calls)
                self.assertNotIn("opencode", state["done"])
                self.assertIn("matching host packages", state["errors"]["opencode"])

    def test_changed_revision_needs_a_new_decision_even_for_the_same_source(self):
        self.populate_clients()
        name = "geldmacher-security"
        self.poll(0, success=True)
        self.open_package(name, COMMIT, stale=True)
        tags, selected = [], []

        def api(path):
            if path == f"git/ref/tags/{self.tag}":
                tags.append(path)
            return self.api(path)

        def listing(*args, **kwargs):
            if args == ("opencode", "plugin", "list") and len(tags) >= 3:
                revision = self.old if self.rows[name] == COMMIT else COMMIT
                self.open_package(name, revision, stale=True)
                selected.append(revision)
            return self.cli(*args, **kwargs)

        with patch.object(local, "api", api), patch.object(local, "command", listing):
            state = self.poll(1)
        self.assertTrue(selected)
        self.assertLessEqual(len(selected), 4)
        self.assertEqual(state["plugins"]["opencode"][name], "pending")
        self.assertFalse(self.calls)
        self.on_update = lambda: self.open_package(name, COMMIT)
        self.poll(2, success=True)
        self.assertEqual(len(self.calls), 1)

    def test_native_write_expires_other_hosts_in_all_six_orders(self):
        self.populate_clients()
        name = "geldmacher-security"
        folders = {"codex": local.codex_path(name, "1.0.0"),
                   "opencode": self.open_package(name, COMMIT),
                   "grok-build": self.grok / name / COMMIT}
        self.poll(0, success=True)
        baseline = local.STATUS.read_bytes()
        for writer in folders:
            for affected in folders.keys() - {writer}:
                with self.subTest(writer=writer, affected=affected):
                    local.STATUS.write_bytes(baseline)
                    self.calls.clear()
                    self.populate_clients()
                    (folders[writer] / "index.mjs").write_text("stale")

                    def concurrent_change():
                        if len(self.calls) == 1:
                            self.populate(writer, name, folders[writer])
                            (folders[affected] / "index.mjs").write_text("changed during update")

                    self.on_update = concurrent_change
                    state = self.poll(1)
                    self.assertIn(writer, state["done"])
                    self.assertNotIn(affected, state["done"])
                    self.assertEqual(state["plugins"][affected][name], "pending")
                    self.assertNotIn("sha256", state["proofs"][affected].get(name, {}))
                    # An earlier host can only be inspected in the confirmation phase.
                    earlier = list(folders).index(affected) < list(folders).index(writer)
                    self.assertEqual(len(self.calls), 1 if earlier else 2)
                    self.populate(affected, name, folders[affected])
                    self.compare_polls(2, success=True)

    def test_expired_success_is_not_restored_after_a_failed_or_interrupted_write(self):
        self.populate_clients()
        name = "geldmacher-security"
        folders = {"codex": local.codex_path(name, "1.0.0"),
                   "opencode": self.open_package(name, COMMIT),
                   "grok-build": self.grok / name / COMMIT}
        self.poll(0, success=True)
        baseline = local.STATUS.read_bytes()
        for writer, affected in (("opencode", "codex"), ("grok-build", "opencode"), ("grok-build", "codex")):
            for interrupted in (False, True):
                with self.subTest(writer=writer, affected=affected, interrupted=interrupted):
                    local.STATUS.write_bytes(baseline)
                    self.calls.clear()
                    self.populate_clients()
                    (folders[writer] / "index.mjs").write_text("stale")

                    def failed_update():
                        self.populate(writer, name, folders[writer])
                        (folders[affected] / "index.mjs").write_text("changed")
                        if interrupted:
                            raise SystemExit(137)
                        raise OSError("command failed")

                    self.on_update = failed_update
                    if interrupted:
                        with self.assertRaises(SystemExit):
                            self.poll(1)
                    else:
                        self.poll(1)
                    disk = json.loads(local.STATUS.read_bytes())
                    self.assertNotIn(affected, disk["done"])
                    self.assertNotIn(name, disk["proofs"][affected])
                    self.assertEqual(disk["plugins"][affected][name], "pending")
                    self.assertEqual(len(self.calls), 1)
                    self.on_update = lambda: None
                    self.assertNotIn(affected, self.poll(2)["done"])
                    self.populate(affected, name, folders[affected])
                    self.poll(3, success=True)
                    self.assertEqual(len(self.calls), 2)

    def test_missing_lock_entry_with_an_unrelated_dependency_is_not_an_absent_package(self):
        self.populate_clients()
        name = "geldmacher-security"
        folder = self.open_package(name, COMMIT)
        self.poll(0, success=True)
        baseline = local.STATUS.read_bytes()
        old = folder.parents[1]
        duplicate = old.parent / "999999999"
        for older_copy in (False, True):
            with self.subTest(older_copy=older_copy):
                local.STATUS.write_bytes(baseline)
                self.calls.clear()
                self.populate("opencode", name, folder)
                if older_copy:
                    shutil.copytree(old, duplicate)
                newest = duplicate if older_copy else old
                package = newest / "node_modules" / name
                lock = newest / "package-lock.json"
                valid = lock.read_bytes()
                (package / "index.mjs").write_text("wrong")
                later = (folder / "package.json").stat().st_mtime + 10
                os.utime(package / "package.json", (later, later))
                self.poll(1)
                self.assertEqual(len(self.calls), 1)
                entries = {"node_modules/other-lib": {"version": "1.0.0", "resolved": "file:other-lib"}}
                lock.write_bytes(json_bytes({"packages": entries}))
                try:
                    for tick in (2, 3):
                        state = self.compare_polls(tick)
                        self.assertEqual(state["plugins"]["opencode"][name], "pending")
                        self.assertNotIn(name, state["proofs"]["opencode"])
                        self.assertEqual(state["plugins"]["opencode"]["geldmacher-design"], "verified")
                        self.assertEqual(len(self.calls), 1)
                finally:
                    lock.write_bytes(valid)
                self.populate("opencode", name, package)
                self.poll(4, success=True)

    def test_grok_rejection_is_durable_before_the_next_interruptible_operation(self):
        host, name, moved = "grok-build", "geldmacher-security", "f" * 40
        self.populate_clients()
        root = self.grok / name
        self.populate(host, name, root / self.old)
        self.poll(0, success=True)
        baseline = local.STATUS.read_bytes()
        original_digest = local.local_digest
        inventory = local.grok_inventory
        for phase in ("cached", "before-write", "final-retry"):
            with self.subTest(phase=phase):
                self.head = COMMIT
                self.calls.clear()
                local.STATUS.write_bytes(baseline)
                if phase != "cached":
                    local.STATUS.unlink()
                wrong = moved if phase == "final-retry" else COMMIT
                bad = self.populate(host, name, root / wrong)
                (bad / "index.mjs").write_text("wrong")
                seen = []

                def discover(expected):
                    result = inventory(expected)
                    if phase == "final-retry":
                        self.head = moved
                    return result

                def digest(folder, client):
                    result = original_digest(folder, client)
                    if client == host and folder == bad:
                        self.assertNotEqual(result, local.release_digest(host, name, COMMIT))
                        seen.append(folder)
                    return result

                def interrupt(path):
                    if seen and path == f"git/ref/tags/{self.tag}":
                        raise SystemExit(137)
                    return self.equivalent_api(path)

                with patch.object(local, "grok_inventory", discover), patch.object(local, "api", interrupt), \
                        patch.object(local, "local_digest", digest), self.assertRaises(SystemExit):
                    self.poll(1)
                self.assertTrue(seen)
                disk = json.loads(local.STATUS.read_bytes())
                self.assertNotIn(host, disk["done"])
                self.assertEqual(disk["plugins"][host][name], "pending")
                self.assertEqual(disk["proofs"][host][name]["rejected"], wrong)
                self.assertFalse(self.calls)
                for rev in {COMMIT, wrong}:
                    (root / rev).rename(self.home / (phase + rev))
                with patch.object(local, "api", self.equivalent_api):
                    state = self.poll(2)
                    self.assertEqual(state["proofs"][host][name]["rejected"], wrong)
                    self.assertNotIn(host, state["done"])
                    self.populate(host, name, root / wrong)
                    self.poll(3, success=True)
                self.populate(host, name, root / COMMIT)

    def test_grok_rejection_survives_interruption_while_reading_another_plugin(self):
        self.populate_clients()
        host, name = "grok-build", "geldmacher-design"
        root = self.grok / name
        self.populate(host, name, root / self.old)
        self.poll(0, success=True)
        (root / COMMIT / "index.mjs").write_text("wrong")
        original = local.local_digest
        seen = []

        def interrupt(folder, client):
            if client == host and seen:
                raise SystemExit(137)
            result = original(folder, client)
            if client == host and folder == root / COMMIT:
                seen.append(folder)
            return result

        with patch.object(local, "local_digest", interrupt), self.assertRaises(SystemExit):
            self.poll(1)
        self.assertEqual(json.loads(local.STATUS.read_bytes())["proofs"][host][name]["rejected"], COMMIT)
        (root / COMMIT).rename(self.home / "replacing")
        self.assertEqual(self.poll(2)["plugins"][host][name], "pending")

    def test_opencode_listing_order_does_not_change_the_update_decision(self):
        self.populate_clients()
        baseline = self.poll(0, success=True)
        for count, alternate in product((1, 2, 4), (False, True)):
            with self.subTest(count=count, alternate=alternate):
                local.save(baseline)
                self.calls.clear()
                self.populate_clients()
                stale = list(self.rows)[:count]
                for name in stale:
                    self.open_package(name, COMMIT, stale=True)
                listings = []

                def listing(*args, **kwargs):
                    data = self.cli(*args, **kwargs)
                    if args == ("opencode", "plugin", "list"):
                        if alternate and len(listings) % 2:
                            data = b"".join(reversed(data.splitlines(keepends=True)))
                        listings.append(data)
                    return data

                self.on_update = lambda: self.open_package(self.calls[-1][-1].split("/")[-1], COMMIT)
                with patch.object(local, "command", listing):
                    state = self.poll(1, success=True)
                    self.compare_polls(2, success=True)
                self.assertEqual(len(set(listings)), 2 if alternate else 1)
                self.assertEqual(state["done"]["opencode"], sorted(self.rows))
                self.assertCountEqual([cmd[-1] for cmd in self.calls], [local.OPEN_SOURCE + n for n in stale])

    def test_inaccessible_shared_cache_with_a_partial_marketplace_lock_blocks_fallback(self):
        self.populate_clients()
        name, other = "geldmacher-security", "geldmacher-design"
        original = self.open_package(name, COMMIT).parents[1]
        source = self.open_package(other, COMMIT).parents[1]
        self.rows.pop(other)
        self.configure_opencode(self.rows)
        baseline = self.poll(0, success=True)
        for duplicate in (False, True):
            with self.subTest(duplicate=duplicate):
                local.save(baseline)
                self.calls.clear()
                root = original
                if duplicate:
                    root = original.parent / "999999999"
                    shutil.copytree(original, root)
                modules = root / "node_modules"
                lock = root / "package-lock.json"
                valid = lock.read_bytes()
                shutil.copytree(source / "node_modules" / other, modules / other)
                shared = json.loads(valid)
                shared["packages"].update(json.loads((source / "package-lock.json").read_bytes())["packages"])
                lock.write_bytes(json_bytes(shared))
                (modules / name / "index.mjs").write_text("damaged")
                later = (original / "node_modules" / name / "package.json").stat().st_mtime + 10
                os.utime(modules / name / "package.json", (later, later))
                self.poll(1)
                self.assertEqual(len(self.calls), 1)
                shared["packages"].pop("node_modules/" + name)
                lock.write_bytes(json_bytes(shared))
                try:
                    with self.unreadable_directory(modules):
                        for tick in (2, 3):
                            state = self.compare_polls(tick)
                            self.assertEqual(state["plugins"]["opencode"][name], "pending")
                            self.assertNotIn(name, state["proofs"]["opencode"])
                            self.assertNotIn("opencode", state["done"])
                            self.assertEqual(len(self.calls), 1)
                    self.compare_polls(4)
                    self.assertEqual(len(self.calls), 1)
                finally:
                    (modules / other).rename(self.home / f"other-{duplicate}")
                    lock.write_bytes(valid)
                    self.populate("opencode", name, modules / name)
                self.compare_polls(5, success=True)

    @contextmanager
    def during_final_source_check(self, change, *, on_main=False):
        tags, changes = [], []

        def api(path):
            if path == f"git/ref/tags/{self.tag}":
                tags.append(path)
            if len(tags) == 4 and not changes and (not on_main or path == "commits/main"):
                changes.append(path)
                change()
            return self.api(path)

        with patch.object(local, "api", api):
            yield
        self.assertEqual(len(changes), 1)

    def test_repair_during_final_source_check_cancels_writes_and_retry_reservations(self):
        self.populate_clients()
        name = "geldmacher-security"
        folders = {"codex": local.codex_path(name, "1.0.0"),
                   "opencode": self.open_package(name, COMMIT),
                   "grok-build": self.grok / name / COMMIT}
        baseline = self.poll(0, success=True)
        for host, on_main in product(folders, (False, True)):
            with self.subTest(host=host, on_main=on_main):
                local.save(baseline)
                self.calls.clear()
                folder = folders[host]
                (folder / "index.mjs").write_text("stale")
                with self.during_final_source_check(lambda: self.populate(host, name, folder), on_main=on_main):
                    state = self.poll(1, success=True)
                self.assertFalse(self.calls)
                self.assertNotIn("grok_retry", state)
                self.assertEqual(state["plugins"][host][name], "verified")
                self.assertEqual(state["proofs"][host][name]["sha256"], state["references"][host][name])
                self.compare_polls(2, success=True)

    def test_opencode_late_lock_loss_blocks_only_the_affected_package(self):
        self.populate_clients()
        name, other = list(self.rows)[:2]
        baseline = self.poll(0, success=True)
        for on_main in (False, True):
            with self.subTest(on_main=on_main):
                local.save(baseline)
                self.calls.clear()
                folder = self.open_package(name, COMMIT, stale=True)
                self.open_package(other, COMMIT, stale=True)
                lock = folder.parents[1] / "package-lock.json"
                valid = lock.read_bytes()
                self.on_update = lambda: self.open_package(self.calls[-1][-1].split("/")[-1], COMMIT)
                with self.during_final_source_check(lambda: lock.write_bytes(b'{"packages":{}}'), on_main=on_main):
                    state = self.poll(1)
                self.assertIn(name, state["errors"]["opencode"])
                self.assertEqual(state["plugins"]["opencode"][name], "pending")
                self.assertNotIn(name, state["proofs"]["opencode"])
                self.assertEqual(state["plugins"]["opencode"][other], "verified")
                self.assertEqual([cmd[-1] for cmd in self.calls], [local.OPEN_SOURCE + other])
                self.compare_polls(2)
                lock.write_bytes(valid)
                self.poll(3, success=True)
                self.assertEqual([cmd[-1] for cmd in self.calls], [local.OPEN_SOURCE + n for n in (other, name)])

    def test_later_writes_expire_successes_of_a_partially_verified_host(self):
        self.populate_clients()
        name, missing = "geldmacher-security", "geldmacher-design"
        folders = {"codex": local.codex_path(name, "1.0.0"),
                   "opencode": self.open_package(name, COMMIT),
                   "grok-build": self.grok / name / COMMIT}
        baseline = self.poll(0, success=True)
        pairs = (("codex", "opencode"), ("codex", "grok-build"), ("opencode", "grok-build"))
        for (earlier, writer), outcome in product(pairs, ("success", "failure", "interrupt")):
            with self.subTest(earlier=earlier, writer=writer, outcome=outcome):
                local.save(baseline)
                self.calls.clear()
                self.populate_clients()
                if earlier == "codex":
                    self.codex_rows = [r for r in self.codex_rows if r["name"] != missing]
                else:
                    self.rows.pop(missing)
                (folders[writer] / "index.mjs").write_text("stale")
                at_write = []

                def update():
                    at_write.append(json.loads(local.STATUS.read_bytes()))
                    self.populate(writer, name, folders[writer])
                    (folders[earlier] / "index.mjs").write_text("changed")
                    if outcome == "interrupt":
                        raise SystemExit(137)
                    if outcome == "failure":
                        raise OSError("command failed")

                self.on_update = update
                if outcome == "interrupt":
                    with self.assertRaises(SystemExit):
                        self.poll(1)
                else:
                    self.poll(1)
                disk = json.loads(local.STATUS.read_bytes())
                self.assertEqual(len(at_write), 1)
                for state in (at_write[0], disk):
                    self.assertNotIn(earlier, state["done"])
                    self.assertIn(earlier, state["errors"])
                    self.assertEqual(state["plugins"][earlier][missing], "pending")
                    self.assertEqual(state["plugins"][earlier][name], "pending")
                    self.assertNotIn(name, state["proofs"][earlier])
                if outcome != "interrupt":
                    self.assertEqual(disk["plugins"][earlier]["geldmacher-workflow"], "verified")
                self.populate_clients()
                self.compare_polls(2, success=True)
                self.assertEqual(len(self.calls), 1)

    def test_exclusive_cache_evidence_expires_with_the_directory_or_lock(self):
        self.populate_clients()
        name, owner = "geldmacher-security", "geldmacher-design"
        original = self.open_package(name, COMMIT)
        modules = self.open_package(owner, COMMIT).parent
        lock = modules.parent / "package-lock.json"
        valid = lock.read_bytes()
        for change in ("none", "lock", "contents", "replacement"):
            with self.subTest(change=change):
                self.poll(0, success=True)
                info = modules.stat()
                if change == "lock":
                    lock.write_bytes(valid + b"\n")
                if change == "replacement":
                    modules.rename(self.home / "previous")
                    shutil.copytree(self.home / "previous", modules)
                if change in ("contents", "replacement"):
                    shutil.copytree(original, modules / name)
                    (modules / name / "index.mjs").write_text("wrong")
                    # Replacing the directory can preserve its timestamp.
                    stamp = info.st_mtime_ns + (0 if change == "replacement" else 10**9)
                    os.utime(modules, ns=(info.st_atime_ns, stamp))
                try:
                    with self.unreadable_directory(modules):
                        state = self.compare_polls(1)
                        self.assertEqual(state["plugins"]["opencode"][owner], "pending")
                        self.assertEqual(state["plugins"]["opencode"][name], "pending")
                        self.assertNotIn(name, state["proofs"]["opencode"])
                        self.assertFalse(self.calls)
                finally:
                    lock.write_bytes(valid)
                    if change in ("contents", "replacement"):
                        (modules / name).rename(self.home / change)
                self.compare_polls(2, success=True)

    def test_repair_does_not_transfer_a_write_to_a_newly_stale_sibling(self):
        self.populate_clients()
        name, sibling = "geldmacher-security", "geldmacher-design"
        baseline = self.poll(0, success=True)
        for host in local.HOSTS:
            with self.subTest(host=host):
                local.save(baseline)
                self.calls.clear()
                self.populate_clients()

                def folder(plugin):
                    if host == "codex":
                        return local.codex_path(plugin, "1.0.0")
                    if host == "grok-build":
                        return self.grok / plugin / COMMIT
                    return self.open_package(plugin, COMMIT)

                target, other = folder(name), folder(sibling)
                (target / "index.mjs").write_text("stale")
                tags, writes = [], []

                def api(path):
                    if path == f"git/ref/tags/{self.tag}":
                        tags.append(path)
                    if len(tags) == 4 and path == "commits/main":
                        self.populate(host, name, target)
                        (other / "index.mjs").write_text("changed")
                    return self.api(path)

                self.on_update = lambda: writes.append(len(tags))
                with patch.object(local, "api", api):
                    state = self.poll(1)
                self.assertEqual(state["plugins"][host][name], "verified")
                self.assertEqual(state["plugins"][host][sibling], "pending")
                self.assertNotIn("sha256", state["proofs"][host].get(sibling, {}))
                self.assertNotIn(host, state["done"])
                self.assertTrue(all(count > 4 for count in writes))
                self.assertLessEqual(len(writes), 1)
                if host == "opencode":
                    self.assertTrue(all(cmd[-1] == local.OPEN_SOURCE + sibling for cmd in self.calls))
                self.populate(host, sibling, other)
                self.compare_polls(2, success=True)

    def test_grok_desktop_fills_empty_directory_during_last_main_check(self):
        self.populate_clients()
        host, name = "grok-build", "geldmacher-security"
        folder = self.grok / name / COMMIT
        self.poll(0, success=True)
        folder.rename(self.home / "previous")
        with self.during_final_source_check(lambda: self.populate(host, name, folder), on_main=True):
            state = self.poll(1, success=True)
        self.assertIn(name, state["done"][host])
        self.assertNotIn("grok_retry", state)
        self.assertFalse(self.calls)
        self.compare_polls(2, success=True)

    def package_folder(self, host, name):
        if host == "codex":
            return local.codex_path(name, self.expected[name])
        if host == "grok-build":
            return self.grok / name / COMMIT
        return self.open_package(name, COMMIT)

    @contextmanager
    def change_during_lookup(self, changes):
        # Each event is keyed by the tag lookup and the remote call within
        # that validation round. Do not silently pass if a boundary is skipped.
        remaining = dict(changes)
        tags = []

        def api(path):
            if path == f"git/ref/tags/{self.tag}":
                tags.append(path)
                phase = "tag"
            elif path == "commits/main":
                phase = "main"
            else:
                return self.api(path)
            event = remaining.pop((len(tags), phase), None)
            if event:
                event()
            return self.api(path)

        with patch.object(local, "api", api):
            yield tags
        self.assertFalse(remaining)

    def test_early_repair_cannot_confirm_a_later_damaged_sibling(self):
        self.populate_clients()
        name, sibling = "geldmacher-security", "geldmacher-design"
        baseline = self.poll(0, success=True)
        for host, repair_at, phase in product(local.HOSTS, (2, 3), ("tag", "main")):
            with self.subTest(host=host, repair_at=repair_at, phase=phase):
                local.save(baseline)
                self.calls.clear()
                self.populate_clients()
                target = self.package_folder(host, name)
                other = self.package_folder(host, sibling)
                (target / "index.mjs").write_text("stale")
                events = {
                    (repair_at, "tag"): lambda: self.populate(host, name, target),
                    (repair_at + 1, phase): lambda: (other / "index.mjs").write_text("damaged"),
                }
                writes = []
                with self.change_during_lookup(events) as tags:
                    self.on_update = lambda: writes.append(len(tags))
                    state = self.poll(1)
                self.assertNotIn(host, state["done"])
                self.assertEqual(state["plugins"][host][sibling], "pending")
                self.assertNotIn("sha256", state["proofs"][host].get(sibling, {}))
                self.assertTrue(all(at > repair_at + 1 for at in writes))
                self.assertLessEqual(len(writes), 1)
                if host == "opencode":
                    self.assertTrue(all(cmd[-1] == local.OPEN_SOURCE + sibling for cmd in self.calls))
                self.populate(host, sibling, other)
                self.compare_polls(2, success=True)

    def test_success_without_a_write_rechecks_bytes_after_source_validation(self):
        self.populate_clients()
        name = "geldmacher-security"
        baseline = self.poll(0, success=True)
        for host, forced in product(local.HOSTS, (False, True)):
            with self.subTest(host=host, forced=forced):
                local.save(baseline)
                self.populate_clients()
                folder = self.package_folder(host, name)
                events = {(2 if forced else 1, "main"): lambda: (folder / "index.mjs").write_text("changed")}
                with self.change_during_lookup(events), (
                        patch.object(local, "complete", return_value=False) if forced else nullcontext()):
                    state = self.poll(1)
                self.assertNotIn(host, state["done"])
                self.assertEqual(state["plugins"][host][name], "pending")
                self.assertNotIn("sha256", state["proofs"][host].get(name, {}))
                self.assertFalse(self.calls)
                self.populate(host, name, folder)
                self.compare_polls(2, success=True)

    def test_main_lookup_cannot_authorize_an_expired_registration(self):
        self.populate_clients()
        name = "geldmacher-security"
        baseline = self.poll(0, success=True)
        for host, at in product(local.HOSTS, (2, 3, 4)):
            with self.subTest(host=host, at=at):
                local.save(baseline)
                self.calls.clear()
                self.populate_clients()
                row = next(r for r in self.codex_rows if r["name"] == name)
                folder = self.package_folder(host, name)
                (folder / "index.mjs").write_text("stale")
                changed = []

                def change():
                    changed.append(True)
                    if host == "codex":
                        row["enabled"] = False
                    if host == "opencode":
                        self.open_package(name, self.old)

                def listing(*args, **kwargs):
                    if host == "grok-build" and changed and args[0] == "cursor-agent" and "list" in args:
                        return b"[]"
                    return self.cli(*args, **kwargs)

                with self.change_during_lookup({(at, "main"): change}), patch.object(local, "command", listing):
                    state = self.poll(1, success=host != "grok-build")
                self.assertFalse(self.calls)
                self.assertNotIn("grok_retry", state)
                if host == "codex":
                    self.assertEqual(state["plugins"][host][name], "disabled")
                elif host == "opencode":
                    self.assertEqual(state["proofs"][host][name]["verified"], [self.old[:7]])
                else:
                    self.assertIn("source", state["errors"][host])
                self.populate_clients()
                self.compare_polls(2, success=True)

    def test_restored_unreadable_directory_does_not_prove_exclusive_ownership(self):
        self.populate_clients()
        name, owner = "geldmacher-security", "geldmacher-design"
        original = self.open_package(name, COMMIT)
        modules = self.open_package(owner, COMMIT).parent
        for registered in (False, True):
            with self.subTest(registered=registered):
                if registered:
                    self.rows[owner] = COMMIT
                else:
                    self.rows.pop(owner)
                self.configure_opencode(self.rows)
                self.poll(0, success=True)
                before = modules.stat()
                restored = self.home / f"restored-{registered}"
                shutil.copytree(modules, restored)
                newer = shutil.copytree(original, restored / name)
                (newer / "index.mjs").write_text("wrong")
                later = (original / "package.json").stat().st_mtime + 10
                os.utime(newer / "package.json", (later, later))
                shutil.copystat(modules, restored)
                shutil.copytree(restored, modules, dirs_exist_ok=True)
                self.assertEqual(before.st_ino, modules.stat().st_ino)
                self.assertEqual(before.st_mtime_ns, modules.stat().st_mtime_ns)
                try:
                    with self.unreadable_directory(modules):
                        for tick in (1, 2):
                            state = self.compare_polls(tick)
                            self.assertEqual(state["plugins"]["opencode"][name], "pending")
                            self.assertNotIn(name, state["proofs"]["opencode"])
                            self.assertNotIn("opencode", state["done"])
                    self.compare_polls(3)
                    self.assertFalse(self.calls)
                finally:
                    (modules / name).rename(self.home / f"bad-{registered}")
                self.compare_polls(4, success=True)

    def test_duplicate_opencode_registrations_are_order_independent_and_isolated(self):
        self.populate_clients()
        name, other = "geldmacher-security", "geldmacher-design"
        self.open_package(name, self.old, stale=True)
        self.rows[name] = COMMIT
        baseline = self.poll(0, success=True)
        for conflicting, order in product((False, True), ("before", "after", "alternating")):
            with self.subTest(conflicting=conflicting, order=order):
                local.save(baseline)
                self.calls.clear()
                self.open_package(other, COMMIT, stale=True)
                rev = self.old if conflicting else COMMIT
                extra = f"{name} {rev[:7]} {local.OPEN_SOURCE}{name}\n".encode()
                lists = []

                def listing(*args, **kwargs):
                    data = self.cli(*args, **kwargs)
                    if args == ("opencode", "plugin", "list"):
                        lists.append(True)
                        if order == "before" or (order == "alternating" and len(lists) % 2):
                            return extra + data
                        return data + extra
                    return data

                self.on_update = lambda: self.open_package(other, COMMIT)
                with patch.object(local, "command", listing):
                    state = self.poll(1, success=not conflicting)
                    self.compare_polls(2, success=not conflicting)
                self.assertEqual([cmd[-1] for cmd in self.calls], [local.OPEN_SOURCE + other])
                self.assertEqual(state["plugins"]["opencode"][other], "verified")
                if conflicting:
                    self.assertIn(name, state["errors"]["opencode"])
                    self.assertEqual(state["plugins"]["opencode"][name], "pending")
                    self.assertNotIn(name, state["proofs"]["opencode"])
                self.compare_polls(3, success=True)

    def test_partial_proofs_expire_before_failed_follow_up_and_recover_after_restart(self):
        self.populate_clients()
        name, missing = "geldmacher-security", "geldmacher-design"
        baseline = self.poll(0, success=True)
        for host, failure in product(("codex", "opencode"), ("release", "listing", "interrupted")):
            with self.subTest(host=host, failure=failure):
                local.save(baseline)
                self.populate_clients()
                folder = self.package_folder(host, name)
                if host == "codex":
                    self.codex_rows = [r for r in self.codex_rows if r["name"] != missing]
                else:
                    self.rows.pop(missing)
                partial = self.poll(1)
                self.assertNotIn(host, partial["done"])
                self.assertEqual(partial["plugins"][host][name], "verified")
                (folder / "index.mjs").write_text("broken")

                def api(path):
                    if path == "releases/latest":
                        if failure == "release":
                            raise OSError("offline")
                        if failure == "interrupted":
                            raise SystemExit(137)
                    return self.api(path)

                def listing(*args, **kwargs):
                    if failure == "listing" and args[0] == host and "list" in args:
                        raise OSError("no inventory")
                    return self.cli(*args, **kwargs)

                with patch.object(local, "api", api), patch.object(local, "command", listing):
                    if failure == "interrupted":
                        with self.assertRaises(SystemExit):
                            self.poll(2)
                    else:
                        self.poll(2)
                state = json.loads(local.STATUS.read_bytes())
                self.assertEqual(state["plugins"][host][name], "pending")
                self.assertNotIn(name, state["proofs"][host])
                self.assertEqual(state["inventory"][host], partial["inventory"][host])
                self.assertEqual(state["references"][host], partial["references"][host])
                self.assertFalse(self.calls)
                self.populate_clients()
                self.compare_polls(3, success=True)

    def test_source_changes_at_both_ends_of_the_write_window(self):
        self.populate_clients()
        name = "geldmacher-security"
        baseline = self.poll(0, success=True)

        def run(host, change=None, at=None):
            local.save(baseline)
            self.populate_clients()
            self.calls.clear()
            self.head = COMMIT
            (self.package_folder(host, name) / "index.mjs").write_text("stale")
            if host == "opencode":
                self.open_package("geldmacher-design", COMMIT, stale=True)
            client = "cursor-agent" if host == "grok-build" else host
            events = []
            changed = False

            def api(path):
                if path == f"git/ref/tags/{self.tag}":
                    events.append("tag")
                    if changed and change == "tag":
                        return {"object": {"type": "commit", "sha": self.old}}
                if path == "commits/main":
                    events.append("main")
                return self.api(path)

            def command(*args, **kwargs):
                nonlocal changed
                if args[0] == client:
                    if "list" in args:
                        if len(events) == at:
                            changed = True
                            if change == "main":
                                self.head = self.old
                        events.append("list")
                    else:
                        events.append("write")
                return self.cli(*args, **kwargs)

            with patch.object(local, "api", api), patch.object(local, "command", command):
                state = self.poll(1)
                if change:
                    self.assertTrue(changed)
                    self.assertFalse(state["done"])
                    self.assertNotIn("sha256", state["proofs"][host].get(name, {}))
                    calls = self.calls[:]
                    restart = self.poll(2)
                    self.assertFalse(restart["done"])
                    self.assertEqual(self.calls, calls)
                    self.assertEqual(restart.get("grok_retry"), state.get("grok_retry"))
            return state, events

        for host in local.HOSTS:
            # Locate the actual pair of listings, even if discovery changes.
            _, events = run(host)
            write = events.index("write")
            self.assertEqual(events[write - 4:write], ["list", "tag", "main", "list"])
            for change, closing in product(("main", "tag"), (False, True)):
                with self.subTest(host=host, change=change, closing=closing):
                    state, trace = run(host, change, write - 1 if closing else write - 4)
                    # Only the closing read can race with a validated source.
                    # Its one authorized action must be followed by a source check.
                    if closing:
                        self.assertEqual(len(self.calls), 1)
                        self.assertEqual(trace[write:write + 2], ["write", "tag"])
                        if change == "main":
                            self.assertEqual(trace[write + 2], "main")
                    else:
                        self.assertFalse(self.calls)
                    if closing and host == "grok-build":
                        self.assertEqual(state["grok_retry"]["attempts"], 1)
                    else:
                        self.assertNotIn("grok_retry", state)
                    self.head = COMMIT
                    self.populate_clients()
                    self.compare_polls(3, success=True)
                    self.assertEqual(len(self.calls), int(closing))

    def test_initial_cached_and_full_success_require_source_validation_after_last_list(self):
        self.populate_clients()
        baseline = self.poll(0, success=True)
        for mode, change in product(("initial", "cached", "full"), ("tag", "main")):
            with self.subTest(mode=mode, change=change):
                local.save(baseline)
                if mode == "initial":
                    local.STATUS.unlink()
                self.head = COMMIT
                lists, events = [], []

                def api(path):
                    if path == f"git/ref/tags/{self.tag}" and events and change == "tag":
                        return {"object": {"type": "commit", "sha": self.old}}
                    return self.api(path)

                def listing(*args, **kwargs):
                    if args == ("opencode", "plugin", "list"):
                        lists.append(args)
                        if len(lists) == 2:
                            events.append("changed")
                            if change == "main":
                                self.head = self.old
                    return self.cli(*args, **kwargs)

                force = patch.object(local, "complete", return_value=False) if mode == "full" else nullcontext()
                with force, patch.object(local, "api", api), patch.object(local, "command", listing):
                    state = self.poll(1)
                self.assertEqual(events, ["changed"])
                self.assertFalse(state["done"])
                self.assertTrue(state.get("error"))
                self.assertFalse(self.calls)
                self.head = COMMIT
                self.poll(2, success=True)

    def test_readable_directory_can_establish_absence_without_search_permission(self):
        self.populate_clients()
        name, owner = "geldmacher-security", "geldmacher-design"
        modules = self.open_package(owner, COMMIT).parent
        original = self.open_package(name, COMMIT)
        self.poll(0, success=True)
        mode = modules.stat().st_mode
        for shared in (False, True):
            with self.subTest(shared=shared):
                if shared:
                    shutil.copytree(original, modules / name)
                try:
                    modules.chmod(0o400)
                    if os.access(modules, os.X_OK):
                        self.skipTest("Process can bypass search permissions")
                    with self.assertRaises(PermissionError):
                        (modules / name).lstat()
                    self.assertEqual(name in os.listdir(modules), shared)
                    state = self.compare_polls(1)
                    self.assertEqual(state["plugins"]["opencode"][owner], "pending")
                    self.assertEqual(state["plugins"]["opencode"][name], "pending" if shared else "verified")
                    self.assertFalse(self.calls)
                finally:
                    modules.chmod(mode)

    def test_unreadable_single_package_swap_never_allows_fallback_or_write(self):
        self.populate_clients()
        name, owner = "geldmacher-security", "geldmacher-design"
        original = self.open_package(name, COMMIT)
        modules = self.open_package(owner, COMMIT).parent
        baseline = self.poll(0, success=True)
        restored = self.home / "replacement"
        restored.mkdir()
        newer = shutil.copytree(original, restored / name)
        (newer / "index.mjs").write_text("damaged")
        later = (original / "package.json").stat().st_mtime + 10
        os.utime(newer / "package.json", (later, later))
        shutil.copystat(modules, restored)
        before = modules.stat()
        (modules / owner).rename(self.home / "owner")
        shutil.copytree(restored, modules, dirs_exist_ok=True)
        after = modules.stat()
        self.assertEqual((before.st_ino, before.st_nlink, before.st_mtime_ns),
                         (after.st_ino, after.st_nlink, after.st_mtime_ns))
        for copy in ("current", "stale", "missing"):
            with self.subTest(copy=copy):
                local.save(baseline)
                self.calls.clear()
                if copy == "stale":
                    (original / "index.mjs").write_text("stale")
                if copy == "missing":
                    original.parents[1].rename(self.home / "old-root")
                with self.unreadable_directory(modules):
                    for tick in (1, 2):
                        state = self.compare_polls(tick)
                        self.assertEqual(state["plugins"]["opencode"][name], "pending")
                        self.assertNotIn(name, state["proofs"]["opencode"])
                        self.assertNotIn("opencode", state["done"])
                        self.assertFalse(self.calls)
                self.compare_polls(3)
                self.assertFalse(self.calls)
        (modules / name).rename(self.home / "damaged")
        (self.home / "owner").rename(modules / owner)
        self.open_package(name, COMMIT)
        self.compare_polls(4, success=True)

    def test_late_registration_uses_full_release_references_on_both_paths(self):
        self.populate_clients()
        name = "geldmacher-security"
        for host in local.HOSTS:
            with self.subTest(host=host):
                self.populate_clients()
                local.save({})
                row = next(r for r in self.codex_rows if r["name"] == name)
                root = self.grok / name
                if host == "codex":
                    row["enabled"] = False
                elif host == "opencode":
                    self.rows.pop(name)
                    self.configure_opencode(self.rows)
                else:
                    root.rename(self.home / "waiting")
                baseline = self.poll(0, success=True)
                self.assertEqual(set(baseline["references"][host]), set(self.expected))
                self.assertNotIn(name, baseline["proofs"][host])
                # Simulate the legacy state which only cached installed packages.
                baseline["references"][host].pop(name)

                def register():
                    if host == "codex":
                        row["enabled"] = True
                    elif host == "opencode":
                        self.rows[name] = COMMIT
                        self.configure_opencode(self.rows)
                    else:
                        (self.home / "waiting").rename(root)

                for forced in (False, True):
                    local.save(baseline)
                    force = patch.object(local, "complete", return_value=False) if forced else nullcontext()
                    with force, self.change_during_lookup({(1, "tag"): register}), \
                            patch.object(local, "snapshot", wraps=local.snapshot) as snapshot:
                        state = self.poll(1, success=True)
                    self.assertEqual(snapshot.call_count, 1)
                    self.assertEqual(state["proofs"][host][name]["sha256"], state["references"][host][name])
                    self.assertIn(name, state["done"][host])
                    self.assertFalse(self.calls)
                    self.compare_polls(2, success=True)
                    if not forced:
                        if host == "codex":
                            row["enabled"] = False
                        elif host == "opencode":
                            self.rows.pop(name)
                            self.configure_opencode(self.rows)
                        else:
                            root.rename(self.home / "waiting")

    def test_late_grok_mismatch_is_durable_when_only_an_old_revision_survives(self):
        self.populate_clients()
        host, name = "grok-build", "geldmacher-security"
        root = self.grok / name
        self.populate(host, name, root / self.old)
        (root / COMMIT / "index.mjs").write_text("wrong")
        root.rename(self.home / "waiting")
        baseline = self.poll(0, success=True)
        for phase in ("normal", "partial", "interrupted", "offline", "last-main", "partial-last-main"):
            decisions = []
            for forced in (False, True):
                with self.subTest(phase=phase, forced=forced):
                    local.save(baseline)
                    self.calls.clear()
                    force = patch.object(local, "complete", return_value=False) if forced else nullcontext()
                    last = 3 if forced else 2
                    tags = []

                    def api(path):
                        if path == f"git/ref/tags/{self.tag}":
                            tags.append(path)
                            if len(tags) == 1:
                                if not phase.endswith("last-main"):
                                    (self.home / "waiting").rename(root)
                                if phase.startswith("partial"):
                                    stack.enter_context(self.unreadable_directory(self.grok / "geldmacher-design"))
                            if len(tags) == last and phase == "interrupted":
                                raise SystemExit(137)
                        if path == "commits/main" and len(tags) == last:
                            if phase == "offline":
                                raise OSError("offline")
                            if phase.endswith("last-main"):
                                (self.home / "waiting").rename(root)
                        return self.api(path)

                    with ExitStack() as stack, force, patch.object(local, "api", api):
                        if phase == "interrupted":
                            with self.assertRaises(SystemExit):
                                self.poll(1)
                        else:
                            self.poll(1)
                    state = json.loads(local.STATUS.read_bytes())
                    try:
                        self.assertEqual(state["proofs"][host][name].get("rejected"), COMMIT)
                        (root / COMMIT).rename(self.home / "missing")
                        restart = self.poll(2)
                        self.assertNotIn(host, restart["done"])
                        self.assertEqual(restart["plugins"][host][name], "pending")
                        self.assertEqual(restart["proofs"][host][name]["rejected"], COMMIT)
                        decisions.append((state["proofs"][host][name], restart["proofs"], self.calls[:]))
                    finally:
                        if (self.home / "missing").exists():
                            (self.home / "missing").rename(root / COMMIT)
                        if root.exists():
                            root.rename(self.home / "waiting")
            self.assertEqual(len(decisions), 2)
            self.assertEqual(decisions[0], decisions[1])

    def test_confirmation_uses_host_order_after_reload_even_during_client_changes(self):
        self.populate_clients()
        name = "geldmacher-security"
        folder = self.grok / name / COMMIT
        baseline = self.poll(0, success=True)
        inventory = local.grok_inventory
        for forced in (False, True):
            with self.subTest(forced=forced):
                local.save(baseline)
                self.populate("grok-build", name, folder)
                order = []

                def listing(*args, **kwargs):
                    if "list" in args:
                        order.append(args[0])
                        if args[0] == "opencode" and order.count("opencode") == 2:
                            (folder / "index.mjs").write_text("changed")
                    return self.cli(*args, **kwargs)

                def discover(expected):
                    order.append("grok-build")
                    return inventory(expected)

                force = patch.object(local, "complete", return_value=False) if forced else nullcontext()
                with force, patch.object(local, "command", listing), patch.object(local, "grok_inventory", discover):
                    state = self.poll(1)
                self.assertEqual(order[:6], list(local.HOSTS) * 2)
                self.assertNotIn("grok-build", state["done"])
                self.assertEqual(state["proofs"]["grok-build"][name]["rejected"], COMMIT)
                self.assertFalse(self.calls)
                self.populate("grok-build", name, folder)
                self.compare_polls(2, success=True)

    def test_write_registration_spans_the_actual_last_tag_and_main_reads(self):
        self.populate_clients()
        name = "geldmacher-security"
        baseline = self.poll(0, success=True)

        def run(host, change_at=None):
            self.populate_clients()
            local.save(baseline)
            self.calls.clear()
            (self.package_folder(host, name) / "index.mjs").write_text("stale")
            client = "cursor-agent" if host == "grok-build" else host
            events = []
            changed = False

            def api(path):
                nonlocal changed
                if path in (f"git/ref/tags/{self.tag}", "commits/main"):
                    events.append("main" if path == "commits/main" else "tag")
                    if len(events) == change_at:
                        changed = True
                        if host == "codex":
                            row = next(r for r in self.codex_rows if r["name"] == name)
                            row["enabled"] = False
                        elif host == "opencode":
                            self.open_package(name, self.old)
                return self.api(path)

            def command(*args, **kwargs):
                if args[0] == client:
                    if "list" in args:
                        events.append("list")
                        if changed and host == "grok-build":
                            return b"[]"
                    else:
                        events.append("write")
                return self.cli(*args, **kwargs)

            with patch.object(local, "api", api), patch.object(local, "command", command):
                state = self.poll(1, success=change_at is not None and host != "grok-build")
            self.assertEqual(changed, change_at is not None)
            return state, events

        for host in local.HOSTS:
            # Derive the boundary from a successful authorization, independent
            # of the number of earlier discovery and validation rounds.
            _, events = run(host)
            self.assertEqual(len(self.calls), 1)
            before = events[:events.index("write")]
            last = max(i for i, event in enumerate(before) if event == "main")
            self.assertEqual(before[last - 2:last + 1], ["list", "tag", "main"])
            for index in (last - 1, last):
                with self.subTest(host=host, phase=before[index]):
                    state, _ = run(host, index + 1)
                    self.assertFalse(self.calls)
                    self.assertNotIn("grok_retry", state)
                    if host == "codex":
                        self.assertEqual(state["plugins"][host][name], "disabled")
                    elif host == "opencode":
                        self.assertEqual(state["proofs"][host][name]["verified"], [self.old[:7]])
                    else:
                        self.assertIn("source", state["errors"][host])
                    self.populate_clients()
                    self.compare_polls(2, success=True)
                    self.assertFalse(self.calls)
            with self.subTest(host=host, phase="authorization"):
                self.assertEqual(before[last + 1:], ["list"])

    def test_partial_confirmation_rechecks_each_package_after_source_validation(self):
        name, blocked, healthy = "geldmacher-security", "geldmacher-design", "geldmacher-workflow"
        self.populate_clients()
        root = self.grok / name
        self.populate("grok-build", name, root / self.old)
        baseline = self.poll(0, success=True)
        confirm = local.confirm_packages
        for host, forced in product(local.HOSTS, (False, True)):
            with self.subTest(host=host, forced=forced):
                local.save(baseline)
                self.calls.clear()
                self.populate_clients()
                self.codex_rows.sort(key=lambda row: row["name"] != name)
                target = self.package_folder(host, name)
                unreadable = self.grok / blocked if host == "grok-build" else self.package_folder(host, blocked)
                observed = []

                def api(path):
                    if path == "commits/main":
                        observed.append(path)
                        (target / "index.mjs").write_text("damaged during confirmation")
                    return self.api(path)

                def partial(state, expected, ready, *, cached):
                    self.assertEqual(cached, not forced)
                    with self.unreadable_directory(unreadable), patch.object(local, "api", api):
                        confirm(state, expected, ready, cached=cached)

                force = patch.object(local, "complete", return_value=False) if forced else nullcontext()
                with force, patch.object(local, "confirm_packages", partial):
                    state = self.poll(1)
                self.assertEqual(observed, ["commits/main"])
                self.assertFalse(self.calls)
                self.assertIn("PermissionError", state["errors"][host])
                self.assertNotIn(host, state["done"])
                self.assertEqual(state["plugins"][host][healthy], "verified")
                for plugin in (name, blocked):
                    self.assertEqual(state["plugins"][host][plugin], "pending")
                    self.assertNotIn("sha256", state["proofs"][host].get(plugin, {}))
                if host == "grok-build":
                    self.assertEqual(state["proofs"][host][name]["rejected"], COMMIT)
                    target.rename(self.home / "missing")
                    try:
                        restart = self.poll(2)
                        self.assertEqual(restart["proofs"][host][name]["rejected"], COMMIT)
                        self.assertNotIn(host, restart["done"])
                    finally:
                        (self.home / "missing").rename(target)
                self.populate(host, name, target)
                self.compare_polls(3, success=True)

    def test_case_alias_in_listable_opencode_cache_blocks_fallback_and_writes(self):
        self.populate_clients()
        name, owner = "geldmacher-security", "geldmacher-design"
        modules = self.open_package(owner, COMMIT).parent
        original = self.open_package(name, COMMIT)
        self.rows.pop(owner)
        self.configure_opencode(self.rows)
        baseline = self.poll(0, success=True)
        alias = shutil.copytree(original, modules / name.upper())
        if not (modules / name).exists():
            self.skipTest("Case-sensitive filesystem")
        self.assertTrue(alias.samefile(modules / name))
        (alias / "index.mjs").write_text("wrong")
        mode = modules.stat().st_mode
        for existing in ("good", "stale", "missing"):
            with self.subTest(existing=existing):
                local.save(baseline)
                self.calls.clear()
                if existing == "stale":
                    (original / "index.mjs").write_text("stale")
                if existing == "missing":
                    original.parents[1].rename(self.home / "removed")
                try:
                    modules.chmod(0o400)
                    if os.access(modules, os.X_OK):
                        self.skipTest("Process can bypass search permissions")
                    self.assertIn(name.upper(), os.listdir(modules))
                    with self.assertRaises(PermissionError):
                        (modules / name).lstat()
                    state = self.compare_polls(1)
                    self.assertEqual(state["plugins"]["opencode"][name], "pending")
                    self.assertNotIn(name, state["proofs"]["opencode"])
                    self.assertFalse(self.calls)
                finally:
                    modules.chmod(mode)
        alias.rename(self.home / "damaged")
        self.open_package(name, COMMIT)
        self.compare_polls(2, success=True)

    def test_invalid_cached_reference_never_rejects_a_valid_grok_revision(self):
        self.populate_clients()
        host, name = "grok-build", "geldmacher-security"
        root = self.grok / name
        self.populate(host, name, root / self.old)
        self.poll(0, success=True)
        baseline = local.STATUS.read_bytes()
        for legacy, invalid, phase in product((False, True), ("z" * 64, "bad", 1), ("offline", "during")):
            with self.subTest(legacy=legacy, invalid=invalid, phase=phase):
                self.calls.clear()
                state = json.loads(baseline)
                if legacy:
                    del state["references"]
                    state["proofs"][host][name]["sha256"] = invalid
                else:
                    state["references"][host][name] = invalid
                local.save(state)

                def remove():
                    (root / COMMIT).rename(self.home / "missing")

                try:
                    if phase == "offline":
                        with patch.object(local, "snapshot", side_effect=OSError("offline")):
                            failed = self.poll(1)
                        self.assertNotIn("rejected", failed["proofs"][host].get(name, {}))
                        self.assertNotIn(name, failed["references"][host])
                        remove()
                    else:
                        with self.change_during_lookup({(1, "tag"): remove}):
                            self.poll(1, success=True)
                    restart = self.compare_polls(2, success=True)
                    self.assertEqual(restart["proofs"][host][name]["verified"], [self.old])
                    self.assertEqual(restart["references"][host][name], local.release_digest(host, name, COMMIT))
                    self.assertNotIn("grok_retry", restart)
                    self.assertFalse(self.calls)
                finally:
                    if (self.home / "missing").exists():
                        (self.home / "missing").rename(root / COMMIT)

    def test_bad_reference_cannot_clear_a_previous_grok_rejection(self):
        self.populate_clients()
        host, name = "grok-build", "geldmacher-security"
        root = self.grok / name
        self.populate(host, name, root / self.old)
        (root / COMMIT / "index.mjs").write_text("wrong")
        state = self.poll(0)
        self.assertEqual(state["proofs"][host][name]["rejected"], COMMIT)
        state["references"][host][name] = ""
        local.save(state)
        self.populate(host, name, root / COMMIT)
        self.calls.clear()
        with patch.object(local, "snapshot", side_effect=OSError("offline")), \
                patch.object(local, "release_digest", side_effect=AssertionError("unexpected tree read")) as tree:
            offline = self.poll(1)
        tree.assert_not_called()
        self.assertEqual(offline["proofs"][host][name], {"rejected": COMMIT})
        self.assertNotIn(name, offline["references"][host])
        self.assertFalse(self.calls)
        (root / COMMIT).rename(self.home / "missing")
        restart = self.poll(2)
        self.assertEqual(restart["proofs"][host][name]["rejected"], COMMIT)
        self.assertNotIn(host, restart["done"])
        (self.home / "missing").rename(root / COMMIT)
        self.compare_polls(3, success=True)

    def test_final_grok_scan_needs_no_previous_success(self):
        host, name = "grok-build", "geldmacher-security"
        self.populate_clients()
        confirm = local.confirm_packages
        for scenario in ("single", "all-unreadable", "late", "empty"):
            cache = self.home / scenario
            with self.subTest(scenario=scenario), patch.object(local, "GROK_CACHE", cache):
                local.save({})
                self.calls.clear()
                cache.mkdir()
                root = cache / name
                if scenario == "all-unreadable":
                    for plugin in self.expected:
                        self.populate(host, plugin, cache / plugin / COMMIT)
                elif scenario == "single":
                    self.populate(host, name, root / COMMIT)
                elif scenario == "late":
                    self.populate(host, "geldmacher-design", cache / "geldmacher-design" / COMMIT)
                if scenario != "empty":
                    self.poll(0, success=True)

                def appear():
                    blocked.close()
                    self.populate(host, name, root / self.old)
                    target = self.populate(host, name, root / COMMIT)
                    (target / "index.mjs").write_text("wrong")

                def final(state, expected, ready, *, cached):
                    self.assertNotIn("verified", state["plugins"].get(host, {}).values())
                    with self.change_during_lookup({(1, "main"): appear}):
                        confirm(state, expected, ready, cached=cached)

                with ExitStack() as blocked, patch.object(local, "confirm_packages", final):
                    for folder in cache.iterdir():
                        blocked.enter_context(self.unreadable_directory(folder))
                    state = self.poll(1)
                self.assertIn(host, state["errors"])
                self.assertNotIn(host, state["done"])
                self.assertEqual(state["proofs"][host][name].get("rejected"), COMMIT)
                self.assertNotIn("grok_retry", state)
                self.assertFalse(self.calls)
                (root / COMMIT).rename(cache / "missing")
                restart = self.compare_polls(2)
                self.assertNotIn(host, restart["done"])
                self.assertEqual(restart["plugins"][host][name], "pending")
                self.assertEqual(restart["proofs"][host][name]["rejected"], COMMIT)
                self.populate(host, name, root / COMMIT)
                self.compare_polls(3, success=True)

    def test_opencode_cache_root_case_preserves_the_authoritative_copy(self):
        self.populate_clients()
        host, name = "opencode", "geldmacher-security"
        folder = self.open_package(name, COMMIT)
        owner = folder.parents[2]
        baseline = self.poll(0, success=True)
        alias = owner.rename(owner.with_name(owner.name.upper()))
        if not owner.exists():
            # On case-sensitive volumes a differently named cache is unrelated.
            self.open_package(name, COMMIT)
            unrelated = alias / folder.relative_to(owner)
            (unrelated / "index.mjs").write_text("unrelated")
            stamp = (folder / "package.json").stat().st_mtime + 20
            os.utime(unrelated / "package.json", (stamp, stamp))
            self.compare_polls(1, success=True)
            self.assertFalse(self.calls)
            return
        self.assertTrue(owner.samefile(alias))
        with self.subTest(copy="single"):
            self.compare_polls(1, success=True)
            self.assertFalse(self.calls)
        with self.subTest(copy="duplicate"):
            local.save(baseline)
            self.calls.clear()
            older = shutil.copytree(owner, owner.with_name("git-marketplace-older"))
            manifest = older / folder.relative_to(owner) / "package.json"
            stamp = (folder / "package.json").stat().st_mtime - 20
            os.utime(manifest, (stamp, stamp))
            (folder / "index.mjs").write_text("damaged newer copy")
            state = self.compare_polls(1)
            self.assertNotIn(host, state["done"])
            self.assertNotIn(name, state["proofs"][host])
            self.assertEqual([cmd[-1] for cmd in self.calls], [local.OPEN_SOURCE + name])
            self.populate(host, name, folder)
            self.compare_polls(2, success=True)
            self.assertEqual(len(self.calls), 1)

    def test_conflicting_digests_are_unknown_until_the_release_tree_is_verified(self):
        self.populate_clients()
        name, other = "geldmacher-security", "geldmacher-design"
        root = self.grok / name
        self.populate("grok-build", name, root / self.old)
        self.poll(0, success=True)
        baseline = local.STATUS.read_bytes()
        for host, field, phase in product(local.HOSTS, ("references", "proofs"), ("offline", "interrupted", "during")):
            with self.subTest(host=host, field=field, phase=phase):
                self.calls.clear()
                state = json.loads(baseline)
                expected = state["references"][host][name]
                conflict = state["references"][host][other]
                self.assertNotEqual(expected, conflict)
                if field == "references":
                    state[field][host][name] = conflict
                else:
                    state[field][host][name]["sha256"] = conflict
                local.save(state)

                def remove_preferred_revision():
                    if host == "grok-build":
                        (root / COMMIT).rename(self.home / "missing")

                try:
                    if phase == "during":
                        with self.change_during_lookup({(1, "tag"): remove_preferred_revision}), \
                                patch.object(local, "snapshot", wraps=local.snapshot) as snapshot:
                            self.poll(1, success=True)
                        snapshot.assert_called_once()
                    else:
                        error = OSError("offline") if phase == "offline" else SystemExit(137)
                        interruption = self.assertRaises(SystemExit) if phase == "interrupted" else nullcontext()
                        with patch.object(local, "snapshot", side_effect=error), interruption:
                            self.poll(1)
                        failed = json.loads(local.STATUS.read_bytes())
                        self.assertNotIn(name, failed["references"][host])
                        self.assertEqual(failed["references"][host][other], conflict)
                        self.assertNotIn("rejected", failed["proofs"][host].get(name, {}))
                        self.assertEqual(failed["plugins"][host][name], "pending")
                        self.assertNotIn(host, failed["done"])
                        remove_preferred_revision()
                    restart = self.compare_polls(2, success=True)
                    self.assertEqual(restart["references"][host][name], expected)
                    self.assertEqual(restart["proofs"][host][name]["sha256"], expected)
                    self.assertNotIn("grok_retry", restart)
                    self.assertFalse(self.calls)
                finally:
                    if (self.home / "missing").exists():
                        (self.home / "missing").rename(root / COMMIT)

    def test_equivalent_main_move_retains_late_rejection_on_both_paths(self):
        self.populate_clients()
        host, name, moved = "grok-build", "geldmacher-security", "f" * 40
        root = self.grok / name
        (root / COMMIT).rename(root / self.old)
        baseline = self.poll(0, success=True)
        baseline["grok_retry"] = {"attempts": 4, "next": 99999}
        def check_mode(forced):
            return patch.object(local, "complete", return_value=False) if forced else nullcontext()

        closing = {}
        for forced in (False, True):
            local.save(baseline)
            with check_mode(forced), patch.object(local, "api", wraps=self.equivalent_api) as requests:
                self.poll(1, success=True)
            closing[forced] = sum(call.args == ("commits/main",) for call in requests.call_args_list)

        for target, timing in product((COMMIT, moved), ("same-read", "final-read")):
            outcomes = []
            for forced in (False, True):
                with self.subTest(target=target, timing=timing, forced=forced), ExitStack() as stack:
                    self.head = COMMIT
                    local.save(baseline)
                    reads = []
                    suffix = f"{target}-{timing}-{forced}"
                    # Either replay the same sequence of main responses, or
                    # switch during the closing check of each path.
                    switch = closing[forced] if timing == "final-read" else closing[False]

                    def api(path):
                        if path == "commits/main":
                            reads.append(path)
                            if len(reads) == switch:
                                self.head = moved
                                folder = self.populate(host, name, root / target)
                                (folder / "index.mjs").write_text("bad target")
                                stack.callback(folder.rename, self.home / ("failed-" + suffix))
                        return self.equivalent_api(path)

                    with check_mode(forced), patch.object(local, "api", api), \
                            patch.object(local, "snapshot", wraps=local.snapshot) as snap:
                        state = self.poll(1)
                    self.assertEqual(snap.call_count, int(forced))
                    self.assertEqual(state["head"], moved)
                    self.assertNotIn(host, state["done"])
                    self.assertEqual(state["plugins"][host][name], "pending")
                    self.assertEqual(state["proofs"][host].get(name, {}).get("rejected"), target)
                    if switch == closing[forced]:
                        self.assertEqual(len(reads), switch)
                        self.assertIn("stable Marketplace main", state["errors"][host])
                        self.assertEqual(set(state["plugins"][host].values()), {"pending"})
                        self.assertEqual(state["proofs"][host], {name: {"rejected": target}})
                    stack.close()
                    with patch.object(local, "api", self.equivalent_api):
                        restart = self.poll(2)
                        self.assertNotIn(host, restart["done"])
                        self.assertEqual(restart["plugins"][host][name], "pending")
                        self.assertEqual(restart["proofs"][host][name]["rejected"], target)
                        self.assertEqual(restart["grok_retry"], baseline["grok_retry"])
                        outcomes.append((restart["plugins"], restart["proofs"], restart["done"]))
                        repaired = self.populate(host, name, root / target)
                        stack.callback(repaired.rename, self.home / ("fixed-" + suffix))
                        fixed = self.poll(3, success=True)
                        self.assertNotIn("rejected", fixed["proofs"][host][name])
                    self.assertFalse(self.calls)
            self.assertEqual(len(outcomes), 2)
            self.assertEqual(outcomes[0], outcomes[1])

    def test_unstable_main_cannot_clear_a_rejection_or_publish_partial_success(self):
        self.populate_clients()
        host, name, moved = "grok-build", "geldmacher-security", "f" * 40
        root = self.grok / name
        self.populate(host, name, root / self.old)
        (root / COMMIT / "index.mjs").write_text("wrong")
        failed = self.poll(0)
        self.assertEqual(failed["proofs"][host][name]["rejected"], COMMIT)
        self.calls.clear()
        self.populate(host, name, root / COMMIT)
        confirm = local.confirm_packages

        def final(state, expected, ready, *, cached):
            def move(path):
                if path == "commits/main":
                    self.head = moved
                    self.populate(host, name, root / moved)
                return self.equivalent_api(path)

            with patch.object(local, "api", move):
                confirm(state, expected, ready, cached=cached)

        with patch.object(local, "confirm_packages", final):
            state = self.poll(1)
        self.assertEqual(state["head"], moved)
        self.assertNotIn(host, state["done"])
        self.assertEqual(state["proofs"][host], {name: {"rejected": COMMIT}})
        self.assertEqual(set(state["plugins"][host].values()), {"pending"})
        for rev in (COMMIT, moved):
            (root / rev).rename(self.home / rev)
        with patch.object(local, "api", self.equivalent_api):
            self.assertEqual(self.poll(2)["proofs"][host][name]["rejected"], COMMIT)
            self.populate(host, name, root / moved)
            self.assertNotIn("rejected", self.poll(3, success=True)["proofs"][host][name])
        self.assertEqual(len(self.calls), 1)

    def test_conflicts_expire_before_network_even_during_release_change(self):
        self.populate_clients()
        name, other = "geldmacher-security", "geldmacher-design"
        self.poll(0, success=True)
        baseline = local.STATUS.read_bytes()
        original_tag = self.tag
        for host, field, failure in product(local.HOSTS, ("proofs", "references"), ("interrupt", "download")):
            with self.subTest(host=host, field=field, failure=failure):
                state = json.loads(baseline)
                conflict = state["references"][host][other]
                if field == "proofs":
                    state["proofs"][host][name]["sha256"] = conflict
                else:
                    state["references"][host][name] = conflict
                local.save(state)
                self.tag = "v2026.12.16.dddddddddddd"
                before_network = []

                def api(path):
                    if path == "releases/latest":
                        before_network.append(json.loads(local.STATUS.read_bytes()))
                        if failure == "interrupt":
                            raise SystemExit(137)
                    return self.api(path)

                def offline(*args, **kwargs):
                    if args[:3] == ("gh", "release", "download"):
                        raise OSError("offline")
                    return self.cli(*args, **kwargs)

                try:
                    with patch.object(local, "api", api), patch.object(local, "command", offline):
                        if failure == "interrupt":
                            with self.assertRaises(SystemExit):
                                self.poll(1)
                        else:
                            self.poll(1)
                        disk = json.loads(local.STATUS.read_bytes())
                    self.assertEqual(len(before_network), 1)
                    for saved in (before_network[0], disk):
                        self.assertEqual(saved["tag"], original_tag)
                        self.assertNotIn(host, saved["done"])
                        self.assertEqual(saved["plugins"][host][name], "pending")
                        self.assertNotIn(name, saved["proofs"][host])
                        self.assertNotIn(name, saved["references"][host])
                        self.assertEqual(saved["references"][host][other], conflict)
                        self.assertEqual(saved["proofs"][host][other], state["proofs"][host][other])
                        self.assertEqual(saved["inventory"], state["inventory"])
                    with patch.object(local, "command", offline):
                        retry = self.poll(2)
                    self.assertNotIn(host, retry["done"])
                    self.assertEqual(retry["plugins"][host][name], "pending")
                    self.assertNotIn(name, retry["proofs"][host])
                    fresh = self.poll(3, success=True)
                    self.assertEqual(fresh["tag"], self.tag)
                    self.assertEqual(fresh["proofs"][host][name]["sha256"], fresh["references"][host][name])
                    self.assertFalse(self.calls)
                finally:
                    self.tag = original_tag

    def test_conflicting_success_cannot_replace_a_rejection_before_restart(self):
        self.populate_clients()
        host, name = "grok-build", "geldmacher-security"
        root = self.grok / name
        self.populate(host, name, root / self.old)
        state = self.poll(0, success=True)
        proof = state["proofs"][host][name]
        proof["rejected"] = COMMIT
        proof["sha256"] = state["references"][host]["geldmacher-design"]
        (root / COMMIT).rename(self.home / "missing")
        for status in ("verified", "pending"):
            with self.subTest(status=status):
                state["plugins"][host][name] = status
                local.save(state)
                with patch.object(local, "api", side_effect=SystemExit(137)), self.assertRaises(SystemExit):
                    self.poll(1)
                disk = json.loads(local.STATUS.read_bytes())
                self.assertNotIn(host, disk["done"])
                self.assertEqual(disk["plugins"][host][name], "pending")
                self.assertNotIn(name, disk["references"][host])
                self.assertEqual(disk["proofs"][host][name], {"rejected": COMMIT})
                restart = self.poll(2)
                self.assertNotIn(host, restart["done"])
                self.assertEqual(restart["proofs"][host][name]["rejected"], COMMIT)
        (self.home / "missing").rename(root / COMMIT)
        self.compare_polls(3, success=True)

    def test_grok_sees_main_verified_during_another_clients_write(self):
        name, folder = self.codex_cache()
        self.populate("codex", name, folder)
        self.open_package(name, COMMIT)
        self.populate("grok-build", name, self.grok / name / COMMIT)
        other = self.populate("grok-build", name, self.grok / name / self.old)
        (other / "index.mjs").write_text("incomplete")

        def refresh():
            if self.calls[-1][0] == "opencode":
                self.open_package(name, COMMIT)
                self.head = self.old

        self.on_update = refresh
        with patch.object(local, "api", self.equivalent_api):
            self.poll(0, success=True)
            self.open_package(name, COMMIT, stale=True)
            state = self.poll(1)
            self.assertEqual(state["proofs"]["grok-build"][name]["rejected"], self.head)
            self.assertEqual(set(state["done"]), {"codex", "opencode"})
            self.assertEqual([cmd[0] for cmd in self.calls], ["opencode", "cursor-agent"])
            self.populate("grok-build", name, other)
            self.poll(2, success=True)
            self.compare_polls(3, success=True)

    def test_only_exact_opencode_sources_are_updated(self):
        name = "geldmacher-design"
        self.open_package(name, self.old, stale=True)
        self.on_update = lambda: self.open_package(name, COMMIT)

        def cli(*args, **kwargs):
            result = self.cli(*args, **kwargs)
            if "list" in args:
                return result + b"geldmacher-security aaaaaaa github:someone/else\n"
            return result

        with patch.object(local, "command", cli):
            local.opencode(self.expected, (COMMIT, COMMIT), self.state)
        self.assertEqual(self.calls, [("opencode", "plugin", "update", local.OPEN_SOURCE + name)])

    def test_same_version_guard_repair_must_change_the_cached_adapter(self):
        name = "geldmacher-security"
        old = self.open_package(name, self.old, stale=True)
        (old / "package.json").write_bytes(json_bytes({"name": name, "version": "1.0.0"}))
        self.on_update = lambda: self.open_package(name, COMMIT)
        local.opencode(self.expected, (COMMIT, COMMIT), self.state)
        self.assertEqual(self.calls, [("opencode", "plugin", "update", local.OPEN_SOURCE + name)])
        self.assertEqual(self.rows[name], COMMIT)
        local.opencode(self.expected, (COMMIT, COMMIT), self.state)
        self.assertEqual(len(self.calls), 1)

    def test_expected_revision_alone_cannot_confirm_changed_bytes(self):
        name = "geldmacher-security"
        self.open_package(name, COMMIT, stale=True)
        with self.assertRaises(ValueError):
            local.opencode(self.expected, (COMMIT, COMMIT), self.state)
        self.assertEqual(len(self.calls), 1)

    def test_failed_opencode_command_does_not_block_other_plugins(self):
        self.isolate_host("opencode")
        state = {}
        names = sorted(self.expected)
        for name in names:
            self.open_package(name, self.old, stale=True)

        def update():
            name = self.calls[-1][-1].split("/")[-1]
            if name == names[0] and failing:
                raise subprocess.CalledProcessError(1, self.calls[-1])
            self.open_package(name, COMMIT)

        self.on_update = update
        failing = True
        for _ in range(3):
            local.update(state)
            self.assertNotIn("opencode", state["done"])
            self.assertIn(names[0], state["errors"]["opencode"])
            self.assertEqual(state["plugins"]["opencode"], {
                name: "pending" if name == names[0] else "verified" for name in names
            })
        failing = False
        local.update(state)
        local.update(state)
        self.assertEqual(state["done"]["opencode"], names)
        self.assertEqual(state["errors"], {})
        self.assertEqual([cmd[-1].split("/")[-1] for cmd in self.calls], names + [names[0]] * 3)

    def test_shared_source_failure_stops_opencode_even_if_command_fails(self):
        for name in self.expected:
            self.open_package(name, self.old, stale=True)

        def fail():
            self.head = self.old
            raise subprocess.TimeoutExpired(self.calls[-1], 1200)

        self.on_update = fail
        with self.assertRaisesRegex(ValueError, "matching host packages"):
            local.opencode(self.expected, (COMMIT, COMMIT), self.state)
        self.assertEqual(len(self.calls), 1)

    def test_bad_opencode_lock_is_isolated_before_and_after_update(self):
        self.isolate_host("opencode")
        names = sorted(self.expected)
        for name in names:
            self.open_package(name, self.old, stale=True)
        first = self.open_package(names[0], self.old, stale=True).parents[1] / "package-lock.json"
        original = first.read_bytes()
        first.write_bytes(b"")

        def update():
            name = self.calls[-1][-1].split("/")[-1]
            bundle = self.open_package(name, COMMIT)
            if name == names[1]:
                (bundle.parents[1] / "package-lock.json").write_bytes(b'{"packages":null}')

        self.on_update = update
        for tick in range(3):
            state = self.poll(tick)
            self.assertEqual(state["plugins"]["opencode"], {
                name: "pending" if name in names[:2] else "verified" for name in names
            })
            for name in names[:2]:
                self.assertIn(name, state["errors"]["opencode"])
        self.assertEqual([cmd[-1].split("/")[-1] for cmd in self.calls], names[1:])
        first.write_bytes(original)
        self.open_package(names[1], COMMIT)
        self.assertEqual(self.poll(3, success=True)["done"]["opencode"], names)
        self.assertEqual([cmd[-1].split("/")[-1] for cmd in self.calls], names[1:] + names[:1])

    def test_opencode_local_read_error_does_not_hide_shared_tree_failure(self):
        self.isolate_host("opencode")
        names = sorted(self.expected)
        for name in names:
            self.open_package(name, self.old, stale=True)
        self.on_update = lambda: self.open_package(self.calls[-1][-1].split("/")[-1], COMMIT)
        matches = local.package_matches

        def read(folder, host, digest):
            if folder.name == names[0]:
                raise PermissionError("cache unavailable")
            return matches(folder, host, digest)

        with patch.object(local, "package_matches", read):
            state = self.poll(0)
        self.assertEqual([cmd[-1].split("/")[-1] for cmd in self.calls], names[1:])
        self.assertIn(names[0], state["errors"]["opencode"])
        self.calls.clear()

        def api(path):
            if path.endswith("?recursive=1"):
                return {"truncated": True, "tree": []}
            return self.api(path)

        with patch.object(local, "api", api):
            state = self.poll(1)
        self.assertIn("Incomplete release file list", state["errors"]["opencode"])
        self.assertFalse(self.calls)

    def test_partial_registration_then_four_plugins_resumes_only_pending(self):
        names = list(self.expected)
        config = self.home / ".config/opencode/opencode.json"
        config.parent.mkdir(parents=True)
        config.write_bytes(json_bytes({"plugins": [local.OPEN_SOURCE + n for n in names]}))
        self.open_package(names[0], self.old)
        state = {}
        with patch.object(local, "HOSTS", {"opencode": local.opencode}), \
                patch.object(local, "snapshot", return_value=(self.expected, (COMMIT, COMMIT))):
            local.update(state)
            self.assertNotIn("opencode", state["done"])
            self.assertIn("opencode", state["errors"])
            for name in names[1:]:
                self.open_package(name, self.old, stale=True)
            self.on_update = lambda: self.open_package(self.calls[-1][-1].split("/")[-1], COMMIT)
            local.update(state)
            local.update(state)
            self.assertEqual(state["done"]["opencode"], sorted(names))
            self.assertEqual(state["errors"], {})
            self.assertCountEqual([c[-1] for c in self.calls], [local.OPEN_SOURCE + n for n in names[1:]])

    def test_registrations_appearing_on_second_list_are_checked(self):
        one, two = list(self.expected)[:2]
        self.open_package(one, self.old)
        self.on_update = lambda: self.open_package(two, COMMIT)
        reads = []
        def delayed(*args, **kwargs):
            if "list" in args:
                if len(reads) == 1:
                    self.open_package(two, self.old, stale=True)
                reads.append(True)
            return self.cli(*args, **kwargs)
        with patch.object(local, "command", delayed):
            result = local.opencode(self.expected, (COMMIT, COMMIT), self.state)
        self.assertEqual(result, sorted([one, two]))
        self.assertEqual([c[-1] for c in self.calls], [local.OPEN_SOURCE + two])

    def test_grok_backoff_rechecks_content_after_an_unrelated_merge(self):
        name = "geldmacher-design"
        (self.grok / name).mkdir(parents=True)
        with patch.object(local.time, "time", return_value=1000) as clock:
            for now, count in [(1000, 1), (1001, 1), (1900, 2), (2800, 2), (3700, 3)]:
                clock.return_value = now
                with self.assertRaises(ValueError):
                    local.grok(self.expected, (COMMIT, COMMIT), self.state)
                self.assertEqual(len(self.calls), count)
            # A delayed cache from a different commit has exactly the verified files.
            installed = self.populate("grok-build", name, self.grok / name / self.old)
            (installed / ".cache-complete").touch()
            self.assertEqual(local.grok(self.expected, (COMMIT, COMMIT), self.state), [name])
            self.assertEqual(len(self.calls), 3)

    def test_grok_wrong_contents_stay_pending_and_reindex_is_bounded(self):
        name = "geldmacher-efficiency"
        installed = self.populate("grok-build", name, self.grok / name / COMMIT)
        (installed / "index.mjs").write_text("wrong")
        with patch.object(local.time, "time") as clock:
            for tick in range(8):
                clock.return_value = tick * 86400
                with self.assertRaises(ValueError):
                    local.grok(self.expected, (COMMIT, COMMIT), self.state)
        self.assertEqual(len(self.calls), 4)

    def test_grok_missing_directory_preserves_pending_and_retry_budget(self):
        self.isolate_host("grok-build")
        state = {}
        for name in self.expected:
            self.populate("grok-build", name, self.grok / name / COMMIT)
        missing = self.grok / "geldmacher-security"
        adapter = missing / COMMIT / "index.mjs"
        correct = adapter.read_bytes()
        adapter.write_text("stale")
        with patch.object(local.time, "time") as clock:
            for tick in range(16):
                clock.return_value = tick * 900
                if tick % 2:
                    missing.rename(self.home / "away")
                elif tick:
                    (self.home / "away").rename(missing)
                local.update(state)
                self.assertNotIn("grok-build", state["done"])
                self.assertEqual(state["plugins"]["grok-build"][missing.name], "pending")
                attempts = sum(tick >= due for due in (0, 2, 4, 8))
                self.assertEqual(state["grok_retry"]["attempts"], attempts)
                self.assertEqual(len(self.calls), attempts)
            (self.home / "away").rename(missing)
            adapter.write_bytes(correct)
            local.update(state)
        self.assertEqual(state["done"]["grok-build"], sorted(self.expected))
        # Success ends the wait, while the spent marketplace-wide budget belongs to the tag.
        self.assertEqual(state["errors"], {})
        self.assertEqual(state["grok_retry"]["attempts"], 4)
        local.update(state)
        self.assertEqual(len(self.calls), 4)

    def test_grok_failed_tag_cannot_be_hidden_by_a_temporary_revision_gap(self):
        self.isolate_host("grok-build")
        for name in self.expected:
            self.populate("grok-build", name, self.grok / name / COMMIT)
        name = "geldmacher-security"
        target = self.grok / name / COMMIT
        self.populate("grok-build", name, self.grok / name / self.old)
        (target / "index.mjs").write_text("stale")
        self.poll(0)
        for tick in range(1, 11):
            if tick % 2:
                target.rename(self.home / "replacing")
            else:
                (self.home / "replacing").rename(target)
            state = self.poll(tick)
            self.assertEqual(state["plugins"]["grok-build"][name], "pending")
            self.assertNotIn("grok-build", state["done"])
            self.assertEqual(state["grok_retry"]["attempts"], len(self.calls))
        self.assertEqual(len(self.calls), 4)
        self.populate("grok-build", name, target)
        self.assertEqual(self.poll(11, success=True)["done"]["grok-build"], sorted(self.expected))
        self.assertEqual(len(self.calls), 4)

    def test_grok_rechecks_a_new_target_after_equivalent_cache_was_verified(self):
        snapshot = self.isolate_host("grok-build")
        for name in self.expected:
            self.populate("grok-build", name, self.grok / name / self.old)
        name = "geldmacher-security"
        state = self.poll(0, success=True)
        self.poll(1, success=True)
        self.assertEqual(snapshot.call_count, 1)
        target = self.populate("grok-build", name, self.grok / name / COMMIT)
        (target / "index.mjs").write_text("stale")
        self.assertEqual(self.poll(2)["plugins"]["grok-build"][name], "pending")
        self.assertEqual(len(self.calls), 1)
        self.populate("grok-build", name, target)
        fixed = self.poll(3, success=True)
        self.assertEqual(state["proofs"]["grok-build"][name]["verified"], [self.old])
        self.assertEqual(fixed["proofs"]["grok-build"][name]["verified"], [COMMIT])

    def test_grok_unavailable_release_tree_does_not_reject_local_content(self):
        self.isolate_host("grok-build")
        name = "geldmacher-security"
        target = self.populate("grok-build", name, self.grok / name / COMMIT)

        def unavailable(path):
            if path.endswith("?recursive=1"):
                raise OSError("release tree unavailable")
            return self.api(path)

        with patch.object(local, "api", unavailable):
            state = self.poll(0)
        self.assertNotIn("rejected", state["proofs"]["grok-build"][name])
        target.rename(self.grok / name / self.old)
        self.assertEqual(self.poll(1, success=True)["done"]["grok-build"], [name])
        self.assertFalse(self.calls)

    def test_grok_late_registration_shares_budget_until_next_release(self):
        snapshot = self.isolate_host("grok-build")
        first = "geldmacher-design"
        folder = self.grok / first / COMMIT
        folder.mkdir(parents=True)
        for tick in (0, 1, 3, 7):
            self.poll(tick)
        self.populate("grok-build", first, folder)
        self.poll(8, success=True)
        (self.grok / "geldmacher-security" / COMMIT).mkdir(parents=True)
        for tick in (9, 10, 12, 16):
            state = self.poll(tick)
            self.assertIn("retry limit", state["errors"]["grok-build"])
        self.assertEqual(len(self.calls), 4)
        self.head = "e" * 40
        self.tag = "v2026.12.16.eeeeeeeeeeee"
        snapshot.return_value = (self.expected, (self.head, self.head))
        with patch(__name__ + ".COMMIT", self.head):
            state = self.poll(17)
        self.assertEqual(state["grok_retry"]["attempts"], 1)
        self.assertEqual(len(self.calls), 5)

    def test_grok_reserves_attempt_and_backoff_before_process_interruption(self):
        self.isolate_host("grok-build")
        (self.grok / "geldmacher-security").mkdir(parents=True)
        self.on_update = Mock(side_effect=SystemExit(137))
        for attempt, tick in enumerate((0, 1, 3, 7), start=1):
            with self.assertRaises(SystemExit):
                self.poll(tick)
            disk = json.loads(local.STATUS.read_bytes())
            due = (tick + 2 ** (attempt - 1)) * 900
            self.assertEqual(disk["grok_retry"], {"attempts": attempt, "next": due})
            self.assertEqual(disk["plugins"]["grok-build"]["geldmacher-security"], "pending")
            self.poll(tick)
        self.poll(30)
        self.assertEqual(len(self.calls), 4)

    def test_grok_target_wins_over_directory_timestamps(self):
        name = "geldmacher-security"
        target = self.populate("grok-build", name, self.grok / name / COMMIT)
        other = self.populate("grok-build", name, self.grok / name / self.old)
        for correct in (True, False):
            for target_time, other_time in ((10, 20), (20, 10)):
                with self.subTest(correct=correct, target_time=target_time):
                    self.calls.clear()
                    state = {"tag": self.tag}
                    for folder in (target, other):
                        self.populate("grok-build", name, folder)
                    ((other if correct else target) / "index.mjs").write_text("stale")
                    os.utime(target, (target_time, target_time))
                    os.utime(other, (other_time, other_time))
                    if correct:
                        self.assertEqual(local.grok(self.expected, (COMMIT, COMMIT), state), [name])
                        self.assertFalse(self.calls)
                    else:
                        with self.assertRaises(ValueError):
                            local.grok(self.expected, (COMMIT, COMMIT), state)
                        self.assertEqual(len(self.calls), 1)

    def test_grok_unidentified_conflicting_caches_remain_pending(self):
        name = "geldmacher-design"
        stale = self.populate("grok-build", name, self.grok / name / self.old)
        (stale / "index.mjs").write_text("stale")
        equivalent = self.populate("grok-build", name, self.grok / name / ("b" * 40))
        os.utime(stale, (10, 10))
        os.utime(equivalent, (20, 20))
        with self.assertRaises(ValueError):
            local.grok(self.expected, (COMMIT, COMMIT), self.state)
        self.assertEqual(self.state["plugins"]["grok-build"][name], "pending")
        self.assertEqual(local.grok(self.expected, (COMMIT, equivalent.name), self.state), [name])

    def codex_cache(self):
        name = "geldmacher-design"
        for plugin in (name, "geldmacher-workflow"):
            self.codex_rows.append({"name": plugin, "marketplaceName": local.NAME, "installed": True,
                                    "enabled": plugin == name, "version": "1.0.0",
                                    "marketplaceSource": {"sourceType": "git", "source": local.URL}})
        return name, self.home / ".codex/plugins/cache" / local.NAME / name / "1.0.0"

    def test_codex_cache_needs_verified_files_and_skips_disabled_plugin(self):
        name, folder = self.codex_cache()
        self.populate("codex", name, folder)
        (folder / "index.mjs").write_bytes(b"wrong")
        with self.assertRaises(ValueError):
            local.codex(self.expected, (COMMIT, COMMIT), self.state)
        self.on_update = lambda: self.populate("codex", name, folder)
        self.assertEqual(local.codex(self.expected, (COMMIT, COMMIT), self.state), [name])
        self.assertEqual(len(self.calls), 2)

    def test_codex_partial_inventory_rechecks_registration_without_redownloading(self):
        snapshot = self.isolate_host("codex")
        state = {}
        name, folder = self.codex_cache()
        self.populate("codex", name, folder)
        for _ in range(3):
            local.update(state)
        self.assertEqual(snapshot.call_count, 1)
        self.assertEqual(state["plugins"]["codex"], {name: "verified", "geldmacher-workflow": "disabled"})
        self.assertEqual(state["done"]["codex"], [name])
        added = "geldmacher-security"
        self.codex_rows.append({**self.codex_rows[0], "name": added})
        self.on_update = lambda: self.populate("codex", added, folder.parents[1] / added / "1.0.0")
        local.update(state)
        local.update(state)
        self.assertEqual(snapshot.call_count, 2)
        self.assertEqual(len(self.calls), 1)
        self.assertEqual(state["done"]["codex"], sorted([name, added]))

    def test_codex_missing_pending_row_survives_restart_until_verified(self):
        self.isolate_host("codex")
        name, folder = self.codex_cache()
        self.populate("codex", name, folder)
        pending = "geldmacher-security"
        row = {**self.codex_rows[0], "name": pending}
        self.codex_rows.append(row)
        self.poll(0)
        self.codex_rows.remove(row)
        for tick in (1, 2):
            state = self.poll(tick)
            self.assertNotIn("codex", state["done"])
            self.assertEqual(state["plugins"]["codex"][pending], "pending")
        self.assertEqual(len(self.calls), 1)
        self.codex_rows.append(row)
        self.on_update = lambda: self.populate("codex", pending, folder.parents[1] / pending / "1.0.0")
        self.assertEqual(self.poll(3, success=True)["done"]["codex"], sorted([name, pending]))
        self.assertEqual(len(self.calls), 2)

    def test_codex_explicit_removal_and_disabling_resolve_pending_without_update(self):
        self.isolate_host("codex")
        name, folder = self.codex_cache()
        self.codex_rows[1]["enabled"] = True
        self.poll(0)
        self.codex_rows[1]["enabled"] = False
        removed = {**self.codex_rows.pop(0), "installed": False, "enabled": False}

        def listed(*args, **kwargs):
            self.assertIn("--available", args)
            return json_bytes({"installed": self.codex_rows, "available": [removed]})

        with patch.object(local, "command", listed):
            state = self.poll(1, success=True)
            self.poll(2, success=True)
        self.assertEqual(state["plugins"]["codex"], {name: "removed", "geldmacher-workflow": "disabled"})
        self.assertEqual(state["done"]["codex"], [])
        self.assertEqual(len(self.calls), 1)
        self.codex_rows.append({**removed, "installed": True, "enabled": True})
        self.on_update = lambda: self.populate("codex", name, folder)
        self.assertEqual(self.poll(3, success=True)["done"]["codex"], [name])
        self.assertEqual(len(self.calls), 2)

    def test_codex_disabled_after_full_success_and_reenabled_with_stale_files(self):
        snapshot = self.isolate_host("codex")
        name, folder = self.codex_cache()
        self.codex_rows = [{**self.codex_rows[0], "name": n} for n in self.expected]
        for plugin in self.expected:
            self.populate("codex", plugin, folder.parents[1] / plugin / "1.0.0")
        state = {}
        local.update(state)
        local.update(state)
        self.assertEqual(snapshot.call_count, 1)
        self.assertEqual(state["done"]["codex"], sorted(self.expected))
        row = next(r for r in self.codex_rows if r["name"] == name)
        row["enabled"] = False
        (folder / "index.mjs").write_text("stale")
        local.update(state)
        local.update(state)
        self.assertEqual(state["plugins"]["codex"][name], "disabled")
        self.assertNotIn(name, state["done"]["codex"])
        self.assertFalse(self.calls)
        self.assertEqual(snapshot.call_count, 2)
        row["enabled"] = True
        self.on_update = lambda: self.populate("codex", name, folder)
        local.update(state)
        local.update(state)
        self.assertEqual(len(self.calls), 1)
        self.assertEqual(state["done"]["codex"], sorted(self.expected))
        self.assertEqual(snapshot.call_count, 3)

    def test_codex_empty_registration_is_not_an_explicitly_disabled_selection(self):
        self.isolate_host("codex")
        state = {}
        local.update(state)
        self.assertNotIn("codex", state["done"])
        self.assertIn("registration", state["errors"]["codex"])
        name, folder = self.codex_cache()
        self.populate("codex", name, folder)
        local.update(state)
        self.assertEqual(state["done"]["codex"], [name])
        self.assertEqual(state["errors"], {})
        self.assertFalse(self.calls)

    def test_codex_all_disabled_and_reenabled_on_same_release(self):
        snapshot = self.isolate_host("codex")
        state = {}
        name, folder = self.codex_cache()
        self.codex_rows = [{**self.codex_rows[0], "name": n, "enabled": False} for n in self.expected]
        for _ in range(3):
            local.update(state)
        self.assertEqual(state["errors"], {})
        self.assertEqual(state["done"]["codex"], [])
        self.assertEqual(set(state["plugins"]["codex"].values()), {"disabled"})
        self.assertEqual(snapshot.call_count, 1)
        self.assertFalse(self.calls)
        next(row for row in self.codex_rows if row["name"] == name)["enabled"] = True
        self.on_update = lambda: self.populate("codex", name, folder)
        local.update(state)
        local.update(state)
        self.assertEqual(len(self.calls), 1)
        self.assertEqual(state["done"]["codex"], [name])
        self.assertEqual(snapshot.call_count, 2)

    def test_partial_status_is_rechecked_when_next_poll_finds_more_plugins(self):
        names = list(self.expected)
        self.open_package(names[0], self.old)
        state = {}
        with patch.object(local, "HOSTS", {"opencode": local.opencode}), \
                patch.object(local, "snapshot", return_value=(self.expected, (COMMIT, COMMIT))):
            local.update(state)
            self.assertEqual(state["plugins"]["opencode"], {names[0]: "verified"})
            for name in names[1:]:
                self.open_package(name, self.old, stale=True)
            self.on_update = lambda: self.open_package(self.calls[-1][-1].split("/")[-1], COMMIT)
            local.update(state)
            self.assertEqual(state["done"]["opencode"], sorted(names))
            self.assertEqual(len(self.calls), 3)

    def test_legacy_success_is_reverified_and_branch_race_recovers_next_poll(self):
        names = list(self.expected)
        state = {"tag": self.tag, "commit": COMMIT, "versions": self.expected, "done": {"opencode": names}}
        for name in names:
            self.open_package(name, self.old, stale=name == "geldmacher-security")
        self.on_update = lambda: setattr(self, "head", self.old)
        with patch.object(local, "HOSTS", {"opencode": local.opencode}), \
                patch.object(local, "snapshot", return_value=(self.expected, (COMMIT, COMMIT))):
            local.update(state)
            self.assertNotIn("opencode", state["done"])
            self.assertIn("matching host packages", state["errors"]["opencode"])
            self.head = COMMIT
            self.on_update = lambda: self.open_package("geldmacher-security", COMMIT)
            local.update(state)
            local.update(state)
            self.assertEqual(state["done"]["opencode"], sorted(names))
            self.assertFalse(state["errors"])
            self.assertEqual([c[-1] for c in self.calls], [local.OPEN_SOURCE + "geldmacher-security"] * 2)

    def test_failed_grok_command_also_respects_backoff(self):
        (self.grok / "geldmacher-security").mkdir(parents=True)
        self.on_update = Mock(side_effect=OSError("index unavailable"))
        with patch.object(local.time, "time", return_value=2000):
            with self.assertRaises(OSError):
                local.grok(self.expected, (COMMIT, COMMIT), self.state)
            with self.assertRaises(ValueError):
                local.grok(self.expected, (COMMIT, COMMIT), self.state)
        self.assertEqual(len(self.calls), 1)

    def test_truncated_release_tree_blocks_before_install(self):
        self.codex_cache()
        with patch.object(local, "api", return_value={"truncated": True, "tree": []}):
            with self.assertRaisesRegex(ValueError, "Incomplete release file list"):
                local.codex(self.expected, (COMMIT, COMMIT), self.state)
        self.assertFalse(self.calls)

    def test_identity_rejects_missing_extra_and_changed_executable_files(self):
        name = "geldmacher-workflow"
        folder = self.populate("codex", name, self.home / name)
        def matches():
            return local.package_matches(folder, "codex", local.release_digest("codex", name, COMMIT))

        self.assertTrue(matches())
        adapter = folder / "index.mjs"
        adapter.chmod(0o755)
        self.assertFalse(matches())
        adapter.chmod(0o644)
        extra = folder / "extra"
        extra.write_text("extra")
        self.assertFalse(matches())
        extra.unlink()
        adapter.unlink()
        self.assertFalse(matches())

    def test_moving_main_blocks_update_before_or_after_each_client_command(self):
        name, folder = self.codex_cache()
        (self.grok / name).mkdir(parents=True)
        self.open_package(name, self.old, stale=True)
        for host, refresh in local.HOSTS.items():
            with self.subTest(host=host):
                self.calls.clear()
                self.head = self.old
                with self.assertRaisesRegex(ValueError, "matching host packages"):
                    refresh(self.expected, (COMMIT, COMMIT), self.state)
                self.assertEqual(self.calls, [])
                self.head = COMMIT
                self.on_update = lambda: setattr(self, "head", self.old)
                with self.assertRaisesRegex(ValueError, "matching host packages"):
                    refresh(self.expected, (COMMIT, COMMIT), self.state)
                self.assertEqual(len(self.calls), 1)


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
        info = release("v2026.12.15", target_commitish=COMMIT, assets=[asset(b"{}")])

        def api(path):
            if path == "releases/latest":
                return info
            if path == "commits/main":
                return {"sha": COMMIT}
            return {"object": {"type": "commit", "sha": COMMIT}}

        with patch.object(local, "HOSTS", {"a": first, "b": retry}), patch.object(local, "save"), \
                patch.object(local, "api", api), \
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
