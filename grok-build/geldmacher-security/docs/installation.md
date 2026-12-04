# Install and update Security

[Back to Security](../README.md) · [Usage and examples](usage.md)

Install and update Security from the latest stable [GitHub Release](https://github.com/geldmacher/security/releases/latest). Choose the manual steps or copy a prompt for your agent. These paths use the released package for Grok Build (formerly Cursor), Codex, or OpenCode 2.1.2; no repository checkout or build is needed.

- Install for the first time: [from the marketplace](#marketplace-installation), [manually](#manual-installation), or [with your agent](#installation-prompt)
- Update Security: [manually](#manual-update) or [with the update skill](#update-with-your-agent)
- [Finish installation or find a missing skill](#finish-installation)
- [Set up the optional security guard](#optional-persistent-security-guard)
- [Resolve a conflict or roll back](#conflicts-and-recovery)
- Reference: [download verification](#manual-verified-download), [agent bootstrap procedure](#first-installation-without-the-skill), and [direct helper usage](#installed-skill-and-direct-helper-usage)

## Before you start

You need **Grok Build (formerly Cursor), Codex, or OpenCode 2.1.2** (`@opencode/cli`, not the `opencode-ai` 1.x package), **Node.js 22 or newer**, and GitHub HTTPS access. Git, npm packages, and the GitHub CLI are not required for release installation.

The installer has packages for Grok Build (`cursor`), Codex, and OpenCode and defaults to the app in which you make the request. The same helper supports macOS, Linux, and Windows; this does not mean every app and OS combination has been tested. Other Agent Plugins clients have no supported release archive. OpenCode 1.x is not a supported host. The Grok Build terminal UI is a different product and is not a release host.

## Install for the first time

### Marketplace installation

- **Grok Build:** Open **Customize → Add → Import from GitHub**, enter `https://github.com/geldmacher/marketplace` and install **Security** from the Geldmacher marketplace. Start a fresh Cloud Agent to use the account installation.
- **Codex:** Run `codex plugin marketplace add geldmacher/marketplace` and `codex plugin add geldmacher-security@geldmacher-marketplace`, then start a new Codex task. To refresh the catalog later, run `codex plugin marketplace upgrade geldmacher-marketplace` and verify the installed version.
- **OpenCode 2.1.2:** Use the [verified release ZIP](#manual-installation) or the [agent-assisted installation prompt](#installation-prompt).

If you install Security from the marketplace, update it through the same marketplace. The direct release installer below updates a local release installation.

### Manual installation

1. Open the [latest stable GitHub Release](https://github.com/geldmacher/security/releases/latest) and note its version.
2. Download the package for your app: `geldmacher-security-cursor-v<version>.zip` for Grok Build, `geldmacher-security-codex-v<version>.zip`, or `geldmacher-security-opencode-v<version>.zip`. Download `SHA256SUMS` and `provenance.json` from that same release into the same new directory. GitHub's **Source code** archives are development sources, not installable plugin packages. Extra checksum lines for the other hosts are expected.
3. [Verify the download](#manual-verified-download) before extracting it into a temporary directory.
4. Follow the [Grok Build](#grok-build), [Codex](#codex), or [OpenCode](#opencode) procedure to place the complete package at its installation path and finish the app's installation steps.
5. [Confirm activation](#finish-installation) in the reloaded app or a new task. Keep the downloaded release files with the version so they are available for later recovery.

### Installation prompt

Paste this request into Grok Build, Codex, or OpenCode:

```text
Install the latest stable Security release from
https://github.com/geldmacher/security for my current app.
Follow https://github.com/geldmacher/security/blob/main/docs/installation.md,
section "First installation without the skill".
Verify the release before installing and tell me whether a reload or new task is needed.
```

Your agent identifies the app, downloads and verifies one release, previews the installation, and applies it under your request. It reports the installed version and the next activation step. If the existing installation contains local changes or a newer version, it asks before replacing that specific installation. Replacement removes the previous plugin directory and does not retain a copy.

You do not need to run the technical steps later in this guide yourself when the agent completes them for you. Continue with [Finish installation](#finish-installation).

## Update Security

### Manual update

1. Download the latest stable package for your app, `SHA256SUMS`, and `provenance.json` together, then [verify the download](#manual-verified-download).
2. Preserve any local changes you want to keep separately. Replacing the plugin directory removes the previous directory and does not retain a copy.
3. Extract the new archive into a temporary directory. Replace the installed source with its complete `geldmacher-security` directory at the same path; do not merge files from different versions.
4. Finish the update for your app: [reload Grok Build](#grok-build), or [refresh/reinstall Security in Codex](#codex) and verify the refreshed cache version before starting a new task. For Codex, preserve the existing Marketplace entry and its source path.

If an update fails, follow [recovery and rollback](#conflicts-and-recovery). To have download checks and installation handled for you, use the update skill below.

### Update with your agent

Use the update skill that appears in your host. The release installer first shipped in Security 0.1.0; older releases expose a different skill name in Grok Build and Codex. If the skill is missing, use the [first-installation prompt](#installation-prompt) to update the existing installation.

**Grok Build:**

```text
/security-install-release Update Security to the latest stable GitHub Release for Grok Build.
```

**Codex:**

```text
$geldmacher-security:security-install-release Update Security to the latest stable GitHub Release for Codex.
```

**OpenCode:**

```text
@security-install-release Update Security to the latest stable GitHub Release for OpenCode.
```

`/security-install-release` sends the same request.

The skill downloads and verifies the selected release, previews the update, and applies it under your request. It reports any remaining activation step. Replacing an installation removes the previous plugin directory and does not retain a copy.

For an older installation or a missing update skill, use the [installation prompt](#installation-prompt) instead.

To inspect an update without installing it, replace the request with “Preview the latest stable Security update for this app. Preview only.” The preview may download temporary files, but it does not change your plugin, marketplace, or cache. A normal update request authorizes the ordinary installation after preview; app permission prompts still apply.

## Finish installation

Follow the installer's reported next step:

| Result | What it means | What to do |
| --- | --- | --- |
| Grok Build: `installed` | The verified plugin files are in place. | Reload Grok Build, confirm the skill in Customize, then try `/security`. |
| Codex: `installed` | The source and the app's installed cache copy were checked. | Restart the app if needed, confirm the plugin is enabled, review any trust request, and start a new task. Then try `$geldmacher-security:security`. |
| Codex: `prepared` | Files are ready, but installation through Codex is still pending. | Follow the reported desktop steps in [Codex](#codex), then start a new task. |
| OpenCode: `installed` | The package, skills registration, and Security commands are on disk. | Start a new OpenCode session, then try `@security` or `/security`. |
| `no_op: true` | This run changed no installation files. | No extra reload is needed solely for this run. Any previously unfinished activation step still applies. |

**Try it:** ask the skill to review current changes in a project. Seeing it available in the new or reloaded session checks discovery; the installer's file checks alone cannot show that a running task loaded it.

If the skill is missing, check the [installed layout](#verify-the-installed-layout), then follow the [Grok Build](#grok-build) or [Codex](#codex) activation steps. For Codex, use the app's refresh or reinstall action if needed; do not delete its cache manually.

Grok Build must allow local imports. It can load both a local copy and a Marketplace copy of the same plugin. To verify the local copy, temporarily remove the Marketplace copy if your team policy allows it. Then reload Grok Build and confirm the skill in Customize. See the [Grok Build plugin guide](https://docs.grok.com/build/agents-window/plugins#test-plugins-locally).

## Optional persistent security guard

Grok Build already applies the short guard. Codex and OpenCode do not, until you approve a separate patch. Plugin installation leaves global instructions unchanged.

### Codex

```text
$geldmacher-security:security-guard-setup Check the current status and preview setup of the persistent security guard.
```

The skill reads the active global `AGENTS.override.md` or `AGENTS.md`, verifies the stable plugin source reported by `codex plugin list --json`, and shows the exact proposed patch. To apply it, approve that patch and request configuration. Then start a new task.

The managed block tells Codex to read an absolute Markdown link to the installed package's `AGENTS.md` before the first response in each task. It does not rely on `@path` expansion. The package's `AGENTS.md` alone is not automatically global.

### OpenCode

```text
@security-guard-setup Check the current status and preview setup of the persistent security guard.
```

The skill previews a marked block in `~/.config/opencode/AGENTS.md`. It does not modify `opencode.json`, `opencode.jsonc`, or command files. To apply it, approve that patch and request configuration. Then start a new session.

The link targets the installed package's `skills/security-guard-setup/references/security-guard.md`. This package does not install a root `AGENTS.md`.

### How the reference works

An update at the same stable installation path replaces the guard text without changing the global reference. Start a new task or session to use the updated text. Cache paths, `.build` output, temporary directories, and development checkouts are not supported reference targets.

A missing global file is valid for first setup. An intact reference needs no change. Modified blocks, duplicate or unpaired markers, equivalent unmarked rules, missing plugin files, and conflicting sources are reported without overwriting them. A configured reference is not proof that a fresh task has loaded it or followed it.

### Remove the guidance

Ask the same skill to preview removal, then approve that diff. It removes only its recognized managed block and preserves other instructions. It can remove a broken reference even if the plugin source has disappeared.

Disabling the plugin does not remove this global block. If you no longer want the guidance, remove it separately; deleting the plugin first can leave a broken link.

## Conflicts and recovery

### When replacement needs a decision

The preview reports `previous_version`, the selected version, and `replacement_requires_approval` when the existing installation is newer, locally modified, or cannot be matched to the current release evidence.

**Example:** Your installed copy has edits that are not in the selected release. The agent must identify that copy and explain that replacement would remove those edits from the active installation. Only your explicit decision to replace it permits `--replace-existing`.

That flag removes the previous directory and does not retain a copy. It cannot bypass a wrong plugin identity, unsafe paths, a conflicting marketplace source, or failed release checks.

### Keep the current release evidence

The adjacent `.geldmacher-security.release` directory holds evidence for the current installation. Keep it so future updates can recognize local modifications. Install and deploy do not copy the previous plugin directory, shared OpenCode files, or Marketplace bytes to disk.

### Recover after a failed install

Read the error report before retrying. It says what changed.

A failure before the plugin directory is replaced leaves the previous installation in place. A failure after that replacement stops. The new directory stays, and the previous directory is not retained. Shared OpenCode files that this same run already wrote are rewritten from the bytes kept in memory. The personal Marketplace is handled the same way when this run changed it. Neither rewrite copies those files to a second location.

If a native Codex operation failed, the report may say `native_installation: unverified_after_failure`. The cache may differ from the plugin directory. Reinstall the selected release through Codex and verify its installed cache. Never clear the cache directory manually.

An interrupted process may leave an `.install-lock` directory. Inspect its owner and recorded paths; remove only an abandoned lock after confirming that no installation is running.

### Roll back to a previous version

Rollback means installing an older GitHub release. Download that release, or reuse its directory, and run the helper with `--release-dir` or `--download-dir`. Preview the downgrade, approve replacement of the identified installation, and apply with `--replace-existing`. See [direct helper usage](#installed-skill-and-direct-helper-usage).

For a manual install, place the complete older package with the [Grok Build](#grok-build), [Codex](#codex), or [OpenCode](#opencode) procedure. Use the complete package for the selected version. In Codex, also refresh the native installation and verify the cache before treating rollback as complete.

## First installation without the skill

This section is the procedure for the agent receiving the first-install request above. It verifies the downloaded package before running its installer.

The installer is included from release 0.1.0 onward. Older Grok Build and Codex packages use `skills/install-new-release-from-repo/`. If a selected release lacks the installer, use the manual installation sections below.

The receiving agent performs these steps without requiring a development checkout:

1. Identify Grok Build (formerly Cursor), Codex, or OpenCode 2.1.2 from the session, or ask the user if uncertain. Grok Build is the desktop app and uses `--host cursor`. OpenCode means `@opencode/cli` 2.1.2, not `opencode-ai`. When an older installed copy of this skill names only Cursor and Codex, follow this guide from the selected release tag for the host list. Check Node.js 22 or newer. Resolve `https://api.github.com/repos/geldmacher/security/releases/latest` once; require a published, non-prerelease `vMAJOR.MINOR.PATCH` tag. Keep that exact version for all following downloads.
2. Download the matching `geldmacher-security-<host>-v<version>.zip`, `SHA256SUMS`, and `provenance.json` from that release into a new temporary directory. The archive URL must be under `https://github.com/geldmacher/security/releases/download/<tag>/`. Do not run downloaded code yet.
3. Verify exactly the selected ZIP and `provenance.json` using the checksum recipes below. Confirm provenance identifies `geldmacher-security`, `geldmacher/security`, the selected version/tag, and that selected archive. These checks establish consistency with assets obtained from the expected GitHub repository; they are not independent release signatures.
4. Inspect the ZIP with the agent's available archive inspection tools before extraction. Require one `geldmacher-security/` root, regular files/directories only, and reject links, absolute paths, `..`, duplicate paths, backslashes, Windows drive/device paths, and double nesting. Extract only into another newly created temporary directory, never directly into an installed plugin. If safe archive inspection is unavailable, stop with that prerequisite rather than executing an unchecked installer.
5. Locate `skills/security-install-release/scripts/install-release.mjs` inside the verified plugin directory for Grok Build and Codex. For OpenCode, use `skills/security-install-release/scripts/install-release.mjs`, or the original path in older archives. Invoke it with the selected host and `--release-dir` pointing at the downloaded ZIP/checksum/provenance directory, first with `--dry-run`. Grok Build uses `--host cursor`. It revalidates the archive structure, receipt, manifest, file count and content hash before any installation. If the selected release predates the helper, follow the manual host procedure below instead.
6. Apply with the same helper, host and `--release-dir`, omitting `--dry-run`, under the user's installation request. Follow the helper's conflict and native permission messages, then clean up only the temporary download/extraction directories from this invocation. Finish with the reported host activation step. Roll back by installing an older GitHub release.

## Installed skill and direct helper usage

The skill resolves its helper relative to its own location, so it also works from a Codex cache and when the current working directory is another project. Paths containing spaces must be passed as quoted arguments.

```sh
node "/absolute/path/to/skill/scripts/install-release.mjs" --host cursor --download-dir "/new/temporary/release-directory"
node "/absolute/path/to/skill/scripts/install-release.mjs" --host cursor --release-dir "/new/temporary/release-directory" --dry-run
node "/absolute/path/to/skill/scripts/install-release.mjs" --host cursor --release-dir "/new/temporary/release-directory"
```

Substitute `codex` for Codex or `opencode` for OpenCode. These commands also work in PowerShell with actual absolute paths. `--download-dir` creates a new directory and performs only download/verification. `--release-dir` pins already downloaded assets and requires no network. A direct invocation without either option resolves and installs latest in one run. A dry run may download temporary files and inspect the native CLI, but changes no plugin, marketplace, or cache.

For Codex, the helper preserves the personal marketplace's existing name, interface and unrelated entries; an existing Security entry must already point at the documented local source. It checks `codex plugin marketplace list --json` resolves the name to the intended personal root before calling `codex plugin add <plugin>@<actual-marketplace-name> --json`, then verifies `codex plugin list --json` plus the selected cache bytes. It respects the current `CODEX_HOME` for cache inspection. It does not manually create or delete cache copies. If the CLI is missing, `status: prepared` reports the exact desktop installation steps still needed. Other CLI errors stop the run.

## Manual verified download

Each Security GitHub Release contains separate packages for Grok Build (`cursor`), Codex, and OpenCode. Download only the archive for the intended host plus `SHA256SUMS` and `provenance.json` from the [latest GitHub Release](https://github.com/geldmacher/security/releases/latest). You do not need the other host archives or `RELEASE_NOTES.md` to verify this selected download. Do not install an archive until both the selected archive and `provenance.json` match their entries in `SHA256SUMS`. Extra checksum lines for the other hosts are expected and are not a mismatch. The Grok Build desktop archive name stays `geldmacher-security-cursor-v<version>.zip`.

### Verify the download

On macOS or Linux, replace the example version and host when necessary, then verify exactly the two downloaded files that are covered by `SHA256SUMS`:

```sh
archive="geldmacher-security-cursor-v0.5.0.zip"

verify_release_file() {
  file="$1"
  checksum_line="$(awk -v file="$file" '$2 == file { print; count++ } END { exit count == 1 ? 0 : 1 }' SHA256SUMS)" || {
    echo "SHA256SUMS must contain exactly one entry for $file" >&2
    exit 1
  }
  if command -v sha256sum >/dev/null 2>&1; then
    printf '%s\n' "$checksum_line" | sha256sum -c -
  else
    printf '%s\n' "$checksum_line" | shasum -a 256 -c -
  fi
}

verify_release_file "$archive" || exit 1
verify_release_file "provenance.json" || exit 1
```

On Windows PowerShell, the equivalent check selects the exact two entries before comparing their hashes:

```powershell
$archive = "geldmacher-security-cursor-v0.5.0.zip"
$files = @($archive, "provenance.json")
$checksumLines = Get-Content -LiteralPath .\SHA256SUMS

foreach ($file in $files) {
  $pattern = '^(?<hash>[0-9a-fA-F]{64})\s+\*?' + [regex]::Escape($file) + '$'
  $matches = @($checksumLines | Select-String -Pattern $pattern)
  if ($matches.Count -ne 1) {
    throw "SHA256SUMS must contain exactly one entry for $file"
  }
  $expected = $matches[0].Matches[0].Groups['hash'].Value.ToLowerInvariant()
  $actual = (Get-FileHash -LiteralPath ".\$file" -Algorithm SHA256).Hash.ToLowerInvariant()
  if ($actual -ne $expected) {
    throw "SHA-256 mismatch for $file"
  }
  Write-Host "$($file): OK"
}
```

`provenance.json` additionally identifies the exact version, tag, repository commit, Git tree, target content hashes, archive hashes, file counts, release-gate result, release-notes hash, and receipt. Confirm that its version, tag, repository, and selected archive name describe the intended release. A checksum or identity mismatch is a hard stop.

Schema 1 provenance lists exactly `cursor` and `codex` under `targets`. Schema 2 adds `opencode` and keeps the same `cursor` and `codex` target fields. Installing one host reads `targets.<host>` for that host. Additional target keys are compatible and must not be rejected because an older installer knew a shorter host list. `published_assets` may name the other host archives; verifying the selected archive does not require downloading them. Security 0.1.0 publishes schema 2. A helper that only accepts schema 1 rejects that provenance; follow this guide from the selected release tag instead of that older helper. There is no `grok` target. Grok Build desktop installs the `cursor` target.

Every archive must expand to exactly one top-level `geldmacher-security/` directory. Avoid an additional nesting level such as `geldmacher-security/geldmacher-security/`. Before installation, confirm that the host manifest is located at:

- Grok Build: `geldmacher-security/.cursor-plugin/plugin.json`
- Codex: `geldmacher-security/.codex-plugin/plugin.json`
- OpenCode: `geldmacher-security/.opencode-plugin/plugin.json`

<a id="cursor"></a>

## Grok Build

Grok Build is the desktop app formerly named Cursor (renamed 2026-11-30). It still loads this package as a Cursor-format plugin. The release archive is `geldmacher-security-cursor-v<version>.zip`, and the installer host is `cursor`.

Install the contents at the local plugin path:

- macOS/Linux: `~/.cursor/plugins/local/geldmacher-security`
- Windows: `%USERPROFILE%\.cursor\plugins\local\geldmacher-security`

Keep the manifest at `.cursor-plugin/plugin.json` inside this package. Grok Build still reads project rules from `.cursor/rules/`, project skills from `.cursor/skills/`, and the plugin root from `${CURSOR_PLUGIN_ROOT}`. Hook event names are unchanged. Do not move this package to a `.grok-plugin` directory or `~/.grok/plugins`. Those paths belong to the Grok Build terminal UI, which this release does not target.

On macOS the current desktop app is `/Applications/Grok Build.app` or `~/Applications/Grok Build.app`. An older install can still be `/Applications/Cursor.app` or `~/Applications/Cursor.app`. Either app reads the path above. This installer does not look up or launch an app bundle.

For a first installation, extract the archive to a temporary directory and move its single `geldmacher-security` directory to that destination. For an update, remove the current directory, place the new complete directory at the same path, and do not merge old and new files. Then reload Grok Build (Developer: Reload Window, or restart the app). Installation on disk and live plugin discovery are separate checks.

To roll back, install an older GitHub release at the same path and reload Grok Build. Keep that release's archive, `SHA256SUMS`, and `provenance.json` so the installed bytes remain verifiable.

## Codex

Install the contents at the personal Codex plugin path:

- macOS/Linux: `~/.codex/plugins/geldmacher-security`
- Windows: `%USERPROFILE%\.codex\plugins\geldmacher-security`

The personal Marketplace file is:

- macOS/Linux: `~/.agents/plugins/marketplace.json`
- Windows: `%USERPROFILE%\.agents\plugins\marketplace.json`

For a first installation, this is a complete personal Marketplace document. The `source.path` starts with `./` and is relative to the Marketplace root (the user home directory), not to the `.agents/plugins/` directory:

```json
{
  "name": "geldmacher-personal",
  "interface": {
    "displayName": "Geldmacher Plugins"
  },
  "plugins": [
    {
      "name": "geldmacher-security",
      "source": {
        "source": "local",
        "path": "./.codex/plugins/geldmacher-security"
      },
      "policy": {
        "installation": "AVAILABLE",
        "authentication": "ON_INSTALL"
      },
      "category": "Developer Tools"
    }
  ]
}
```

If `marketplace.json` already exists, preserve its top-level `name`, `interface`, and every unrelated item in `plugins`. Add or replace only the `geldmacher-security` item shown above; do not replace the whole catalog merely to install this plugin.

Source placement is not installation or activation. After creating or changing the Marketplace entry or its source directory:

1. Fully quit and restart the ChatGPT/Codex desktop app; closing only its window is insufficient.
2. Open the **Plugins Directory**, choose **Geldmacher Plugins** (or the preserved display name of your existing personal Marketplace), and install Security. For an update or rollback, use the available refresh or reinstall action there so the host materializes the selected source again.
3. Confirm that the installed copy exists below `~/.codex/plugins/cache/geldmacher-personal/geldmacher-security/local/` on macOS/Linux or `%USERPROFILE%\.codex\plugins\cache\geldmacher-personal\geldmacher-security\local\` on Windows. If an existing Marketplace keeps another top-level `name`, that name replaces `geldmacher-personal` in the cache path. Local Marketplace plugins run from this cache copy, not directly from `~/.codex/plugins/geldmacher-security`.
4. Review any plugin trust request, then start a new Codex task. An already running task does not prove that the refreshed cache copy is active.

These Marketplace, cache, restart, Plugins Directory, and new-task boundaries follow the [official OpenAI plugin documentation](https://developers.openai.com/plugins/build/plugins).

For an update, replace the source with the complete verified directory from the new archive, keep the Marketplace entry pointed at the same path, and repeat all four activation steps above. The previous source directory is not retained. Verify the manifest version in the refreshed cache copy before starting the new task.

For rollback, install an older GitHub release at the same source path, keep the Marketplace entry unchanged, and repeat the same restart, Plugins Directory refresh or reinstall, cache-version check, and new-task steps. Do not combine files from different versions and do not treat the source bytes as proof that the cached installed copy changed.

## OpenCode

Install the package at:

- macOS/Linux: `~/.config/opencode/geldmacher-security`
- Windows: `%USERPROFILE%\.config\opencode\geldmacher-security`

OpenCode configuration and commands are shared. Merge only this plugin's entries and preserve all unrelated settings, skill paths, and commands. Keep originals in memory and create no backups. Roll back by installing an older GitHub release.

OpenCode 2.1.2 discovers skills from directories listed in the `skills` array of `opencode.json` or `opencode.jsonc`. Register this package's `skills/` directory with an absolute path. Relative paths in `skills` are resolved from the working directory, not from the config file, so do not use a relative entry. Leave `opencode.jsonc` unchanged. Preserve all existing keys and skill entries. Add the absolute `skills/` path only when that path is absent. The helper keeps the original bytes of `opencode.json` and Security command files in memory only. If a write in the same run fails, it rewrites those files from that memory and does not copy them to disk. A second run that changes nothing does not write.

Skill ids are the directory names. Model auto-invocation stays enabled. `@security` loads the skill. `/security` runs the command that loads the same skill. The same pair works for every packaged skill, including `@security-audit` and `@security-guard-setup`. Commands live in the package and are installed to `~/.config/opencode/commands/<name>.md`. Stop if a destination file exists and its ownership cannot be verified. A skill name alone does not establish ownership.

The manifest's `opencodeCompatibility` value is `2.1.2`. Do not add `CLAUDE.md`, `opencode/slash`, or `opencode/autoinvoke: false`. Do not install this package into `~/.agents/skills` or `~/.claude/skills`.

For an update, replace the whole package directory. Keep the skills path. Replace only Security command files. Use `/security-install-release` or `@security-install-release` to update from OpenCode. A leftover `/security-install-release` from an older release is shared by name and may belong to another installation. Leave it in place unless you can identify its owner and no longer need it. Start a new session and check `@security` and `/security`.

To uninstall, run `npm run deploy:uninstall` from a development checkout, or remove only Security's skills entries, Security command files whose ownership can be verified, and `~/.config/opencode/geldmacher-security`. Preserve all unrelated entries and commands and leave `opencode.jsonc` in place.

## Verify the installed layout

After copying, verify that the manifest sits directly below the destination, that its `name` is `geldmacher-security`, and that its `version` matches the selected release. For OpenCode, also verify that the `skills` entry points at this package's `skills/` directory and that each packaged Security command is present under `~/.config/opencode/commands/`. The archive checksum proves downloaded bytes; it does not prove that Grok Build reloaded, the Codex Marketplace accepted the entry, a new Codex task loaded the package, or a new OpenCode session loaded the skills. Confirm those host-specific activation steps separately.
