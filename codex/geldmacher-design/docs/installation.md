# Install and update Design

Install Design from a **published GitHub Release**. Choose manual installation or ask your own agent to install it; both paths support later updates.

| How you want to proceed | Install | Update |
| --- | --- | --- |
| Manually, on macOS, Linux, or Windows | [Download and verify the release ZIP](#install-from-a-github-release) | [Replace it with a verified release](#update-manually) |
| Through your agent, on macOS or Linux | [Copy the installation prompt](#ask-your-agent-to-install) | [Use the update skill or prompt](#update-through-your-agent) |

Design requires **Node.js 22+**. Installation makes the plugin available to your editor; automatic UI checks remain off until you explicitly enable them in a project.

Grok Build Desktop is the editor formerly called Cursor. The desktop package still uses the `cursor` host key, `.cursor-plugin/plugin.json`, `~/.cursor/plugins/local/`, `${CURSOR_PLUGIN_ROOT}`, and the `cursor` command. Hooks still use `preToolUse`. Fresh macOS installs use `Grok Build.app`. Installs updated from Cursor remain `Cursor.app`. The `grok` terminal UI uses its own plugin location.

Motion's local guidance is included. For online documentation and free examples, follow the [Motion host setup](#bundled-free-motion-documentation) after installation.

## Ask your agent to install

Copy this prompt into your Grok Build Desktop, Codex, or OpenCode agent:

```text
Install the latest stable GitHub Release of geldmacher/design for this editor.
If this session is in the grok terminal UI, ask me to choose a supported editor.
Read https://github.com/geldmacher/design/blob/main/docs/installation.md and check
the release installer prerequisites. Use an existing Design source checkout or
clone https://github.com/geldmacher/design.git into a normal source directory,
outside the plugin installation directories. Open that checkout and invoke
/install-new-release-from-repo for Grok Build Desktop, $install-new-release-from-repo
for Codex, or npm run install:release -- --opencode-only for OpenCode 2.1.2,
targeting only this editor. If the skill cannot be discovered, run the
matching release installer command from the guide. Report the release, installed
version, verification result, and remaining activation steps.
```

The [release installer workflow](#release-installer-for-agent-assisted-installation) below contains the prerequisites and exact commands. Its skill is available only in the source checkout, not in the installed plugin. If the destination is not clear from your agent's editor, name Grok Build Desktop, Codex, or OpenCode in the prompt. To inspect without installing, request a **preview**.

## Update an existing installation

### Update manually

1. Download the ZIP for your editor, `SHA256SUMS`, and `provenance.json` from the [latest stable release](https://github.com/geldmacher/design/releases/latest).
2. Follow the [verification steps](#2-verify-the-downloads), just as for the first installation.
3. Replace the installed directory with the complete verified package; never merge files from different releases. Do not keep a copy of the previous directory.
4. Follow the [Grok Build](#3a-install-the-grok-build-archive), [Codex](#3b-install-the-codex-archive), or [OpenCode](#3c-install-the-opencode-archive) activation steps again, including Codex Marketplace/cache refresh when applicable.

To roll back, install an older GitHub release: download and verify that release, then repeat the same replacement and activation steps. `npm run install:release` installs the latest stable release and does not select an older tag.

### Update through your agent

The existing **install-new-release-from-repo** skill handles updates as well as first installation. Open the Design source checkout and invoke:

| Editor | Update to the latest stable release | Preview only |
| --- | --- | --- |
| Grok Build Desktop | `/install-new-release-from-repo` | `/install-new-release-from-repo preview` |
| Codex | `$install-new-release-from-repo` | `$install-new-release-from-repo preview` |
| OpenCode | `npm run install:release -- --opencode-only` from the source checkout | add `--dry-run` |

Or copy this prompt into your agent:

```text
Update Design to the latest stable GitHub Release for this editor.
If this session is in the grok terminal UI, ask me to choose a supported editor.
Read https://github.com/geldmacher/design/blob/main/docs/installation.md. Use the
existing Design source checkout or prepare one as described there, then invoke
/install-new-release-from-repo for Grok Build Desktop, $install-new-release-from-repo
for Codex, or npm run install:release -- --opencode-only for OpenCode. If the skill
cannot be discovered, use the matching release installer command. Report whether
anything changed, the installed version, verification result, and any remaining
activation steps.
```

Each invocation resolves the latest stable release. If installed content already matches, the installer verifies it and makes no changes. Otherwise, reload Grok Build, start a new Codex task, or start a new OpenCode session after the update and review changed hook permissions where that host has a hook adapter. The installer handles Codex cache verification. You can also rerun the [terminal install command](#3-install-for-one-editor) yourself.

## Install from a GitHub Release

Use this manual path on macOS, Linux, or Windows. You need Node.js 22+ and Grok Build (formerly Cursor), Codex, or OpenCode 2.1.2. A source checkout, Git, and npm are not needed for the ZIP path. Download the matching package, verify its files, then install it for your editor.

### 1. Download the package and verification files

Each Design GitHub Release contains separate packages for Grok Build, Codex, and OpenCode. From the [latest GitHub Release](https://github.com/geldmacher/design/releases/latest), download the ZIP for your editor, `SHA256SUMS`, and `provenance.json` into the same directory. For an older version, use that version's release page and matching verification files. Releases that predate OpenCode use provenance schema 1 and list only the `cursor` and `codex` targets. Current releases use schema 2 and add `opencode` without changing the `cursor` or `codex` target records. The `cursor` archive is the Grok Build desktop package.

`SHA256SUMS` lists the expected file hashes, which let you check that your downloads match the release. `provenance.json` records which source commit and build produced them. Verify both the ZIP and `provenance.json` before installation.

Release assets use these names:

- `geldmacher-design-cursor-v<version>.zip`
- `geldmacher-design-codex-v<version>.zip`
- `geldmacher-design-opencode-v<version>.zip`
- `RELEASE_NOTES.md`
- `SHA256SUMS`
- `provenance.json`

### 2. Verify the downloads

Run the following from the download directory. On macOS or Linux, replace the example version and editor in the archive name as needed:

```sh
archive="geldmacher-design-cursor-v0.29.5.zip"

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
$archive = "geldmacher-design-cursor-v0.29.5.zip"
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

### 3a. Install the Grok Build archive

The release asset is still named `geldmacher-design-cursor-v<version>.zip`. Install the complete extracted directory at:

- macOS/Linux: `~/.cursor/plugins/local/geldmacher-design`
- Windows: `%USERPROFILE%\.cursor\plugins\local\geldmacher-design`

For an update, replace the directory with the complete verified package instead of merging versions. Do not keep a copy of the previous directory. Reload Grok Build, verify the installed manifest version, and review Hook Trust. To roll back, install an older verified GitHub release, reload Grok Build, and repeat the same version and trust checks.

### 3b. Install the Codex archive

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

### 3c. Install the OpenCode archive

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

## Release installer for agent-assisted installation

On macOS or Linux, the agent uses this workflow to install or update from the latest stable release. You can also run these terminal commands yourself. The checkout supplies the installer and skill; it is not the plugin version being installed.

### 1. Check the prerequisites

| Requirement | What you need |
| --- | --- |
| Operating system | macOS or Linux. Use a release ZIP or supported Marketplace flow on Windows. |
| Tools | Git, Node.js 22 or newer, and npm. |
| Grok Build installation | On macOS, any of `/Applications/Grok Build.app`, `/Applications/Cursor.app`, `~/Applications/Grok Build.app`, or `~/Applications/Cursor.app`. On macOS or Linux, `cursor --version` also qualifies, including the Linux `cursor` package. The `grok` terminal UI does not qualify. |
| Codex installation | The Codex CLI with `plugin add --json` and `plugin list --json` support. |
| Network access | GitHub and the npm registry. No GitHub CLI or GitHub token is needed for this public repository. |

You only need the editor you are installing into. Check the common tools in a terminal:

```sh
git --version
node --version
npm --version
```

### 2. Get the installer

Clone the repository into a normal source directory:

```sh
git clone https://github.com/geldmacher/design.git ~/src/geldmacher-design
cd ~/src/geldmacher-design
```

Keep this checkout outside `~/.cursor/plugins/local` and `~/.codex/plugins`: the installer replaces managed plugin copies in those locations. If you already have a checkout, use it and protect any local work before updating its source.

### 3. Install for one editor

Run the matching command from the repository root. You do not need to run `npm install` first.

**Grok Build Desktop:**

```sh
npm run install:release -- --cursor-only
```

**Codex:**

```sh
npm run install:release -- --codex-only
```

**OpenCode 2.1.2:**

```sh
npm run install:release -- --opencode-only
```

To inspect the planned installation first, add `--dry-run`. For example:

```sh
npm run install:release -- --codex-only --dry-run
```

A preview still downloads and builds the release in temporary storage. It reads installed state but changes no installed plugin files, Marketplace entries, or Codex cache.

**Use the installation and update skill:** open this source checkout as a project in Grok Build Desktop or Codex and use the matching command below. These are assistant requests, not terminal commands.

| Editor | Install or update | Preview only |
| --- | --- | --- |
| Grok Build Desktop | `/install-new-release-from-repo` | `/install-new-release-from-repo preview` |
| Codex | `$install-new-release-from-repo` | `$install-new-release-from-repo preview` |
| OpenCode | `npm run install:release -- --opencode-only` from the source checkout | add `--dry-run` |

This skill exists only in the source checkout, not in installed packages. It uses the current editor as the destination unless you explicitly name the other one. If a new Codex task cannot discover it, use the terminal command above.

### 4. Open a fresh task and try Design

After installation:

1. Reload Grok Build, start a new Codex task, or start a new OpenCode session in your website or web-app project.
2. Review any changed hook permissions before granting trust.
3. Ask for `/design status` in Grok Build or OpenCode, or `$design status` in Codex, to inspect the version and project configuration. OpenCode also accepts `@design status`.
4. Try a request such as `$design critique the checkout page` (use `/design` in Grok Build and OpenCode).

The installer reports the release, installed paths, versions, and verification result. Successful installation and cache verification do not establish that the editor has loaded the new plugin; that is why the fresh-task step matters. Status describes configuration, not proof that automatic checks have run.

## Troubleshooting

| Problem | Next step |
| --- | --- |
| Node.js is too old or a tool is missing | Install the required version or make it available on your terminal's `PATH`, then rerun the command. |
| The repository install skill is missing | Open the source checkout, not your application project. Start a new Codex task or use the terminal command. |
| Download or build fails | Check GitHub/npm access and read the retained error report before retrying. See [failure recovery](#recover-from-a-failed-installation). |
| Installation succeeded, but Design is missing or appears outdated | Reload Grok Build or start a new Codex task. For a manual Codex install, also refresh or reinstall its Marketplace entry and check the cached manifest version. |
| Automatic checks do not run | They are off by default. In your application project, request `/design checks` in Grok Build or `$design checks` in Codex, review its preview, and confirm if you want to enable them. |

## What the release installer does

This section explains the installer's verification and recovery details. It is useful when inspecting an installation report or investigating a failure.

The helper selects GitHub's latest published stable release, checks its `vMAJOR.MINOR.PATCH` tag and manifest versions, and prepares that exact commit in a temporary checkout. It runs `npm ci` and the release's `deploy:prepare` checks there. Preparation must leave that checkout clean. Your open repository's branches, staged changes, and other local work are preserved.

A normal invocation authorizes installation into the selected editor without a second confirmation, subject to the editor's sandbox permissions. Within one invocation, preview and apply use the same verified commit and built files. A later invocation resolves the latest release again.

| Editor | Installed source location |
| --- | --- |
| Grok Build | `~/.cursor/plugins/local/geldmacher-design` |
| Codex | `~/.codex/plugins/geldmacher-design`, registered through this plugin's entry in the `personal` Marketplace |
| OpenCode | `~/.config/opencode/geldmacher-design`, merged into the shared `skills` array and command directory |

The local installer replaces the selected plugin directory and verifies the Codex cache when Codex is selected. It does not copy the previous directory or shared OpenCode files to disk. If replacement has started and the run fails, it stops and reports the changes. Recover by installing an older GitHub release. Local versions have a `+local.<host>.<digest>` suffix identifying the editor and a hash of the packaged content. They are built from released source and need not be byte-identical to the published ZIP.

The final report includes the release URL, tag, commit, destinations, local versions, content hashes, and verification result. Successful temporary workspaces are removed: the source path in a deployment receipt records where preparation happened, while the commit and hashes identify its content. The helper does not restart the editor, grant trust, enable project checks, or publish anything.

### Recover from a failed installation

Missing prerequisites, release lookup failures, version mismatches, build failures, and deployment errors stop the run. Once preparation has started, the error points to retained temporary evidence, including `installation.json` and the source checkout.

Before retrying:

1. Read the recorded phase and original error.
2. Check whether installation had started and which paths changed. The retained directory is an installation record, including `installation.json`, not a copy of the previous plugin.
3. Resolve the reported cause. If the plugin directory was replaced, recover by installing an older GitHub release, or the same release again, before another attempt.
4. Rerun explicitly when recovery is complete.

A verification failure after installation can leave the new version installed. The helper preserves failure evidence and does not retry automatically.

## Install from the Git or Marketplace source

This is an alternative for teams that already manage GitHub Marketplace sources. For release-based installation, select a published version tag or its exact commit. A branch follows repository changes and can include unreleased work.

The repository contains a Grok Build Marketplace manifest at `.cursor-plugin/marketplace.json` and a Codex catalog at `.agents/plugins/marketplace.json`. Both point to this repository's plugin root; generated `.build` directories are never an import source.

### Grok Build

For Grok Build, add `https://github.com/geldmacher/design` as a team or personal Marketplace source using Grok Build's repository-import flow, then select **geldmacher-design**. Reload Grok Build after installation or update, inspect the installed manifest version, and review Hook Trust before enabling the plugin's hook.

### Codex

For Codex, import `https://github.com/geldmacher/design` as a GitHub Marketplace source, leave the plugin path at the repository root (`./`), and select a branch, tag, or commit according to the update policy you want. The catalog is named **Geldmacher Design**. Repository import, synchronization, catalog policy, installation, and enablement remain distinct states; follow the [official OpenAI Plugin Management guide](https://learn.chatgpt.com/docs/enterprise/plugin-management). After an import or synchronization, verify the selected source revision and cached manifest, review trust, and start a new Codex task.

### Update or roll back a Git source

Pinning a version tag or commit makes rollback explicit: select the earlier Git ref, synchronize the Marketplace again, verify the refreshed cache, and start a new task. Selecting `main` follows future repository updates and is less suitable for controlled rollback.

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

`/design status` in Grok Build or `$design status` in Codex reports the pinned Motion version and commit plus MCP configuration. `configuration: bundled` means the package declares the server; `availability: not-checked` is expected because status is offline. Neither installation nor status establishes a live connection. The host instructions above were checked against official Grok Build and OpenAI documentation on December 1, 2026; they are not a record of successful runtime checks in either host.

### If online Motion is unavailable

| Symptom | Next step |
| --- | --- |
| Motion skill or server is missing | Check the installed version, plugin enablement and fresh-task activation; refresh the Codex cache when applicable. |
| Server is disabled or tools are denied | Review the existing connection and tool permissions in the host. Managed workspace policy may require administrator action. |
| Connection fails or times out | Check whether the host can reach `https://mcp.motion.dev`; local guidance remains available. |
| Search works but resources cannot be read | Ask the assistant to report the missing resource reader. Search references are not a substitute for having read the resource. |
| An example requires a login, token or payment | Skip it and use accessible documentation or an original implementation. Do not switch to `/plus`. |
| Status says `availability: not-checked` | Run the explicit connection check above; status deliberately performs no network request. |

Motion continues with pinned local best practices when online tools are unavailable and reports the freshness limitation. Optional project hooks and the `checks` command do not enable this connection and are not required to use Motion.

### Application dependencies and the portable package

The MCP supplies reference material, not the animation runtime for your website. CSS-only animations may need no new package. Code using Motion APIs needs a compatible dependency in the application; Design inspects the existing stack and installed versions. Library installation, upgrades and `framer-motion` migrations require their own explicit request.

The portable Agent Plugins package ships Motion's local skill guidance without an MCP configuration. Its client controls skill invocation and may independently supply compatible search and resource-reading tools; this package does not configure them. See [Motion usage examples](https://github.com/geldmacher/design/blob/main/docs/usage.md#animate-with-motion) and [maintenance and free capability boundaries](https://github.com/geldmacher/design/blob/main/docs/motion-maintenance.md).
