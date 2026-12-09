# Maintaining the marketplace

User installation is in the [README](../README.md). This page covers [release synchronization](#release-synchronization), including the [OpenCode guard importer](#opencode-guard-importer), [release notifications](#configure-release-notifications), and [rollback](#rollback).

## Release synchronization

`releases.json` records the release, tagged commit, and verified archive SHA-256 for each platform. GitHub Actions compares the latest stable releases against that record and promotes a plugin's platform packages together. Failed releases retain their previous package set. The first snapshot requires all four plugins.

A completed sync writes [`releases.json`](../releases.json), [`.cursor-plugin/marketplace.json`](../.cursor-plugin/marketplace.json), and [`.agents/plugins/marketplace.json`](../.agents/plugins/marketplace.json), and publishes promoted packages under `grok-build/`, `codex/`, and `opencode/`. The README is maintained by hand.

### OpenCode guard importer

If a Security release that declares the OpenCode guard was imported with an older importer, rerun synchronization after the importer update. It verifies the original release again and refreshes the generated OpenCode package for the existing tag. OpenCode can pick up the repaired package from the new Marketplace commit.

### Configure release notifications

1. Register a GitHub App owned by `geldmacher` with **Actions: Read and write** repository permission, disable webhooks, and install it only on `geldmacher/marketplace`.
2. In each of the four upstream repositories, set the Actions variable `MARKETPLACE_APP_CLIENT_ID` and the Actions secret `MARKETPLACE_APP_PRIVATE_KEY` for the app. The upstream workflows use an installation token scoped to the marketplace to dispatch `sync-marketplace.yml` on `main`.
3. Use **Actions → Synchronize Marketplace → Run workflow** on `main` for the first import or a retry. The workflow summary lists each source and reports validation failures.

## Rollback

To roll back, disable the synchronization workflow, revert the affected catalog snapshot commit on `main`, and keep synchronization paused until an appropriate stable upstream release is available. Use a new corrective upstream release if previously published release assets or tags need correction.
