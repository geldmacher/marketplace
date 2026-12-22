# Install and update Design

## Marketplace installation

Install and update Design from the [Geldmacher Marketplace](https://github.com/geldmacher/marketplace). Select `geldmacher-design` and follow the instructions for your host. See the catalog for current OpenCode availability.

## Before you start

Use the package key `cursor` for Grok Build (formerly Cursor) desktop, `codex` for Codex, and `opencode` for OpenCode 2.1.2. Design requires Node.js 22 or newer.

### First-run engine download and local cache

Plugin packages do not bundle all five cross-platform Impeccable binaries. On the first Impeccable engine invocation for a pinned version, Design requires HTTPS access to `github.com` (and its release asset CDN) to download only the active OS/architecture binary from the exact pinned GitHub release, verify its vendored SHA-256 checksum and byte size, and install it atomically outside the plugin directory:

- Linux / POSIX: `$XDG_CACHE_HOME/geldmacher-design/impeccable-engine` (default `~/.cache/geldmacher-design/impeccable-engine`)
- macOS: `~/Library/Caches/geldmacher-design/impeccable-engine` (or `$XDG_CACHE_HOME/geldmacher-design/impeccable-engine` when `XDG_CACHE_HOME` is set)
- Windows: `%LOCALAPPDATA%\geldmacher-design\Cache\impeccable-engine` (fallback `%USERPROFILE%\AppData\Local\geldmacher-design\Cache\impeccable-engine`)
- Custom cache directory: set `GELDMACHER_DESIGN_ENGINE_CACHE_DIR` to a writable absolute path (still strictly verified against the vendored SHA-256 pin).

Subsequent runs for that pinned engine version execute from the local cache offline. When optional project hooks run against an empty cache, the hook allows the edit immediately and downloads the verified binary in the background so a slow first download never blocks or restarts on every edit. If a background download fails, the next edit is still allowed, reports the reason, and starts another attempt.

## Upgrading from older installs

The Marketplace is the default source on Grok Build, Codex, and OpenCode. Older local copies and release installs are not removed automatically. On Windows, the paths below start at `%USERPROFILE%` instead of `~`.

- Grok Build: Check Customize and keep only the Marketplace copy active. Remove any copy under `~/.cursor/plugins/local/geldmacher-design`. If only `.geldmacher-design.release` is left there, delete that folder before you use the release installer, because otherwise the installer stops with "interrupted state".
- Codex: Run `codex plugin list`. If `geldmacher-design` also shows up as a personal entry, remove that entry. Optionally delete the old `~/.codex/plugins/geldmacher-design` folder.
- OpenCode: Run `opencode plugin update 'github:geldmacher/marketplace#main::path:opencode/geldmacher-design'`, then `opencode plugin list`. In `opencode.json` or `opencode.jsonc`, `skills` should not list `~/.config/opencode/geldmacher-design/skills`. Remove a leftover `~/.config/opencode/commands/install-new-release-from-repo.md` if it is present. The OpenCode release command for this plugin is `commands/design-install-release.md`.
- Start a fresh session and check the source and version.

The same evidence folder can remain beside the Codex and OpenCode packages: `~/.codex/plugins/.geldmacher-design.release` and `~/.config/opencode/.geldmacher-design.release`. Delete it in that case before you retry the release installer.

## Install or update with the release skill

Choose `design-install-release` in your host and ask it to install, update, or preview the stable Design release. The skill uses this plugin's verified GitHub release ZIP for one host. It works from an installed package or its source checkout, and it can run without a Marketplace installation.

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

1. Select the [latest stable release](https://github.com/geldmacher/design/releases/latest) and retain that tag throughout. Download `geldmacher-design-<host>-<tag>.zip`, `SHA256SUMS`, and `provenance.json` from that release.
2. Follow [verification](#verify-the-download) before extracting into a private temporary directory. Inspect the package structure as described below.
3. Use the instructions for your host to place the complete package, including hidden files. Complete [activation](#finish-installation) and confirm the installed version.

## Manual update

Repeat the download and verification for the new stable tag. Compare the complete package with the installed copy. If identical, keep the current files. Before replacing a locally modified or newer copy, review the difference and decide which version to keep. Replace the whole package when approved, preserve unrelated settings, and repeat activation. Use an earlier verified release for rollback.

## Finish installation

Reload Grok Build, review changed hook permissions before granting trust, and start a fresh task. In Codex or OpenCode, start a fresh task or session after completing the host steps. Confirm the installed version and invoke the Design skill from the intended source.

## Verify the download

Run the following from the download directory. On macOS or Linux, replace the example version and editor in the archive name as needed:

```sh
archive="geldmacher-design-cursor-v0.35.0.zip"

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

verify_release_file "$archive"
verify_release_file "provenance.json"
```

On Windows PowerShell:

```powershell
$archive = "geldmacher-design-cursor-v0.35.0.zip"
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

`provenance.json` binds the version, tag, repository commit, Git tree, release gate, target content hashes, archive hashes, file counts, release-notes hash, and canonical receipt. Confirm that the identity and selected archive match the intended release. A mismatch is a hard stop.

`SHA256SUMS` may list other host archives from the same release. The checks above require exactly one line for the selected archive and one line for `provenance.json`. Extra lines are not a failure. Schema 1 documents, whose targets are exactly `cursor` and `codex`, remain valid. Schema 2 documents use exactly the hosts `cursor`, `codex`, and `opencode`. Canonical JSON stores object keys alphabetically; the host list itself is cursor, then codex, then opencode. An installer looks up `targets.<selected host>` and does not reject extra target keys.

Each ZIP expands to exactly one top-level `geldmacher-design/` directory. The matching manifest must be directly below it:

- Grok Build: `geldmacher-design/.cursor-plugin/plugin.json`
- Codex: `geldmacher-design/.codex-plugin/plugin.json`
- OpenCode: `geldmacher-design/.opencode-plugin/plugin.json`

The directory also contains a compact `README.md` and this installation guide.

## Grok Build

On macOS, the desktop app can be at `/Applications/Grok Build.app`, `~/Applications/Grok Build.app`, `/Applications/Cursor.app`, or `~/Applications/Cursor.app`. Grok Build resolves files in the loaded package using `${CURSOR_PLUGIN_ROOT}`.

On macOS or Linux, `cursor --version` also confirms the desktop command is available. The `grok` terminal UI uses a different plugin format. The desktop package uses the `preToolUse` hook when trusted by the host.

The release asset is still named `geldmacher-design-cursor-v<version>.zip`. Install the complete extracted directory at:

- macOS/Linux: `~/.cursor/plugins/local/geldmacher-design`
- Windows: `%USERPROFILE%\.cursor\plugins\local\geldmacher-design`

For an update, replace the directory with the complete verified package instead of merging versions. Do not keep a copy of the previous directory. Reload Grok Build, verify the installed manifest version, and review Hook Trust. To roll back, install an older verified GitHub release, reload Grok Build, and repeat the same version and trust checks.

## Codex

Place the complete extracted directory at:

- macOS/Linux: `~/.codex/plugins/geldmacher-design`
- Windows: `%USERPROFILE%\.codex\plugins\geldmacher-design`

Reference that directory from an existing personal Marketplace entry without replacing unrelated catalog content. The relevant item is:

```json
{
  "name": "geldmacher-design",
  "source": {
    "source": "local",
    "path": "./.codex/plugins/geldmacher-design"
  },
  "policy": {
    "installation": "AVAILABLE",
    "authentication": "ON_INSTALL"
  },
  "category": "Developer Tools"
}
```

Source placement is not activation. Fully restart the desktop app when required, refresh or reinstall **geldmacher-design** from its Marketplace, verify the cached manifest version, review any trust request, and start a new Codex task. For an update or rollback, install the complete verified package for the selected release, including an older GitHub release when rolling back, and repeat every cache and new-task check. Never merge files from different releases.

## OpenCode

This package targets OpenCode 2.1.2 (`npm` package `@opencode/cli`) only. OpenCode 1.x (`opencode-ai`) is not supported. There is no `CLAUDE.md` and no install into `~/.claude` or `~/.agents`.

Place the complete extracted directory at:

- macOS/Linux: `~/.config/opencode/geldmacher-design`
- Windows: `%USERPROFILE%\.config\opencode\geldmacher-design`

OpenCode discovers the skills when that package's `skills/` directory is listed in the global `skills` array. It loads an explicit skill with `@design`, `@impeccable`, or `@motion`. The matching files in `~/.config/opencode/commands/` provide `/design`, `/impeccable`, and `/motion`. Design is autodiscovered. Impeccable and Motion stay explicit, matching Grok Build and Codex.

OpenCode configuration and commands are shared. Merge only this plugin's entries and preserve all unrelated settings, skill paths, and commands. Keep originals in memory and create no backups. Roll back by installing an older GitHub release.

Add only the Design skills path to an existing `skills` array. Preserve every other key and skill path. Add the Design path only if it is absent. Leave `opencode.jsonc` comments untouched. If `design.md`, `impeccable.md`, or `motion.md` already exists and is not a Design command, stop.

Deploy keeps the original shared text in memory. If a write of `opencode.json` or one of Design's command files fails in the same run, deploy rewrites that original text from memory. It does not copy those files, the command directory, or the previous plugin directory to disk. A second deploy that changes nothing does not write. The OpenCode package is replaced only after the new directory is staged and validated. A failure before that replacement leaves the previous package in place. A failure after it stops and reports. Recover by installing an older GitHub release.

`npm run deploy:local -- --opencode-only` performs that merge and command copy. `npm run deploy:uninstall` removes only Design's skills entries, its own command files, and its OpenCode package. If a Design registration is in `opencode.jsonc`, uninstall removes only that registration and preserves the comments and unrelated settings. Start a new OpenCode session after installation. This package does not install a hook adapter.

The ZIP checksum proves the downloaded bytes only. It does not prove Marketplace acceptance, cache currentness, a Grok Build reload, Hook Trust, OpenCode skill registration, or fresh-task activation.

## Troubleshooting

If a skill is missing or reports an old version, check the selected catalog and remove any competing active copy after identifying it. Start a fresh session and check the package version. If verification fails, keep the current release and download all verification files from the same GitHub tag.

## Bundled free Motion documentation

**Local Motion guidance works as soon as the plugin is loaded. Online search and free examples additionally need an enabled MCP connection and the host's search and resource-reading tools.** The native packages already declare one remote server, `motion`, at `https://mcp.motion.dev`. No Motion account, token, subscription or local MCP server process is required for this free scope. The supported online operations are `search-motion-docs` and reads of free documentation or anonymously readable examples. Skills served by that server stay outside this integration.

Use the bundled connection; there is no separate Motion AI Kit installation or `npx` setup step. The installer does not write a second project MCP configuration. Keep unrelated existing Motion installations; if duplicate tools appear, identify the provider belonging to Design before using them.

### Grok Build

1. Install or update the native Grok Build package, make sure **geldmacher-design** is enabled, and reload Grok Build.
2. Open **Customize** in the sidebar and inspect the Motion MCP server. If it is disabled, enable it. Disabled servers do not load or appear in chat. See [Grok Build plugin and MCP controls](https://docs.grok.com/build/agents-window/plugins).
3. Allow the requested documentation search and resource reads under your normal tool permission policy. Approval behavior depends on your Grok Build version and settings; see [Grok Build MCP permissions](https://docs.grok.com/build/agents-window/help/customization/mcp).
4. In a fresh agent task, run the connection check below with `/design motion`.

### Codex

1. Install or update the native Codex package and verify that **geldmacher-design** is installed and enabled. For local or Marketplace installations, verify the refreshed cached version as described above. Start a new task or CLI session so the bundled skills can load. See [OpenAI plugin installation and enablement](https://learn.chatgpt.com/docs/plugins).
2. Inspect the plugin's MCP connection and any connection prompt. The desktop host exposes server state under **Settings → MCP servers**; the Codex CLI's `/mcp` view shows active servers. If the connection is disabled, enable it through the available host controls. Follow the host's restart prompt after connection changes. See [OpenAI MCP configuration](https://learn.chatgpt.com/docs/extend/mcp?surface=cli).
3. Permit the requested search and resource reads under your existing approval policy, then run the connection check below with `$design motion`.

The package already supplies the server declaration; do not add a duplicate global or project server as a routine installation step. If the host does not expose the bundled connection, check plugin enablement, cache freshness and host support first. A Motion login or purchase prompt is not part of the free setup: skip gated resources and use the local fallback.

### Check the connection in a fresh task

Use this read-only request in Codex; replace `$design` with `/design` in Grok Build:

```text
$design motion Search the connected Motion server for React AnimatePresence
documentation and read a returned documentation resource. If an anonymously
readable exit-animation example is available, read that too. Report which
resources you actually read and any missing tools or access failures.
Do not edit files, install packages or change host configuration.
```

Successful online evidence includes an actual `search-motion-docs` call and a successful host resource read, such as a returned `motion://docs/...` resource. Example access needs its own successful `motion://examples/...` read. A search result or a resource URI alone does not establish that its contents were accessible. Tool names may carry a host-specific prefix.

`/design status` in Grok Build or `$design status` in Codex reports the pinned Motion version and commit plus MCP configuration. `configuration: bundled` means the package declares the server; `availability: not-checked` is expected because status does not probe the Motion MCP server. Neither installation nor status establishes a live connection. The host instructions above were checked against official Grok Build and OpenAI documentation on December 1, 2026; they are not a record of successful runtime checks in either host.

### If online Motion is unavailable

| Symptom | Next step |
| --- | --- |
| Motion skill or server is missing | Check the installed version, plugin enablement and fresh-task activation; refresh the Codex cache when applicable. |
| Server is disabled or tools are denied | Review the existing connection and tool permissions in the host. Managed workspace policy may require administrator action. |
| Connection fails or times out | Check whether the host can reach `https://mcp.motion.dev`; local guidance remains available. |
| Search works but resources cannot be read | Ask the assistant to report the missing resource reader. Search references are not a substitute for having read the resource. |
| An example requires a login, token or payment | Skip it and use accessible documentation or an original implementation. Do not switch to `/plus`. |
| Status says `availability: not-checked` | Run the explicit connection check above; status does not probe the Motion MCP server. |

Motion continues with pinned local best practices when online tools are unavailable and reports the freshness limitation. Optional project hooks and the `checks` command do not enable this connection and are not required to use Motion.

### Application dependencies and the portable package

The MCP supplies reference material, not the animation runtime for your website. CSS-only animations may need no new package. Code using Motion APIs needs a compatible dependency in the application; Design inspects the existing stack and installed versions. Library installation, upgrades and `framer-motion` migrations require their own explicit request.

The portable Agent Plugins package ships Motion's local skill guidance without an MCP configuration. Its client controls skill invocation and may independently supply compatible search and resource-reading tools; this package does not configure them. See [Motion usage examples](https://github.com/geldmacher/design/blob/main/docs/usage.md#animate-with-motion) and [maintenance and free capability boundaries](https://github.com/geldmacher/design/blob/main/docs/motion-maintenance.md).
