# /impeccable hooks

> Geldmacher Design integration: Grok Build (host key `cursor`) and Codex use plugin-registered host adapters. This command changes only `.impeccable/` config and never installs or edits a project-local hook manifest.

Manage the **design detector hook** for the current project.

The hook runs the design detector on direct edits to UI files (`.tsx`, `.jsx`, `.html`, `.vue`, `.svelte`, `.astro`, `.css`, `.scss`, `.sass`, `.less`, plus `.ts` and `.js` in projects with PRODUCT.md, DESIGN.md, or `.impeccable/`). Rules run in two tiers: per-edit scans flag immediate mechanical defects (broken images, overflow, contrast failures, gradient text, glow shadows, design-system drift), while broader taste and rhythm checks run once in a deduplicated `Stop` deep pass over touched UI files (silent when clean). Set `hook.perEditRules: "all"` in `.impeccable/config.json` to run every rule per edit. Geldmacher Design provides Grok Build (formerly Cursor) pre-write and Codex post-write/Stop adapters registered by the plugin. Grok Build (formerly Cursor) uses `preToolUse` to block bad proposed writes before they land and stays silent when it allows a clean write. Codex runs the Stop deep pass over touched UI files. Project-local Impeccable installations and hook manifests are conflicts to diagnose. Agent Plugins v1 has no native hook integration. Clean plain `.ts`/`.js` files stay silent unless an issue fires; clean UI files emit a short ack unless `hook.quiet: true`. Reflexes no scanner catches live in [craft-floor.md](craft-floor.md); unwired sessions receive `MANUAL_DETECTOR_REQUIRED` from `impeccable context` for one end-of-session detector run.

**Config and scope.** Shared settings live in `.impeccable/config.json` under `hook` (`enabled`, `quiet`, `auditLog`, `perEditRules`) and `detector` (`ignoreRules`, `ignoreFiles`, `ignoreValues`, `designSystem.enabled`, `extensions`). `.impeccable/config.local.json` overrides shared values. Hook administration never writes host manifests or records standalone installation consent. `hook.enabled` must be explicitly true; malformed configuration produces a visible diagnostic and skips enforcement. The plugin does not honor `IMPECCABLE_HOOK_DISABLED`. Add server template stacks under `detector.extensions` as `{ "ext": ".blade.php", "engine": "html" }` (`engine` defaults to `"html"` or accepts `"text"`; suffix matching supports double extensions like `.html.erb` and adds to built-ins). Manual `<IMPECCABLE_SKILL_ROOT>/scripts/impeccable detect` reads the same `detector` filters (`--no-config` bypasses them; `<IMPECCABLE_SKILL_ROOT>/scripts/impeccable ignores` edits them directly); `hook.enabled` affects automatic hooks only.

Design does not consult CLAUDE_CONFIG_DIR and does not write a user-scope Claude Code settings file. Hook activation changes canonical `.impeccable/` configuration for the registered Grok Build (formerly Cursor) and Codex adapters.

Status reports the plugin adapter's canonical configuration and any project-install conflicts. It does not read harness manifests, Claude account settings, or another agent's plugin directory, and it does not repair them.

Design does not record standalone hook consent. `impeccable context` does not write or repair host manifests, even when a previous install left `hook.consent` set to `accepted`. A missing Design adapter still produces `MANUAL_DETECTOR_REQUIRED`. Explicitly disabled hooks stay disabled.

## Routing

First argument is the action (default: `status`).

| Action | What it does |
|---|---|
| `status` | Print plugin hook configuration and project-install conflicts. It does not report harness manifest wiring. |
| `on` | Enable the already registered plugin adapter in canonical configuration; leave host manifests unchanged. |
| `off` | Set `hook.enabled: false` in `.impeccable/config.json`. |
| `ignore-rule <id>` | Append `<id>` to `detector.ignoreRules` (`overused-font` requires `--all-values`); project-wide suppression. |
| `ignore-file <glob>` | Append `<glob>` to `detector.ignoreFiles`; suppresses **every** rule for matching files. |
| `ignore-value <id> <value> [--shared] [--reason '...']` | Append a shared rule/value suppression to `.impeccable/config.json`. |
| `ignore-value <id> <value> --local [--reason '...']` | Append a private suppression to `.impeccable/config.local.json`. |
| `ignore-value <id> '*' --file <glob> [--file <glob>...]` | Disable one rule in matching files only (bare `'*'` without `--file` is refused). |
| `reset` | Remove hook settings, detector ignores, dedup cache and pending queue within `.impeccable/`; preserve other settings and every host manifest. |

## Flow

1. Resolve the action (default `status`) and run verbatim:

   ```bash
   <IMPECCABLE_SKILL_ROOT>/scripts/impeccable hooks <action> [args...]
   ```

2. On `off`, add one line: "Done. New edits will not trigger the design hook in this project until you run `/impeccable hooks on`."
3. On `on`, report that only `.impeccable/` changed and the registered Grok Build (formerly Cursor) or Codex adapter is enabled. Do not claim a host manifest was installed, and do not send the user to a standalone installer or another agent host.
4. On `ignore-value`, `ignore-file`, or `ignore-rule`, print the output (default is shared `.impeccable/config.json`; pass `--local` only when asked for a private exception).
5. On `status`, print the output without commentary unless asked a follow-up.

## Triage findings

The hook never writes ignore config; route every exception through `impeccable hooks`. Triage each finding into three outcomes:
- **Real design problem**: fix it; never add an ignore to skip a fix.
- **Confident false positive or sanctioned exception**: persist the narrowest ignore yourself and disclose it. Name concrete evidence in `--reason` as `'<who decided: evidence>'` (demo/fixture, bad-design docs, literal domain motion, or an actual user confirmation; write "user confirmed" only when they did).
- **Unsure**: leave it standing with a one-line reason. Ask the user only when you genuinely cannot decide.

Self-serve stops at `ignore-value`; ask the user before adding `ignore-file` or `ignore-rule`. Follow the narrowest-scope ladder:
1. **Value-specific** (`overused-font`, `bounce-easing`, or any line printing `ignore-value <rule> <value>`): run `impeccable hooks ignore-value` with `--reason` (never `ignore-rule overused-font` for one font).
2. **One rule in one file** (no value command, such as `side-tab`): inspect with `<IMPECCABLE_SKILL_ROOT>/scripts/impeccable detect <path>`, then run `impeccable hooks ignore-value <id> '*' --file '<path>' --reason '...'`.
3. **Whole file** (`ignore-file <path>`): only when the entire file is out of review scope (fixture, generated artifact, deliberate slop demo); it silences all current and future rules permanently.
4. **Whole rule** (`ignore-rule <id>`, or `ignore-rule overused-font --all-values`): only when the user asks to suppress that rule project-wide.
5. **Inline waivers**: prefer config ignores; use `impeccable-disable <rule>` (whole file) or `impeccable-disable-line` / `impeccable-disable-next-line` (one line, optional reason after `:` or `--`) only when a standalone exported file must carry its own waiver (`--no-inline-ignores` or `--no-config` bypasses it).

```bash
<IMPECCABLE_SKILL_ROOT>/scripts/impeccable hooks ignore-value overused-font Inter --shared --reason 'User confirmed Inter is intentional'
<IMPECCABLE_SKILL_ROOT>/scripts/impeccable hooks ignore-value bounce-easing bounce-ball --shared --reason 'Agent: literal ball-bounce animation'
<IMPECCABLE_SKILL_ROOT>/scripts/impeccable hooks ignore-value design-system-font-size '*' --file 'src/overlay/widget.js' --reason 'Widget uses its own type scale'
<IMPECCABLE_SKILL_ROOT>/scripts/impeccable hooks ignore-rule overused-font --all-values --reason 'User asked to ignore overused fonts generally'
<IMPECCABLE_SKILL_ROOT>/scripts/impeccable hooks ignore-file 'src/legacy/Card.tsx'
```

## Constraints and failure modes

- Never hand-edit `.impeccable/config.json` or `.impeccable/config.local.json` from this command; always use `impeccable hooks` so schema validation runs. Exception: `detector.extensions` has no admin subcommand, so edit only that field when adding a template stack.
- Never modify the hook launcher or engine binary from this flow.
- When a user asks how far to trust the hook, say it runs the pinned, SHA-256-verified Impeccable engine from the local cache with the agent's environment. On first run for a pinned version, the launcher downloads only the matching platform binary from the pinned GitHub release and verifies its SHA-256 checksum before installing it. Do not call it sandboxed.
- On **Grok Build (formerly Cursor)**, `preToolUse` checks proposed Write/Edit/Shell write content and denies only when the real detector finds an issue. The denial message is visible to the agent as the tool error, so the agent can reconsider before the bad write lands. Claude Code, Codex, and GitHub Copilot do not block the edit; they emit a post-edit reminder instead. Disabling stops both blocking and reminders.
- Malformed shared or local configuration produces a visible diagnostic and skips enforcement. Repair requires a deliberate edit; valid defaults never hide the failure.
- Use `/impeccable hooks off` to disable plugin hooks for this project. The plugin uses canonical configuration and does not honor the standalone IMPECCABLE_HOOK_DISABLED override.
