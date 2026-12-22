# Install and update Security

## Marketplace installation

Use the [Geldmacher Marketplace](https://github.com/geldmacher/marketplace) by default. Check for an existing `geldmacher-security` installation before enabling a new source. If a host cannot confirm which copy is active, pause and check with the user. A failed refresh never authorizes a second installation.

- **Codex** — Register the catalog once with `codex plugin marketplace add geldmacher/marketplace --sparse .agents/plugins --sparse codex`. Install with `codex plugin add geldmacher-security@geldmacher-marketplace`. Update an existing source with `codex plugin marketplace upgrade geldmacher-marketplace`. Inspect `codex plugin list --json`.
- **Grok Build** — With GitHub connected, open **Customize → Marketplace → Add Marketplace → Import from GitHub**, enter `https://github.com/geldmacher/marketplace` and select `geldmacher-security`. Refresh the source for updates and check Customize.
- **OpenCode** — Run `opencode plugin add 'github:geldmacher/marketplace#main::path:opencode/geldmacher-security'`. Use `opencode plugin update 'github:geldmacher/marketplace#main::path:opencode/geldmacher-security'` for updates. Check `opencode plugin list`.

Start a fresh session and confirm the selected source, version and `security` skill. Keep using native updates for this source.

## Upgrading from older installs

Existing Marketplace installations use the native update above. For a direct installation made with a previous installer, perform a **one-time clean reinstall**. Older installers, earlier receipts, and downgrades are unsupported. Stop if ownership is unclear, the host still lists a competing source, or only part of an installation remains. Inspect both paths in the diagnostic before proceeding.

1. Identify the active version and source. Save your changes outside the plugin load path. Keep unrelated entries, settings and hook trust.
2. Remove only this plugin's registration for the relevant host.
   - **Codex** — Inspect `codex plugin list --json`. Use `codex plugin remove <exact-id>` with the listed ID. Remove just the matching local source from `~/.agents/plugins/marketplace.json`. Leave host caches alone. The local folder is `~/.codex/plugins/geldmacher-security`.
   - **Grok Build** — Disable the local import in Customize. The local folder is `~/.cursor/plugins/local/geldmacher-security`.
   - **OpenCode** — Unregister only `~/.config/opencode/geldmacher-security/skills` in `opencode.json` and remove only commands you verified belong to this plugin. Keep JSONC and other commands intact. The local folder is `~/.config/opencode/geldmacher-security`.
3. Move that plugin folder and its sibling `.geldmacher-security.release` outside the load path. Inspect any missing or unexpected files before continuing. Confirm the old source is inactive.
4. Install once from the Marketplace or use the current trusted checkout below. Start a fresh session and confirm a single active source, version and skill.

When switching from the Marketplace to direct releases, first remove this plugin's registration in Codex or OpenCode, or disable its Marketplace copy in Grok Build Customize. Merely disabling a Codex entry leaves it registered.

## Before you start

Use the package key `cursor` for Grok Build (formerly Cursor) desktop, `codex` for Codex, and `opencode` for OpenCode 2.1.2.

## Install or update with the release skill

Choose `security-install-release` in your host and ask it to install, update, or preview the stable Security release. The skill uses this plugin's verified GitHub release ZIP for one host. It works from an installed package or its source checkout, and it can run without a Marketplace installation.

From a trusted current source checkout, use Node.js 22 or later and run these steps with the intended host (`cursor`, `codex`, or `opencode`). Set `release_dir` to a new directory before downloading. No plugin or development dependencies need to be installed first. Preview and apply use the same verified files.

```sh
npm run install:release -- --host cursor --download-dir "$release_dir"
npm run install:release -- --host cursor --release-dir "$release_dir" --dry-run
# After checking Customize, set archive_sha256 to the hash shown by the preview.
npm run install:release -- --host cursor --release-dir "$release_dir" --archive-sha256 "$archive_sha256" --confirm-local-source
```

Add `--confirm-local-source` only when the preview requires it. Disable competing copies in Grok Build Customize. If the Codex CLI is unavailable, confirm in Plugins Directory that the competing registration has been removed. For OpenCode and Codex with the CLI, omit that flag. If the files change, preview them again.

The installer requires a complete schema 3 release. It verifies the archive, checksums, provenance and release notes. Updates require an intact installation and matching evidence. After a failed write, inspect the reported paths and retry the current release. If verification fails, follow the clean reinstall steps above.

If OpenCode cannot write or remove a command, restore write access and preview again. An interrupted update can leave `.geldmacher-security.pending-commands.json` beside the plugin. It lists command names only. If the preview reports incomplete registration, compare each listed file with the previous package. Save edits and move only confirmed old plugin commands outside the commands directory. Stop if ownership is unclear. Leave the pending file in place, preview again and apply the current version. Successful registration clears the file.

## Finish installation

The following paths describe the direct installer. Confirm the manifest version and source, then verify `security` and `security-install-release` in a fresh session. A successful write alone cannot confirm activation.

## Grok Build

The release installer uses `~/.cursor/plugins/local/geldmacher-security` and `.cursor-plugin/plugin.json`. Allow local imports and check Customize. Reload Grok Build with **Developer: Reload Window** and verify `/security` in a new task. Check hook trust after updates.

Grok Build is the desktop app formerly named Cursor (renamed 2026-11-30). It still loads this package as a Cursor-format plugin. The release archive is `geldmacher-security-cursor-v<version>.zip`, and the installer host is `cursor`.

Keep the manifest at `.cursor-plugin/plugin.json` inside this package. Grok Build still reads project rules from `.cursor/rules/`, project skills from `.cursor/skills/`, and the plugin root from `${CURSOR_PLUGIN_ROOT}`. Hook event names are unchanged. Do not move this package to a `.grok-plugin` directory or `~/.grok/plugins`. Those paths belong to the Grok Build terminal UI, which this release does not target.

On macOS the current desktop app is `/Applications/Grok Build.app` or `~/Applications/Grok Build.app`. An older install can still be `/Applications/Cursor.app` or `~/Applications/Cursor.app`. Either app reads the path above. This installer does not look up or launch an app bundle.

## Codex

The installer registers `~/.codex/plugins/geldmacher-security` in the personal catalog. Check the installed source and version with `codex plugin list --json`. If a refresh is pending, fully restart the desktop app and install or refresh the personal entry in Plugins Directory. Check that the cached copy matches the selected release and start a new task to verify `$security`. Leave unrelated settings and the cache intact.

## OpenCode

The installer registers `~/.config/opencode/geldmacher-security/skills` and this plugin's commands under `~/.config/opencode/commands/`. Inspect `opencode.json` and `opencode.jsonc` for conflicting registrations. Leave `opencode.jsonc` and unrelated entries untouched. Check command ownership before any removal. Start a new session and verify `/security` and `@security`.

## Verify the download

For an optional independent check before preview, use the matching host and tag. The installer still verifies the release.

```sh
archive="geldmacher-security-cursor-v0.11.0.zip"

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
verify_release_file "RELEASE_NOTES.md" || exit 1
```

## Security guard

Grok Build applies the short rule automatically. Codex and OpenCode load it from the active plugin package, without editing global instructions.

- In Codex, the Guard uses a synchronous `SessionStart` hook. The hook needs Node.js on the host's PATH. Review and trust it in `/hooks` or **Settings → Hooks**, then start a fresh task. After updating, check for pending hook review and start a fresh task to load the new guard.
- In OpenCode, the native Marketplace server plugin injects the guard before the model request. Check the active package with `opencode plugin list` and start a fresh session after installing or updating it. Installing only skills and commands from the ZIP does not run the server plugin.

### Legacy global references

A previous setup may still have a marked reference in a global `AGENTS.md` or Codex `AGENTS.override.md`. This reference is independent of plugin activation and can break if its target is removed. For status or to preview removal, use `$geldmacher-security:security-guard-setup` in Codex or `@security-guard-setup` in OpenCode. Apply the removal only when you have reviewed and approved the diff.
