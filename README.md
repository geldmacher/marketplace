# Geldmacher Marketplace

Install Workflow, Design, Efficiency, and Security from a single source. The catalog distributes stable releases for Grok Build, Codex, and OpenCode.

Installing from this marketplace gives one source for all hosts, verified stable releases, and an update path. The source repositories also publish release ZIPs for manual installation.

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

## Manual installation and migration

For a direct installation, update or rollback from a verified GitHub release ZIP, use the plugin's release skill from an installed copy or a source checkout. Preview the selected release first. The guides also cover manual installation.

| Plugin | Release skill | Guide |
|---|---|---|
| Design | `design-install-release` | [Design installation](https://github.com/geldmacher/design/blob/main/docs/installation.md) |
| Efficiency | `efficiency-install-release` | [Efficiency installation](https://github.com/geldmacher/efficiency/blob/main/docs/installation.md) |
| Security | `security-install-release` | [Security installation](https://github.com/geldmacher/security/blob/main/docs/installation.md) |
| Workflow | `install-release` | [Workflow installation](https://github.com/geldmacher/workflow/blob/main/docs/installation.md) |

When switching to this catalog, verify that it offers the desired release, then disable or remove the corresponding old installation before enabling the new one. [Upgrading from older installs](#upgrading-from-older-installs) names the copies each host leaves behind. Check the source and version in a fresh session. Development deployments use the instructions in the source repositories.

## Upgrading from older installs

The Marketplace is the default source for Grok Build, Codex, and OpenCode. Older local copies and release installs are not removed automatically. After the cleanup for your host, start a fresh session and check the source and version.

### Grok Build

Check **Customize** and keep only the Marketplace copy active. Remove any copy under `~/.cursor/plugins/local/geldmacher-*`.

If only `.geldmacher-efficiency.release` is left there, delete that folder before you use the Efficiency release installer. Workflow, Design, and Security keep the same kind of evidence folder under `~/.cursor/plugins/local/`: `.geldmacher-workflow.release`, `.geldmacher-design.release`, and `.geldmacher-security.release`. Delete a leftover evidence folder before using that plugin's release installer. Leaving it makes the installer stop with "Release evidence exists without its installation; inspect interrupted state before retrying".

### Codex

```sh
codex plugin list
```

If the same plugin also shows up as a personal entry, remove that entry. Optionally delete the old `~/.codex/plugins/geldmacher-*` folders.

### OpenCode

Replace `<plugin-id>` with an ID from the table.

```sh
opencode plugin update 'github:geldmacher/marketplace#main::path:opencode/<plugin-id>'
opencode plugin list
```

In `opencode.json`, `skills` should not list any `~/.config/opencode/geldmacher-*/skills` paths. Remove a leftover `~/.config/opencode/commands/install-new-release-from-repo.md`. That name is the older Efficiency and Security command. Leave the current command files in that directory: `install-release.md` (Workflow), `design-install-release.md`, `efficiency-install-release.md`, and `security-install-release.md`.

## Troubleshooting

### Grok Build import without Refresh

For a personal import with no **Refresh** control, import the same URL again. The existing source and installed selections stay in place.

### OpenCode plugins not listed yet

Repeat `opencode plugin list` until it shows the Marketplace plugins you installed.
