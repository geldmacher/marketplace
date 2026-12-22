# Geldmacher Marketplace

Install Workflow, Design, Efficiency, and Security from a single source. The catalog distributes stable releases for Grok Build, Codex, and OpenCode.

Installing from this marketplace gives one source for all hosts, verified stable releases, and an update path. Use the [direct release installer](#direct-release-installer) only when explicitly choosing GitHub releases. If a Marketplace update fails, resolve that error before changing sources.

| Plugin ID | What it does | Source |
| --- | --- | --- |
| `geldmacher-workflow` | Structures planning, implementation, review, and corrections. | [Workflow](https://github.com/geldmacher/workflow) |
| `geldmacher-design` | Helps design, build, and review accessible web interfaces. | [Design](https://github.com/geldmacher/design) |
| `geldmacher-efficiency` | Helps simplify code, instructions, and delivery communication. | [Efficiency](https://github.com/geldmacher/efficiency) |
| `geldmacher-security` | Reviews security risks and offers focused and full audit workflows. | [Security](https://github.com/geldmacher/security) |

Current versions are the `tag` values in [`releases.json`](releases.json) for `workflow`, `design`, `efficiency`, and `security`. Release history is on each source repository's Releases page: [Workflow](https://github.com/geldmacher/workflow/releases), [Design](https://github.com/geldmacher/design/releases), [Efficiency](https://github.com/geldmacher/efficiency/releases), and [Security](https://github.com/geldmacher/security/releases).

Releases are promoted automatically from the source repositories and verified by SHA-256 (see [docs/maintaining.md](docs/maintaining.md)).

Each verified stable plugin update gets a [Marketplace release](https://github.com/geldmacher/marketplace/releases) with the matching `releases.json`. On macOS, you can [enable automatic local updates](docs/maintaining.md#automatic-updates-on-macos) for existing Marketplace installations.

## Grok Build

Grok Build requires an active GitHub connection to import the Geldmacher Marketplace and use its plugins.

In **Customize → Marketplace → Add Marketplace → Import from GitHub**, enter `https://github.com/geldmacher/marketplace`, select the user scope, and install the plugins you want. Where Grok Build offers **Refresh** or automatic refresh for the source, use that control. Start a fresh Cloud Agent to pick up updated versions.

### Using the skills

In a Cloud project, use the **+** menu next to the coordinator prompt to search for and select a skill explicitly. Send the prompt with that slash selection to load the skill and its supporting files in the cloud.

## Codex

For a new installation, register the Git source once with both sparse paths. Codex needs `.agents/plugins` for the catalog and `codex` for all four plugin packages. Skipping the other hosts' packages reduces the risk of a Git timeout. If the source is already registered, [update its existing entry](#existing-codex-marketplace) instead.

```sh
codex plugin marketplace add geldmacher/marketplace --sparse .agents/plugins --sparse codex
codex plugin list -m geldmacher-marketplace --available
```

Choose a plugin ID from the table and replace `<plugin-id>` below. In the desktop app you can also open the Plugins Directory and select **Geldmacher Marketplace**.

```sh
codex plugin add '<plugin-id>@geldmacher-marketplace'
```

For later updates, run `codex plugin marketplace upgrade geldmacher-marketplace`. Start a new task after installing or upgrading and verify the installed version.

When Security supplies a Guard hook, trust it in `/hooks` (or **Settings → Hooks**). The hook reads the active plugin bundle. Check for pending hook review after an update. Resumed or forked tasks keep their previously loaded context, so start a fresh task after trusting, updating, or removing Security to pick up that change.

### Existing Codex marketplace

Run `codex plugin marketplace list --json` and confirm that `geldmacher-marketplace` points to the Git repository `geldmacher/marketplace`. If it uses a full checkout, back up your Codex `config.toml` (normally `~/.codex/config.toml`). In the existing `[marketplaces.geldmacher-marketplace]` table, add the following setting or replace its empty list.

```toml
sparse_paths = [".agents/plugins", "codex"]
```

If you already use custom sparse paths, append only the missing paths to the existing list. Keep the source, Git ref, plugin selections and hook trust settings unchanged. Upgrade the existing registration and verify that all four plugins appear in the catalog.

```sh
codex plugin marketplace upgrade geldmacher-marketplace
codex plugin list -m geldmacher-marketplace --available
```

## OpenCode

The plugins target the current OpenCode release.

```sh
opencode plugin add 'github:geldmacher/marketplace#main::path:opencode/<plugin-id>'
opencode plugin list
```

Replace `<plugin-id>` with an ID from the table. When `opencode plugin list` shows the Marketplace plugins you installed, you can check for updates or update a plugin.

```sh
opencode plugin check
opencode plugin update 'github:geldmacher/marketplace#main::path:opencode/<plugin-id>'
```

Use a fresh session to check that the skills and commands load. The source follows the catalog branch, so OpenCode can pick up updates on its own.

Security releases that declare Guard activation load it from the active Marketplace package. No global instruction file is required.

## Direct release installer

Starting with the first schema 3 release of each plugin, direct installs and forward updates follow the same steps. Confirm the new release is available before changing sources. Use the release skill below or a trusted current checkout of that plugin with Node.js 22 or later. No installed copy is required. This example uses Codex and a new download directory.

```sh
npm run install:release -- --host codex --download-dir ./release
npm run install:release -- --host codex --release-dir ./release --dry-run
npm run install:release -- --host codex --release-dir ./release --archive-sha256 "$archive_sha256"
```

Before the final command, check the source, version and destination. Set `archive_sha256` to the preview's exact hash. For Grok Build use `cursor`, for OpenCode use `opencode`. If the preview requires `--confirm-local-source`, disable the competing copy in Grok Build or verify its removal in Codex Plugins Directory. A previous direct installation requires a one-time clean reinstall. See the plugin guide for details.

| Plugin | Release skill | Guide |
|---|---|---|
| Design | `design-install-release` | [Design installation](https://github.com/geldmacher/design/blob/main/docs/installation.md) |
| Efficiency | `efficiency-install-release` | [Efficiency installation](https://github.com/geldmacher/efficiency/blob/main/docs/installation.md) |
| Security | `security-install-release` | [Security installation](https://github.com/geldmacher/security/blob/main/docs/installation.md) |
| Workflow | `workflow-install-release` | [Workflow installation](https://github.com/geldmacher/workflow/blob/main/docs/installation.md) |

When switching to this catalog, verify that it offers the desired release, then disable or remove the corresponding old installation before enabling the new one. [Upgrading from older installs](#upgrading-from-older-installs) names the copies each host leaves behind. Check the source and version in a fresh session. Development deployments use the instructions in the source repositories.

## Upgrading from older installs

The Marketplace is the default source for Grok Build, Codex, and OpenCode. Existing Marketplace users can update normally. For a previous direct installation, identify the active copy and save your changes. After unregistering it, move its plugin directory and sibling `.geldmacher-<plugin>.release` out of the load path. Stop if ownership is unclear. Follow the relevant release notes before installing once from the chosen source. After the cleanup for your host, start a fresh session and check the source and version.

### Grok Build

Check **Customize** before enabling a second source. Disable the unwanted copy first. Local copies live under `~/.cursor/plugins/local/geldmacher-*`. Preserve local changes and the matching `.geldmacher-*.release` evidence until the transition is verified. Reload the desktop app and confirm a single source.

### Codex

Use `codex plugin list --json` to check for a personal entry or another active catalog. Remove only the conflicting entry with `codex plugin remove <plugin>@<marketplace>` before adding its new source. Disabling it leaves the registration in place. Confirm that the old ID is absent from the installed list. For a local source, remove just its entry in `~/.agents/plugins/marketplace.json` and move its folder under `~/.codex/plugins/` as described above. Leave host caches and unrelated registrations alone. Verify the source, version and skills in a new task.

### OpenCode

Run `opencode plugin list` and inspect `opencode.json` and `opencode.jsonc`. Before switching to the Marketplace, unregister only the selected local skills path and its owned commands. Before a direct installation, remove the selected Marketplace registration. Stop if ownership is unclear. Leave JSONC, unrelated commands, skill paths and settings untouched. Verify the active source in a fresh session.

## Troubleshooting

### Grok Build import without Refresh

For a personal import with no **Refresh** control, import the same URL again. The existing source and installed selections stay in place.

### OpenCode plugins not listed yet

Repeat `opencode plugin list` until it shows the Marketplace plugins you installed.
