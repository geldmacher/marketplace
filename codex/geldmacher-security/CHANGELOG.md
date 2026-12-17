# Changelog

All notable changes to this project are documented in this file.

## Unreleased

## 0.10.1

- Refresh the vendored Cloudflare security-audit skill from commit `8304034` to `0f8d276`. The update accepts six-phase hunter (`units`) and coverage critic (`missing_units`) replies in `delegate/run-agents.cjs` and `diff-review/gate.cjs`, rejects replies from agent processes that exit nonzero or are killed, reports `deps.json` dependency-check errors as gaps in `unit-review/final-report.cjs`, extracts ZIP dependency sources on Windows without `unzip`, handles `dev 0n` and missing file IDs in `safe-open.cjs` and `target-files.cjs`, and lets `unit-review/plan-units.cjs` review large data files named explicitly with `--scope`. Upstream GitHub Copilot CLI harness entries remain unmodified in the vendored files; this plugin does not add GitHub Copilot CLI as a supported host.

## 0.10.0

- Require a terminal confirmation before a unit-review dependency check or agent-process launch. The plugin wrapper rejects `--yes` and a non-interactive shell. A decline writes `coverage-gap.json` and the audit continues.
- Refresh the vendored Cloudflare security-audit skill to commit `8304034`. The snapshot includes the unit review, the diff review, and the later hardening for git commands, symlink opens, dependency fetches, private registries, and validators. The sparse-checkout test fixture is copied beside the skill so those tests can find it. A full audit follows the unit review by default. The six-phase method remains when you ask for a coverage ledger, sandboxed reproduction, or that method by name. Oh My Pi reviewer files are not included.

## 0.9.0

- Shorten the shared Security Guard and cap its text at 1,800 UTF-8 bytes. The new shell, environment file and credential checks run only on synthetic test cases.
- Add `--prepare` and `--final` to check review and audit summaries against their validated inputs and a fresh run ID. Audits require complete metadata and evidence of reviewed paths in the coverage ledger. The single-file validator remains available.

## 0.8.2

- Require repository write access before publishing a GitHub release. Declared push, maintain, or admin permission is enough. App installation tokens report those flags as false, so the check confirms write access with a dry-run receive-pack that creates no branch. A token that cannot write stops before a tag or release is created.
- Record the Path A marketplace catalog synchronization boundary in the release procedure and release documentation, and add a contract test verifying that `.github/workflows/notify-marketplace.yml` dispatches `sync-marketplace.yml` with `permission-actions: write` and never grants `contents: write` on `geldmacher/marketplace`.

## 0.8.1

### Upgrading from older installs

The Marketplace is the default source for Grok Build, Codex, and OpenCode. Older local copies and release installs are not removed automatically.

- Grok Build: Check Customize and keep only the Marketplace copy active. Remove `~/.cursor/plugins/local/geldmacher-security` when that older copy is still present. If only `.geldmacher-security.release` is left in `~/.cursor/plugins/local`, delete that folder before you use the release installer, because otherwise the installer stops with "interrupted state".
- Codex: Run `codex plugin list`. If the same plugin also shows up as a personal entry, remove that entry. Optionally delete the old `~/.codex/plugins/geldmacher-security` folder.
- OpenCode: Run `opencode plugin update 'github:geldmacher/marketplace#main::path:opencode/geldmacher-security'`, then `opencode plugin list`. In `opencode.json`, `skills` should not list any `~/.config/opencode/geldmacher-security/skills` path. Remove the old `~/.config/opencode/commands/install-new-release-from-repo.md`.
- Start a fresh session and check the source and version.

## 0.8.0

- Bind GitHub release installs to the previewed archive and require a Grok Build source check before applying. Preview rejects unsupported provenance without running the downloaded installer.
- Restore the verified GitHub release install, update, and rollback skill alongside the preferred Geldmacher Marketplace. The previous installer script path continues to work.

## 0.7.0

### Added

- Load the packaged Security Guard in new Codex tasks after native hook approval and in OpenCode 2.1.2 through the Marketplace server plugin. Neither integration edits global instruction files.

### Changed

- Preserve Security Guard context when resuming Codex tasks without inserting a second copy. Start a new task after updating or removing the plugin to use its current state.

## 0.6.2

### Fixed

- Clarify that references to the original `SKILL.md` point to `audit-guide.md` in the Codex and Grok Build packages.

## 0.6.1

### Fixed

- Show short Security skill names in Codex and list each skill once in the Grok Build slash menu. Ship the Cloudflare audit guide as a reference in both packages.

## 0.6.0

### Changed

- Use the central Geldmacher Marketplace for installation and updates. Standardize the verified release ZIP instructions and keep developer deployments separate.

### Removed

- Remove the standalone marketplace and the previous release installer entry points.

## 0.5.0

- Use `/security-install-release` in Grok Build and `$geldmacher-security:security-install-release` in Codex. Older installers can continue to use the previous script address.
- Document Marketplace installation for Grok Build and Codex alongside verified release installation, and notify the Geldmacher Marketplace after a stable release is published.

## 0.4.0

### Added

- Add a Grok Build marketplace manifest so Security can be installed into a Grok Build account through Customize → Add → From GitHub Repository.

## 0.3.0

- Report harvest-now-decrypt-later and long-lived signature migration as transition exposure, separate from confirmed findings. The criteria are in the security skill's post-quantum reference and apply only when the change or audit scope contains key establishment, stored ciphertext, a public-key signature, or a security-sensitive hash.

## 0.2.1

- Name the desktop host Grok Build (formerly Cursor) in user-facing docs, manifest keywords, and reload hints. Install paths, the `cursor` host key, `.cursor-plugin/plugin.json`, and the `cursor` release archive stay unchanged.
- Explain how to verify the local Grok Build plugin when a Marketplace copy with the same name is also installed.

## 0.2.0

- Use `/security-install-release` or `@security-install-release` to update in OpenCode. Give commands an ownership marker and preserve unrelated files during deploy and uninstall.
- Describe shared OpenCode configuration without naming other plugins.

## 0.1.0 - 2026-11-05

### Fixed

- Reject duplicate reachability statements and run report validation when the script is invoked through a symlink.
- Derive review and audit summaries from the validated final findings.

### Added

- Initial Security plugin for Cursor, Codex, and OpenCode 2.1.2.
- An always-on guard that stays silent unless the change touches a security-sensitive surface, plus optional Codex and OpenCode setup that previews a patch before editing global instructions.
- The `security` skill with quick, review, and audit intensities. Audit follows the vendored Cloudflare six-phase method and keeps a finding confirmed only after an adversarial pass.
- Report validation that checks `findings.json` against the vendored schema and the abuse-path / reachability standard.
