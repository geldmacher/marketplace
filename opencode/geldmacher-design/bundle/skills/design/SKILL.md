---
name: design
description: Plan, build, critique, or refine website and web-app interfaces, including layout, accessibility, responsive behavior, and UI copy. Use for web UI tasks, not backend-only work or general code reviews. Also handles explicitly requested Design project operations.
license: MIT
compatibility: Requires Node.js 22 or newer.
---

# Design router

Use Design for web UI work, including automatic selection. Respect another skill the user chose. Keep the request unchanged. Shared project context lives only in `PRODUCT.md`, `DESIGN.md` and `.impeccable/`.

<!-- design-host:start -->
## Host contract

This package targets OpenCode 2.1.2. Set `<host>` to `opencode` and pass `IMPECCABLE_HOST=opencode` when running the bundled Impeccable launcher, including after automatic skill selection. Invoke this skill with `/design` or `@design`. This package does not install a hook adapter; report hooks as unavailable and do not write Claude, `.cursor`, or Codex hook files.
Use the active host even without a command prefix. Grok Build (formerly Cursor) uses `cursor` and `${CURSOR_PLUGIN_ROOT}`. Codex uses `codex` and `${PLUGIN_ROOT}`. Match `<host>` and the launcher's `IMPECCABLE_HOST`. Report an unknown host before host-dependent calls. Configured checks may deny writes on Grok Build. Codex reports after edits and at Stop with deduplication.

Report and preserve conflicting project-local Impeccable skills and hook manifests. Follow the bundled Impeccable host contract for specialized roles.
<!-- design-host:end -->

Resolve `<DESIGN_SKILL_ROOT>` to this file's absolute directory using its supplied path or the plugin root. Replace all placeholders before execution. Keep cwd in the user's project. Never download skills, load remote code, install packages or invent modules.

## Routing

Use [references/capabilities.md](references/capabilities.md) as the sole routing authority. Load only the selected instructions.

- `design-core:project-integration` and `design-core:detector-scan` use [references/lifecycle.md](references/lifecycle.md). Read-only `detect -- <target> [target...]` works independently of hooks. Ask for missing targets.
- `design-core:stakeholder-questionnaire` uses [references/questionnaire.md](references/questionnaire.md).
- `design-core:change-interface-review` uses [references/change-review.md](references/change-review.md) for read-only, task-local review.
- For Motion and Impeccable follow the index links and selection rules.

Before UI planning, implementation or evaluation (including review and detect), follow [references/readiness.md](references/readiness.md). Setup, status, diagnose and checks already assess readiness. Skip this preflight for questionnaires, advice and bare menus.

Only when the selected workflow already requires web finish review, follow [references/web-finish.md](references/web-finish.md) before handoff or inline review and after each recapture. Withhold visual approval on missing or invalid evidence. Ordinary edits stay unblocked.

## Boundaries

Keep optional hooks off unless explicitly enabled. Local `hook.enabled` in `.impeccable/config.local.json` overrides `.impeccable/config.json`. Non-UI files stay unaffected. Report malformed input or configuration, detector failures and missing runtime files without blocking edits.
