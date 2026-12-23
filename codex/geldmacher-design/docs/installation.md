# Install and update Design

## Marketplace installation

Use the [Geldmacher Marketplace](https://github.com/geldmacher/marketplace) by default. Check for an existing `geldmacher-design` installation before enabling a new source. If a host cannot confirm which copy is active, pause and check with the user. A failed refresh never authorizes a second installation.

- **Codex** — Register the catalog once with `codex plugin marketplace add geldmacher/marketplace --sparse .agents/plugins --sparse codex`. Install with `codex plugin add geldmacher-design@geldmacher-marketplace`. Update an existing source with `codex plugin marketplace upgrade geldmacher-marketplace`. Inspect `codex plugin list --json`.
- **Grok Build** — With GitHub connected, open **Customize → Marketplace → Add Marketplace → Import from GitHub**, enter `https://github.com/geldmacher/marketplace` and select `geldmacher-design`. Refresh the source for updates and check Customize.
- **OpenCode** — Run `opencode plugin add 'github:geldmacher/marketplace#main::path:opencode/geldmacher-design'`. Use `opencode plugin update 'github:geldmacher/marketplace#main::path:opencode/geldmacher-design'` for updates. Check `opencode plugin list`.

Start a fresh session and confirm the selected source, version and `design` skill. Keep using native updates for this source.

## Upgrading from older installs

Existing Marketplace installations use the native update above. For a direct installation made with a previous installer, perform a **one-time clean reinstall**. Older installers, earlier receipts, and downgrades are unsupported. Stop if ownership is unclear, the host still lists a competing source, or only part of an installation remains. Inspect both paths in the diagnostic before proceeding.

1. Identify the active version and source. Save your changes outside the plugin load path. Keep unrelated entries, settings and hook trust.
2. Remove only this plugin's registration for the relevant host.
   - **Codex** — Inspect `codex plugin list --json`. Use `codex plugin remove <exact-id>` with the listed ID. Remove just the matching local source from `~/.agents/plugins/marketplace.json`. Leave host caches alone. The local folder is `~/.codex/plugins/geldmacher-design`.
   - **Grok Build** — Disable the local import in Customize. The local folder is `~/.cursor/plugins/local/geldmacher-design`.
   - **OpenCode** — Unregister only `~/.config/opencode/geldmacher-design/skills` in `opencode.json` and remove only commands you verified belong to this plugin. Keep JSONC and other commands intact. The local folder is `~/.config/opencode/geldmacher-design`.
3. Move that plugin folder and its sibling `.geldmacher-design.release` outside the load path. Inspect any missing or unexpected files before continuing. Confirm the old source is inactive.
4. Install once from the Marketplace or use the current trusted checkout below. Start a fresh session and confirm a single active source, version and skill.

When switching from the Marketplace to direct releases, first remove this plugin's registration in Codex or OpenCode, or disable its Marketplace copy in Grok Build Customize. Merely disabling a Codex entry leaves it registered.

## Before you start

Use the package key `cursor` for Grok Build (formerly Cursor) desktop, `codex` for Codex, and `opencode` for OpenCode 2.1.2. Design requires Node.js 22 or newer.

### First-run engine download and local cache

Plugin packages do not bundle all five cross-platform Impeccable binaries. On the first Impeccable engine invocation for a pinned version, Design requires HTTPS access to `github.com` (and its release asset CDN) to download only the active OS/architecture binary from the exact pinned GitHub release, verify its vendored SHA-256 checksum and byte size, and install it atomically outside the plugin directory:

- Linux / POSIX: `$XDG_CACHE_HOME/geldmacher-design/impeccable-engine` (default `~/.cache/geldmacher-design/impeccable-engine`)
- macOS: `~/Library/Caches/geldmacher-design/impeccable-engine` (or `$XDG_CACHE_HOME/geldmacher-design/impeccable-engine` when `XDG_CACHE_HOME` is set)
- Windows: `%LOCALAPPDATA%\geldmacher-design\Cache\impeccable-engine` (fallback `%USERPROFILE%\AppData\Local\geldmacher-design\Cache\impeccable-engine`)
- Custom cache directory: set `GELDMACHER_DESIGN_ENGINE_CACHE_DIR` to a writable absolute path (still strictly verified against the vendored SHA-256 pin).

Subsequent runs for that pinned engine version execute from the local cache offline. When optional project hooks run against an empty cache, the hook allows the edit immediately and downloads the verified binary in the background so a slow first download never blocks or restarts on every edit. If a background download fails, the next edit is still allowed, reports the reason, and starts another attempt.

## Install or update with the release skill

Choose `design-install-release` in your host and ask it to install, update, or preview the stable Design release. The skill uses this plugin's verified GitHub release ZIP for one host. It works from an installed package or its source checkout, and it can run without a Marketplace installation.

From a trusted current source checkout, use Node.js 22 or later and run these steps with the intended host (`cursor`, `codex`, or `opencode`). Set `release_dir` to a new directory before downloading. No plugin or development dependencies need to be installed first. Preview and apply use the same verified files.

```sh
npm run install:release -- --host cursor --download-dir "$release_dir"
npm run install:release -- --host cursor --release-dir "$release_dir" --dry-run
# After checking Customize, set archive_sha256 to the hash shown by the preview.
npm run install:release -- --host cursor --release-dir "$release_dir" --archive-sha256 "$archive_sha256" --confirm-local-source
```

Add `--confirm-local-source` only when the preview requires it. Disable competing copies in Grok Build Customize. If the Codex CLI is unavailable, confirm in Plugins Directory that the competing registration has been removed. For OpenCode and Codex with the CLI, omit that flag. If the files change, preview them again.

The installer requires a complete schema 3 release. It verifies the archive, checksums, provenance and release notes. Updates require an intact installation and matching evidence. After a failed write, inspect the reported paths and retry the current release. If verification fails, follow the clean reinstall steps above.

If OpenCode cannot write or remove a command, restore write access and preview again. An interrupted update can leave `.geldmacher-design.pending-commands.json` beside the plugin. It lists command names only. If the preview reports incomplete registration, compare each listed file with the previous package. Save edits and move only confirmed old plugin commands outside the commands directory. Stop if ownership is unclear. Leave the pending file in place, preview again and apply the current version. Successful registration clears the file.

## Finish installation

The following paths describe the direct installer. Confirm the manifest version and source, then verify `design` and `design-install-release` in a fresh session. A successful write alone cannot confirm activation.

## Grok Build

The release installer uses `~/.cursor/plugins/local/geldmacher-design` and `.cursor-plugin/plugin.json`. Allow local imports and check Customize. Reload Grok Build with **Developer: Reload Window** and verify `/design` in a new task. Check hook trust after updates.

On macOS, the desktop app can be at `/Applications/Grok Build.app`, `~/Applications/Grok Build.app`, `/Applications/Cursor.app`, or `~/Applications/Cursor.app`. Grok Build resolves files in the loaded package using `${CURSOR_PLUGIN_ROOT}`.

On macOS or Linux, `cursor --version` also confirms the desktop command is available. The `grok` terminal UI uses a different plugin format. The desktop package uses the `preToolUse` hook when trusted by the host.

## Codex

The installer registers `~/.codex/plugins/geldmacher-design` in the personal catalog. Check the installed source and version with `codex plugin list --json`. If a refresh is pending, fully restart the desktop app and install or refresh the personal entry in Plugins Directory. Check that the cached copy matches the selected release and start a new task to verify `$design`. Leave unrelated settings and the cache intact.

## OpenCode

The installer registers `~/.config/opencode/geldmacher-design/skills` and this plugin's commands under `~/.config/opencode/commands/`. Inspect `opencode.json` and `opencode.jsonc` for conflicting registrations. Leave `opencode.jsonc` and unrelated entries untouched. Check command ownership before any removal. Start a new session and verify `/design` and `@design`.

## Verify the download

For an optional independent check before preview, use the matching host and tag. The installer still verifies the release.

```sh
archive="geldmacher-design-cursor-v0.36.1.zip"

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

The portable Agent Plugins package ships Motion's local skill guidance without an MCP configuration. Its client controls skill invocation and may independently supply compatible search and resource-reading tools. See [Motion usage examples](https://github.com/geldmacher/design/blob/v0.36.1/docs/usage.md#animate-with-motion) and [maintenance and free capability boundaries](https://github.com/geldmacher/design/blob/v0.36.1/docs/motion-maintenance.md).
