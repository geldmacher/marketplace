# Maintaining the marketplace

User installation is in the [README](../README.md). This page covers [release synchronization](#release-synchronization), including the [OpenCode guard importer](#opencode-guard-importer) and [release notifications](#configure-release-notifications).

## Release synchronization

`releases.json` records the release, tagged commit, and verified archive SHA-256 for each platform. GitHub Actions compares the latest stable releases against that record and promotes a plugin's platform packages together. Failed releases retain their previous package set. The first snapshot requires all four plugins.

Merge the importer before the first schema 3 plugin release. Only new imports receive `provenance_schema: 3` in `releases.json`. A manual dispatch can recheck those tags. Entries without this marker keep their existing packages until a new release is available. If publication stops after a catalog push, recovery requires verification of every package in the snapshot. An older receipt blocks that recovery. Stop and inspect the unpublished commit before proceeding. Correct upstream defects with a new release.

A completed sync writes [`releases.json`](../releases.json), [`.cursor-plugin/marketplace.json`](../.cursor-plugin/marketplace.json), and [`.agents/plugins/marketplace.json`](../.agents/plugins/marketplace.json), and publishes promoted packages under `grok-build/`, `codex/`, and `opencode/`. The README is maintained by hand.

### Shared release installer

The [installer templates and comparison tool](../release-installer/README.md) maintain the direct GitHub installation path across the four plugin repositories. The read-only [installer workflow](../.github/workflows/check-release-installers.yml) compares each plugin's main branch (or a [paired PR head](../release-installer/README.md#coordinate-a-template-change) during review) with the templates and its packaged scripts with the release commit in `releases.json`. This check runs independently of publication. Fix source drift in a plugin or template PR. For package drift, investigate the release and import before republishing.

When reviewing installer changes across the four plugins, check the affected behavior in the [plugin tests](../release-installer/templates/release-install.test.mjs) and [Marketplace import tests](../test_sync_marketplace.py).

- **Release integrity.** Verify that the publisher, direct installer and importer agree on the [content digest](../release-installer/README.md#shared-files-and-release-compatibility) across locales. Keep a fixed expected digest for paths with mixed case, non-ASCII names and executable files. Both installation paths must reject a false content digest even when the receipt and archive checksums are consistent.
- **Identical inputs.** Give the importer and each direct installer the same release metadata. Change one valid-looking hash in `SHA256SUMS` at a time, including a host whose ZIP the installer skips. Check that each path rejects the mismatch without changing the catalog or installation. For direct updates, also damage the installed evidence, verify refusal, then restore it and retry.
- **Shared files.** Before replacing or removing an OpenCode command, compare its bytes with the same command in the installed plugin. Test a local edit that leaves the generated header intact. The update must stop and uninstall must preserve the edit. For shared JSON, change only this plugin's entries. Check that unrelated entries, file permissions and concurrent edits survive writes and recovery after a failed registration.
- **Interrupted updates.** For both direct installation and local deployment, test adding a command, changing its text under the same name and removing it. Interrupt each operation before and after the package swap. Verify preview and apply agree about any required recovery. After recovery, check the retry, an identical repeat and a later update that reuses a retired name.
- **Host regression tests.** In isolated profiles, start with a published version, apply two successive updates and switch between Marketplace and direct installation in both directions. Follow the documented clean reinstall for older direct copies. Check that competing registrations block installation. In a fresh session after each step, verify the active source, version and exact skill and command lists, including duplicates. Record native host results separately from simulations.

### Marketplace releases

All four stable release notifications start the same serialized workflow. It also checks for missed notifications every three hours and runs when the publisher or workflow changes on `main`. Pull requests run validation only. The sync job alone has repository contents write access.

The publisher checks stable versions newer than each catalog entry in ascending version order. Each verified version gets its own catalog commit and GitHub release. Invalid imports leave the previous package in place and fail the run. Other verified updates can still advance. Drafts, prereleases and older versions are excluded.

The tag uses the UTC date and first twelve characters of the catalog commit, for example `v2026.12.15.d941cef15b14`. Changes to unrelated files do not create releases. The publisher checks the uploaded `releases.json` digest on the draft, publishes it and verifies the remote tag and downloaded bytes. After a failed upload the next run first verifies the existing snapshot against the source archives. It can finish a matching draft or create a missing release without a new catalog commit. A conflicting tag, target or asset stops publication. Inspect that state before retrying and never overwrite published files.

### Automatic updates on macOS

This optional per-user agent requires Python 3, GitHub CLI access and the signed-in `codex`, `cursor-agent` and `opencode` CLIs. Configure all three hosts against this marketplace first. Use the [Codex sparse checkout](../README.md#codex) for new registrations or [adjust an existing Git source](../README.md#existing-codex-marketplace) before installation. The agent installer leaves Codex configuration and plugin selections untouched.

Run once from a reviewed checkout.

```sh
python3 local_updates.py install
```

The installer sets `ProcessType` to `Standard` so macOS uses its normal scheduling limits during downloads. With `Background`, a checkout can take longer than the native client's Git timeout. The LaunchAgent runs at login and every 15 minutes while signed in.

It verifies the latest stable release against the tag and checks the package trees on `main` before using the native clients. It refreshes the configured Codex source and personal Grok Build index and targets existing OpenCode packages by their exact source. It leaves disabled plugins, hook trust and unrelated sources alone. A host failure is retried independently. Grok Build may need to be open to refresh its desktop cache. Start a new session to pick up updated skills.

```sh
cat "$HOME/Library/Application Support/Geldmacher/Marketplace/status.json"
launchctl print "gui/$(id -u)/de.geldmacher.marketplace-update"
```

#### Existing LaunchAgents

The installer refuses to overwrite an existing job. To change only the scheduling of a previous installation, check that the job is idle and that its plist points to the installed Geldmacher script. Back up the plist first. If it still uses `Background`, run the following commands as the signed-in user.

```sh
plist="$HOME/Library/LaunchAgents/de.geldmacher.marketplace-update.plist"
domain="gui/$(id -u)"
plutil -replace ProcessType -string Standard "$plist" &&
  launchctl bootout "$domain/de.geldmacher.marketplace-update" &&
  launchctl bootstrap "$domain" "$plist"
```

Reloading starts a check immediately. Verify `ProcessType` with `plutil -extract ProcessType raw "$plist"`, then check the job and status file above. The scheduling change preserves the installed script and update history. If bootstrap fails, restore the saved plist and bootstrap it again.

To stop scheduled updates, run `launchctl bootout "gui/$(id -u)/de.geldmacher.marketplace-update"` and move `~/Library/LaunchAgents/de.geldmacher.marketplace-update.plist` out of LaunchAgents. The installed script is a fixed local copy. To replace it, stop the job and move the previous plist, script and status file to a backup directory before installing the reviewed replacement.

### OpenCode guard importer

If a schema 3 Security release declares the OpenCode guard but the generated wrapper lacks it, dispatch synchronization after the importer update. It verifies the original release again and refreshes the generated OpenCode package for the existing tag. OpenCode can pick up the repaired package from the new Marketplace commit.

### Configure release notifications

1. Register a GitHub App owned by `geldmacher` with **Actions: Read and write** repository permission, disable webhooks, and install it only on `geldmacher/marketplace`.
2. In each of the four upstream repositories, set the Actions variable `MARKETPLACE_APP_CLIENT_ID` and the Actions secret `MARKETPLACE_APP_PRIVATE_KEY` for the app. The upstream workflows use an installation token scoped to the marketplace to dispatch `sync-marketplace.yml` on `main`.
3. Use **Actions → Synchronize Marketplace → Run workflow** on `main` for the first import or a retry. The workflow summary lists each source and reports validation failures.
