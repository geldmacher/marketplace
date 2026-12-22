# /impeccable doctor

Report drift in this project's canonical Impeccable context and propose bounded repairs. The plugin doctor is read-only; project migrations require explicit user authorization before editing. This is maintenance, not design: redesign nothing, open only files the report names, and run no other command as a side effect.

Keep three kinds of drift separate: **tool version** (the plugin bundles a pinned skill and engine; runtime update checks and self-update are disabled; updating the bundle is a separate Design maintainer task), **schema drift** (report fields and files from older versions, then describe proposed changes; do not migrate project context automatically), and **truth drift** (the code moved on and the document no longer describes it; hand a specific gap to `document` for DESIGN.md or `init` for PRODUCT.md).

## Step 1: Run the pass

```bash
<IMPECCABLE_SKILL_ROOT>/scripts/impeccable doctor --json
```

Pass `--target <path>` for a named monorepo workspace, file, or route so it does not scan the wrong root. Output carries `findings` (`id`, `artifact`, `path`, `severity`, `summary`, `fix`) and monorepo `workspaces`. If `ruleRegistryAvailable: false`, state that ignored rule ids could not be validated. If `findings` is empty, say so in one line and stop.

## Step 2: Act by severity

Severity prescribes the action, not urgency; report all three groups in one pass (findings are not errors):
- **`auto`** labels a proposed mechanical migration, not authorization. Explain the affected files and exact change, then obtain explicit user authorization before editing. Plugin doctor does not accept `--fix`.
- **`mention`**: state each finding in one sentence with its offered fix (no decision needed now).
- **`route`**: name the target command and the exact gap it closes; run it only if asked in this turn (`init` and `document` are interactive, never unattended).

## Step 3: Finding-specific rules

- **Deprecated fields** (`## Register`): binding, not stylistic. Treat the field as absent for all decisions regardless of its value and offer to delete the section.
- **Truth drift (`design-md-dead-path`, `design-md-color-drift`)**: report the exact missing file or unmatched color token. Never rewrite DESIGN.md as a side effect (`document` or code fixes own it); evaluate the rest of DESIGN.md against current code only when asked.
- **Inheritance (`workspace-context-inherited`)**: designed behavior, not a defect; whether one PRODUCT.md covers multiple apps is the user's call.
- **Compaction (`design-md-sprawl`)**: run `<IMPECCABLE_SKILL_ROOT>/scripts/impeccable design-compact` (with Step 1's `--target`) to show the proposed saving, and pass `--write` only after explicit consent (original moves to `.impeccable/design-full.md`).

## Monorepo notes

- `workspace-platform-native-evidence`: a workspace with native build files inheriting a `web` root record never loads [ios.md](ios.md) or [android.md](android.md); fix by creating a child PRODUCT.md in that workspace.
- `config-project-roots-match-nothing`: every `projectRoots` glob missed, silently falling back to repo root; report the patterns and ask which directories they should match.
- `config-invalid-build-path` and `config-build-path-unset`: govern `buildPath` (`comp` or `code`) in `.impeccable/config.json` (or local `.impeccable/config.local.json`, which overrides). `buildPath` controls Persuade/Experience surfaces only (Operate/Read stay code-led). Report exact invalid values (unread values do not invert the default); on unset, offer a choice only when image generation exists in your tool surface.
- Show the `workspaces` table (own context, inherited, or none) before proposing workspace changes.

## Opting out of the boot check

`impeccable context` reports the cheap subset at session start. Its notice cache is isolated per invocation and removed afterward; report findings once per task. Set `"stalenessCheck": false` in `.impeccable/config.json` or `IMPECCABLE_NO_STALENESS_CHECK=1` to disable that check. Explicit doctor remains available. The plugin launcher requires Node.js 22 or newer and runs only the pinned, SHA-256-verified platform engine binary cached locally on demand.
