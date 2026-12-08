# Geldmacher Marketplace

Install Workflow, Design, Efficiency, and Security from a single source. The catalog distributes stable releases for Grok Build, Codex, and OpenCode 2.1.2.

| Plugin ID | What it does | Source |
| --- | --- | --- |
| `geldmacher-workflow` | Structures planning, implementation, review, and corrections. | [Workflow](https://github.com/geldmacher/workflow) |
| `geldmacher-design` | Helps design, build, and review accessible web interfaces. | [Design](https://github.com/geldmacher/design) |
| `geldmacher-efficiency` | Helps simplify code, instructions, and delivery communication. | [Efficiency](https://github.com/geldmacher/efficiency) |
| `geldmacher-security` | Reviews security risks and offers focused and full audit workflows. | [Security](https://github.com/geldmacher/security) |

## Grok Build

Grok Build requires an active GitHub connection to import the Geldmacher Marketplace and use its plugins.

In **Customize → Marketplace → Add Marketplace → Import from GitHub**, enter `https://github.com/geldmacher/marketplace`, select the user scope, and install the plugins you want. For a personal import with no **Refresh** control, import the same URL again. The existing source and installed selections stay in place. Where Grok Build offers **Refresh** or automatic refresh for the source, use that control. Start a fresh Cloud Agent to pick up updated versions.

In a Cloud project, use the **+** menu next to the coordinator prompt to search for and select a skill explicitly. Send the prompt with that slash selection to load the skill and its supporting files in the cloud.

## Codex

```sh
codex plugin marketplace add geldmacher/marketplace
codex plugin list
codex plugin add '<plugin-id>@geldmacher-marketplace'
codex plugin marketplace upgrade geldmacher-marketplace
```

Replace `<plugin-id>` with an ID from the table. In the desktop app, open the Plugins Directory and select **Geldmacher Marketplace**. Start a new task after installing or upgrading and verify the installed version.

When Security supplies a Guard hook, trust it in `/hooks` (or **Settings → Hooks**) and start a fresh task. The hook reads the active plugin bundle. Check for pending hook review after an update. Resumed or forked tasks keep their previously loaded context. Start a fresh task after updating or removing Security to pick up that change.

## OpenCode 2.1.2

```sh
opencode plugin add 'github:geldmacher/marketplace#main::path:opencode/<plugin-id>'
opencode plugin list
```

Replace `<plugin-id>` with an ID from the table. In OpenCode 2.1.2, repeat `opencode plugin list` until it shows the Marketplace plugins you installed. Once they appear, you can check for updates or update a plugin.

```sh
opencode plugin check
opencode plugin update 'github:geldmacher/marketplace#main::path:opencode/<plugin-id>'
```

Use a fresh session to check that the skills and commands load. The source follows the catalog branch, so OpenCode can pick up updates on its own.

Security releases that declare Guard activation load it from the active Marketplace package. No global instruction file is required.

## Manual installation and migration

The source repositories provide verified release ZIPs and host instructions for manual installation and rollback.

When switching to this catalog, verify that it offers the desired release, then disable or remove the corresponding old installation before enabling the new one. Check the source and version in a fresh session. Development deployments use the instructions in the source repositories.

## Release synchronization

`releases.json` records the release, tagged commit, and verified archive SHA-256 for each platform. GitHub Actions compares the latest stable releases against that record and promotes a plugin's platform packages together. Failed releases retain their previous package set. The first snapshot requires all four plugins.

If a Security release that declares the OpenCode guard was imported with an older importer, rerun synchronization after the importer update. It verifies the original release again and refreshes the generated OpenCode package for the existing tag. OpenCode can pick up the repaired package from the new Marketplace commit.

### Configure release notifications

1. Register a GitHub App owned by `geldmacher` with **Actions: Read and write** repository permission, disable webhooks, and install it only on `geldmacher/marketplace`.
2. In each of the four upstream repositories, set the Actions variable `MARKETPLACE_APP_CLIENT_ID` and the Actions secret `MARKETPLACE_APP_PRIVATE_KEY` for the app. The upstream workflows use an installation token scoped to the marketplace to dispatch `sync-marketplace.yml` on `main`.
3. Use **Actions → Synchronize Marketplace → Run workflow** on `main` for the first import or a retry. The workflow summary lists each source and reports validation failures.

To roll back, disable the synchronization workflow, revert the affected catalog snapshot commit on `main`, and keep synchronization paused until an appropriate stable upstream release is available. Use a new corrective upstream release if previously published release assets or tags need correction.
