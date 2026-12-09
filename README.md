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

## Grok Build

Grok Build requires an active GitHub connection to import the Geldmacher Marketplace and use its plugins.

In **Customize → Marketplace → Add Marketplace → Import from GitHub**, enter `https://github.com/geldmacher/marketplace`, select the user scope, and install the plugins you want. Where Grok Build offers **Refresh** or automatic refresh for the source, use that control. Start a fresh Cloud Agent to pick up updated versions.

### Using the skills

In a Cloud project, use the **+** menu next to the coordinator prompt to search for and select a skill explicitly. Send the prompt with that slash selection to load the skill and its supporting files in the cloud.

## Codex

```sh
codex plugin marketplace add geldmacher/marketplace
codex plugin list
codex plugin add '<plugin-id>@geldmacher-marketplace'
codex plugin marketplace upgrade geldmacher-marketplace
```

Replace `<plugin-id>` with an ID from the table. In the desktop app, open the Plugins Directory and select **Geldmacher Marketplace**. Start a new task after installing or upgrading and verify the installed version.

When Security supplies a Guard hook, trust it in `/hooks` (or **Settings → Hooks**). The hook reads the active plugin bundle. Check for pending hook review after an update. Resumed or forked tasks keep their previously loaded context, so start a fresh task after trusting, updating, or removing Security to pick up that change.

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

The source repositories provide verified release ZIPs and host instructions for manual installation and rollback.

When switching to this catalog, verify that it offers the desired release, then disable or remove the corresponding old installation before enabling the new one. Check the source and version in a fresh session. Development deployments use the instructions in the source repositories.

## Troubleshooting

### Grok Build import without Refresh

For a personal import with no **Refresh** control, import the same URL again. The existing source and installed selections stay in place.

### OpenCode plugins not listed yet

Repeat `opencode plugin list` until it shows the Marketplace plugins you installed.
