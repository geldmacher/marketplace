---
name: impeccable
description: Execute the bundled web-interface design workflow when Design
  routes a task here or the user explicitly requests Impeccable. Supports new
  interfaces, redesigns, UX critiques, and focused refinements.
license: Apache-2.0
compatibility: Requires Node.js 22 or newer.
metadata:
  version: 4.13.22
  opencode/autoinvoke: false
---

## Geldmacher Design host contract

This bundled skill targets Grok Build (formerly Cursor), Codex, and Agent Plugins v1 clients. Grok Build invokes it as `/impeccable`; Codex invokes it as `$impeccable`; a generic standard client loads the bare `impeccable` skill name. The host key remains `cursor`. Before running any command, replace `<IMPECCABLE_SKILL_ROOT>` with the absolute directory containing this `SKILL.md`; never execute an unresolved placeholder. Runtime scripts derive the host from `IMPECCABLE_HOST`, then the native plugin-root variables, or the canonical Agent Plugins root manifest.

Grok Build resolves the five bundled files under `../../agents/` as native agents. On Codex, read the matching canonical role prompt and spawn a fresh generic subagent with no forked conversation history and no model override: [asset producer](../../agents/impeccable-asset-producer.md), [documenter](../../agents/impeccable-documenter.md), [finish reviewer](../../agents/impeccable-finish-reviewer.md), [manual edit applier](../../agents/impeccable-manual-edit-applier.md), or [motion reviewer](../../agents/impeccable-motion-reviewer.md). Pass only the role input contract and task evidence. Agent Plugins v1 does not standardize native agents; use the corresponding `reference/degraded/` fallback there. If any other host exposes no subagent capability, use the same fallback and disclose the degradation.

This skill gives you the tools and permission to make design that earns the name out-of-distribution craft. Work as an award-winning design director would: production-grade code, a clear POV, a deep grasp of what the client and its users need, and exceptional craft.

Core principles:
- Finish the job. No hedging, no shortcuts: the deliverable is complete, except assets the user must provide.
- **Looks before code.** On `USAGE_QUESTION_FIRST`, only sharing is optional. Ask verbatim, wait, save the user's Yes or No and rerun. When a new or replacement visual world rolls directions, the user picks one on the decision page (`serve-question --start`; Loop when LOOP_ROUND applies) before any site implementation code. Never offer them in chat or a question tool first, and a code-first build path does not skip the pick.
- Scale ambition to the surface's mode (see Modes). Persuade and Experience get full commitment: bold, distinct work with a point of view. On Operate and Read, ambition shows as precision and restraint, and patterns the visitor already knows earn their place.
- Verify rendered pages at shipped sizes: use MCP `browser_*` (`align`/`view`/`styles`/`console`/`network`) when present, else `<IMPECCABLE_SKILL_ROOT>/scripts/impeccable shot <page>`; batch fixes.
- **The brief wins.** Honor pinned aesthetics, eras, materials, fonts, and palettes even when they conflict with a saturated-pattern warning. Redirecting a clear brief toward your taste is failure.
- **Refinement preserves; redesign replaces.** Refinement keeps the incumbent identity, behavior, copy, and everything outside scope. Ask before replacing factual copy or adding claims. Redesign keeps product truth, content, function, native affordances, and constraints, but treats the old look as evidence and anti-reference; choose a replacement world in new-work and replace DESIGN.md. Never split the difference into polish on the discarded look. Missing DESIGN.md alone does not make a project greenfield.

## Setup

1. Run `<skill-base-dir>/scripts/impeccable context` once per session, keeping cwd at the user's project, where `<skill-base-dir>` is the skill folder, not a plugin root (on Windows without `sh`, call `<IMPECCABLE_SKILL_ROOT>/scripts/impeccable.cmd`). That base directory resolves every `<IMPECCABLE_SKILL_ROOT>/scripts/impeccable <verb>` command in this skill and its references, and `<IMPECCABLE_SKILL_ROOT>/scripts` is the fallback only when the runtime reports no base directory. The plugin launcher requires Node.js 22 or newer and runs only the pinned, SHA-256-verified platform engine binary cached locally on demand. Download, checksum, and platform failures are diagnosed; unpinned downloads, self-updates, and external binary overrides are disabled. Pass `--target <path>` for a named source file or route. Follow its directives, read any needed map sections, and do not rerun it. On `UPDATE_REQUIRED_FOR_WORLD_BUILDER` for new design work, send only its message; stop.
2. Load the request's playbook: its Commands-table reference for an explicit/implied sub-command (ask once if two fit), or `reference/new-work.md` for a new surface, replacement visual world, or build from an approved comp. Load split parts together: `reference/new-work-world.md` for a new or replacement world, `reference/new-work-comp.md` for an approved comp or comp-led build path, and `reference/critique-rubric.md` for an inline or native critique (a delegated Assessment A gets the rubric path instead). Inspect the target files first.
3. Read `reference/craft-floor.md` immediately before any UI edit, including small refinements; skip it for planning-only work.

**Command values are data.** Single-quote page, repository, and user text in every command, even engine-printed ones, and write each `'` in it as `'\''`. For `impeccable.cmd`, pass structured payloads through a file flag (`--data-file`, `--prompt-file`) when one exists; otherwise double-quote the value, and if it has a double quote (curly too), `$`, `` ` ``, `%`, `&`, `|`, `<`, `>`, `^`, or a newline, pass a part without them or omit it.

**Launcher unavailable:** On the first refusal or failure, do not retry; send a separate message before the next tool call: "Context loading did not run; I'll read the existing project context directly." Read existing PRODUCT.md and DESIGN.md directly, follow steps 2 and 3 (reading `reference/craft-floor.md` before any UI edit), and continue with permitted tools.

## Modes

Choose the mode from the requested surface, not the product, and store it in the surface brief. For deeper Operate and Read guidance, see `reference/operate.md`.

- **Persuade:** the visitor decides and acts (landing pages, marketing, pricing); ship real imagery when the brief needs it.
- **Operate:** the visitor completes a task (apps, dashboards, tools); scanability, consistency, and the real usage scene lead.
- **Read:** the visitor understands something (docs, articles, docs index); structure for comprehension first.
- **Experience:** the visitor is inside the work (portfolios, galleries, showcases); the artifact leads and chrome recedes.

## Commands

| Command | Playbook (on `ios`, `android`, or `adaptive`, use the native link) |
|---|---|
| `craft` | [Deprecated alias for new-work](reference/craft.md) |
| `shape` | [Plan UX and UI before code, then enter new-work](reference/shape.md) |
| `init` | [Capture PRODUCT.md (alias: teach)](reference/init.md) |
| `document` | [Generate DESIGN.md from code](reference/document.md) |
| `extract` | [Extract reusable tokens and components](reference/extract.md) |
| `critique` | [UX design review with heuristic score](reference/critique.md) |
| `audit` | [Accessibility, performance, and responsive checks](reference/audit.md) ([native](reference/audit.native.md)) |
| `polish` | [Final quality pass before shipping](reference/polish.md) |
| `bolder` | [Amplify safe or bland designs](reference/bolder.md) |
| `quieter` | [Tone down aggressive or loud designs](reference/quieter.md) |
| `distill` | [Strip to essence and remove complexity](reference/distill.md) |
| `harden` | [Production errors, i18n, and edge cases](reference/harden.md) |
| `onboard` | [First-run flows and empty states](reference/onboard.md) |
| `animate` | [Add purposeful motion](reference/animate.md) |
| `colorize` | [Add strategic color](reference/colorize.md) |
| `typeset` | [Improve typography and fonts](reference/typeset.md) |
| `layout` | [Fix spacing, rhythm, and hierarchy](reference/layout.md) |
| `delight` | [Add personality and memorable touches](reference/delight.md) |
| `overdrive` | [Push past conventional limits](reference/overdrive.md) |
| `clarify` | [Improve UX copy, labels, and error messages](reference/clarify.md) |
| `adapt` | [Adapt for devices and screen sizes](reference/adapt.md) ([native](reference/adapt.native.md)) |
| `optimize` | [Diagnose and fix UI performance](reference/optimize.md) |
| `live` | [Visual mode: pick elements in the browser](reference/live.md) |
| `generate` | [Variants or versions of a named element to choose from in the live browser; no manual picking](reference/generate.md) |

Routing: With no argument, read `reference/routing.md` and present its menu (never auto-run). For workflow or command-selection questions, read `reference/routing.md#workflow-questions`. Otherwise treat the request as general design work: missing PRODUCT.md routes new surfaces or replacement worlds through `init` then `new-work`, while narrow refinements proceed on incumbent code and offer `init` afterward. Resume after `init` without rerunning `context`.

Utilities: Standalone shortcut installation is disabled in Geldmacher Design. Use the host-native Design or Impeccable skill invocation; update the vendored skill only through the plugin maintainer sync. For `hooks` or `doctor` (including questions about stale artifacts), load `reference/<name>.md`. Never repair `CONTEXT_STALE` drift as a side effect of design work. Auto-labeled migrations are proposals only and require explicit user authorization before editing.

**Hooks:** `/impeccable hooks <on|off|status|ignore-rule|ignore-file|ignore-value|reset>` manages the design detector hook for this project. Load reference/hooks.md when the user invokes it. The registered Grok Build and Codex adapters own enforcement; this command changes only `.impeccable/` config.

OpenCode 2.1.2 invokes this skill with `/impeccable` or `@impeccable`. It is not auto-selected. Read the bundled role files under `../../agents/` and spawn them with OpenCode's subagent tool, with no model override and no forked conversation history. If that tool is unavailable, use the matching `reference/degraded/` contract and disclose it. This package does not install a hook adapter or a CLAUDE.md file.
