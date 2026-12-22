# Install and update Security

## Marketplace installation

Install and update Security from the [Geldmacher Marketplace](https://github.com/geldmacher/marketplace). Select `geldmacher-security` and follow the instructions for your host. See the catalog for current OpenCode availability.

## Upgrading from older installs

The Marketplace is the default source for Grok Build, Codex, and OpenCode. Older local copies and release installs are not removed automatically. On Windows, `%USERPROFILE%` replaces `~` in these paths.

- Grok Build: Check Customize and keep only the Marketplace copy active. Remove `~/.cursor/plugins/local/geldmacher-security` when that older copy is still present. If only `.geldmacher-security.release` is left in `~/.cursor/plugins/local`, delete that folder before you use the release installer, because otherwise the installer stops with "interrupted state".
- Codex: Run `codex plugin list`. If the same plugin also shows up as a personal entry, remove that entry. Optionally delete the old `~/.codex/plugins/geldmacher-security` folder.
- OpenCode: Run `opencode plugin update 'github:geldmacher/marketplace#main::path:opencode/geldmacher-security'`, then `opencode plugin list`. In `opencode.json`, `skills` should not list any `~/.config/opencode/geldmacher-security/skills` path. Remove the old `~/.config/opencode/commands/install-new-release-from-repo.md`.
- Start a fresh session and check the source and version.

## Before you start

Use the package key `cursor` for Grok Build (formerly Cursor) desktop, `codex` for Codex, and `opencode` for OpenCode 2.1.2.


## Install or update with the release skill

Choose `security-install-release` in your host and ask it to install, update, or preview the stable Security release. The skill uses this plugin's verified GitHub release ZIP for one host. It works from an installed package or its source checkout, and it can run without a Marketplace installation.

From the source checkout, use Node.js 22 or later and run these steps with the intended host (`cursor`, `codex`, or `opencode`). Set `release_dir` to a new directory before downloading. Preview and apply use the same verified files.

```sh
npm run install:release -- --host cursor --download-dir "$release_dir"
npm run install:release -- --host cursor --release-dir "$release_dir" --dry-run
# After checking Customize, set archive_sha256 to the hash shown by the preview.
npm run install:release -- --host cursor --release-dir "$release_dir" --archive-sha256 "$archive_sha256" --confirm-local-source
```

Use `--confirm-local-source` only for Grok Build. Check Customize and disable an active Marketplace copy before applying. For Codex and OpenCode, use the same archive hash and omit that flag. If the files change, preview them again.

For rollback, download the verified assets for the chosen older release as described below, preview that directory, and use `--replace-existing` only after approving the replacement. If switching installation sources, disable the old copy before activating the new one. Check the version and source in a fresh session.

## Manual installation

1. Select the [latest stable release](https://github.com/geldmacher/security/releases/latest) and retain that tag throughout. Download `geldmacher-security-<host>-<tag>.zip`, `SHA256SUMS`, and `provenance.json` from that release.
2. Follow [verification](#verify-the-download) before extracting into a private temporary directory. Inspect the package structure as described below.
3. Use the instructions for your host to place the complete package, including hidden files. Complete [activation](#finish-installation) and confirm the installed version.

## Manual update

Repeat the download and verification for the new stable tag. Compare the complete package with the installed copy. If identical, keep the current files. Before replacing a locally modified or newer copy, review the difference and decide which version to keep. Replace the whole package when approved, preserve unrelated settings, and repeat activation. Use an earlier verified release for rollback.

## Finish installation

Reload Grok Build or start a fresh Codex task or OpenCode session. Confirm the installed version and invoke the plugin's main skill from the intended source.

## Technical installation reference

Each Security GitHub Release contains separate packages for Grok Build (`cursor`), Codex, and OpenCode. Download only the archive for the intended host plus `SHA256SUMS` and `provenance.json` from the [latest GitHub Release](https://github.com/geldmacher/security/releases/latest). You do not need the other host archives or `RELEASE_NOTES.md` to verify this selected download. Do not install an archive until both the selected archive and `provenance.json` match their entries in `SHA256SUMS`. Extra checksum lines for the other hosts are expected and are not a mismatch. The Grok Build desktop archive name stays `geldmacher-security-cursor-v<version>.zip`.

## Verify the download

On macOS or Linux, replace the example version and host when necessary, then verify exactly the two downloaded files that are covered by `SHA256SUMS`:

```sh
archive="geldmacher-security-cursor-v0.10.2.zip"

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
$archive = "geldmacher-security-cursor-v0.10.2.zip"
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

OpenCode 2.1.2 discovers skills from directories listed in the `skills` array of `opencode.json` or `opencode.jsonc`. Register this package's `skills/` directory with an absolute path. Relative paths in `skills` are resolved from the working directory, not from the config file, so do not use a relative entry. Leave `opencode.jsonc` unchanged. Preserve all existing keys and skill entries. Add the absolute `skills/` path only when that path is absent.

Skill ids are the directory names. Model auto-invocation stays enabled. `@security` loads the skill. `/security` runs the command that loads the same skill. The same pair works for every packaged skill, including `@security-audit` and `@security-guard-setup`. Commands live in the package and are installed to `~/.config/opencode/commands/<name>.md`. Stop if a destination file exists and its ownership cannot be verified. A skill name alone does not establish ownership.

The manifest's `opencodeCompatibility` value is `2.1.2`. Do not add `CLAUDE.md`, `opencode/slash`, or `opencode/autoinvoke: false`. Do not install this package into `~/.agents/skills` or `~/.claude/skills`.

For an update, replace the whole package directory. Keep the skills path. Replace only Security command files. Leave it in place unless you can identify its owner and no longer need it. Start a new session and check `@security` and `/security`.

To uninstall, run `npm run deploy:uninstall` from a development checkout, or remove only Security's skills entries, Security command files whose ownership can be verified, and `~/.config/opencode/geldmacher-security`. Preserve all unrelated entries and commands and leave `opencode.jsonc` in place.

## Verify the installed layout

After copying, verify that the manifest sits directly below the destination, that its `name` is `geldmacher-security`, and that its `version` matches the selected release. For OpenCode, also verify that the `skills` entry points at this package's `skills/` directory and that each packaged Security command is present under `~/.config/opencode/commands/`. The archive checksum proves downloaded bytes; it does not prove that Grok Build reloaded, the Codex Marketplace accepted the entry, a new Codex task loaded the package, or a new OpenCode session loaded the skills. Confirm those host-specific activation steps separately.

## Security guard

Grok Build applies the short rule automatically. Codex and OpenCode load it from the active plugin package, without editing global instructions.

- In Codex, the Guard uses a synchronous `SessionStart` hook. The hook needs Node.js on the host's PATH. Review and trust it in `/hooks` or **Settings → Hooks**, then start a fresh task. After updating, check for pending hook review and start a fresh task to load the new guard.
- In OpenCode, the native Marketplace server plugin injects the guard before the model request. Check the active package with `opencode plugin list` and start a fresh session after installing or updating it. Installing only skills and commands from the ZIP does not run the server plugin.

### Legacy global references

A previous setup may still have a marked reference in a global `AGENTS.md` or Codex `AGENTS.override.md`. This reference is independent of plugin activation and can break if its target is removed. For status or to preview removal, use `$geldmacher-security:security-guard-setup` in Codex or `@security-guard-setup` in OpenCode. Apply the removal only when you have reviewed and approved the diff.
