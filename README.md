# Geldmacher Marketplace

Install Workflow, Design, Efficiency, and Security from a single catalog. The catalog distributes the stable Grok Build and Codex packages from the four source repositories.

| Plugin | Source and releases | OpenCode 2.1.2 installation |
| --- | --- | --- |
| Workflow | [geldmacher/workflow](https://github.com/geldmacher/workflow/releases) | [Installation guide](https://github.com/geldmacher/workflow/blob/main/docs/installation.md) |
| Design | [geldmacher/design](https://github.com/geldmacher/design/releases) | [Installation guide](https://github.com/geldmacher/design/blob/main/docs/installation.md) |
| Efficiency | [geldmacher/efficiency](https://github.com/geldmacher/efficiency/releases) | [Installation guide](https://github.com/geldmacher/efficiency/blob/main/docs/installation.md) |
| Security | [geldmacher/security](https://github.com/geldmacher/security/releases) | [Installation guide](https://github.com/geldmacher/security/blob/main/docs/installation.md) |

## Grok Build

In **Customize → Add → Import from GitHub**, enter `https://github.com/geldmacher/marketplace`, select the user scope, and install the plugins you want. Start a fresh Cloud Agent after installing or refreshing plugins. Use `/efficiency-install-release` and `/security-install-release` for the separate local release installers.

## Codex

```sh
codex plugin marketplace add geldmacher/marketplace
codex plugin list
codex plugin add geldmacher-security@geldmacher-marketplace
codex plugin marketplace upgrade geldmacher-marketplace
```

Choose any of `geldmacher-workflow`, `geldmacher-design`, `geldmacher-efficiency`, and `geldmacher-security` in place of `geldmacher-security`. In the desktop app, open the Plugins Directory and select **Geldmacher Marketplace**. Start a new task after installing or upgrading and verify the installed version. Keep one active source per plugin when switching to this catalog.

## Release synchronization

`releases.json` records the release, tagged commit, and verified archive SHA-256 for each platform. GitHub Actions compares the latest stable releases against that record and promotes both platform packages together. Failed releases retain their previous package pair. The first snapshot requires all four pairs.

### Configure release notifications

1. Register a GitHub App owned by `geldmacher` with **Actions: Read and write** repository permission, disable webhooks, and install it only on `geldmacher/marketplace`.
2. In each of the four upstream repositories, set the Actions variable `MARKETPLACE_APP_CLIENT_ID` and the Actions secret `MARKETPLACE_APP_PRIVATE_KEY` for the app. The upstream workflows use an installation token scoped to the marketplace to dispatch `sync-marketplace.yml` on `main`.
3. Use **Actions → Synchronize Marketplace → Run workflow** on `main` for the first import or a retry. The workflow summary lists each source and reports validation failures.

To roll back, disable the synchronization workflow, revert the affected catalog snapshot commit on `main`, and keep synchronization paused until an appropriate stable upstream release is available. Use a new corrective upstream release if previously published release assets or tags need correction.
