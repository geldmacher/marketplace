---
name: security
description: Review the current diff, the affected code, or a repository for security issues that can be abused in this system. Defaults to a quick pass unless the user asks for review, audit, or the vendored diff review.
---

# Security

Use this skill when the user asks for a security review, names `security`, or asks whether a change can be abused. The default intensity is **quick**. Use **review** or **audit** only on explicit request, including the vendored diff review (review). `security-audit` always means audit. Do not raise the intensity on your own.

Read [the finding standard](references/finding-standard.md) once per task. It applies at every intensity. Read [the level instructions](references/levels.md) for the selected intensity only.

The always-on security guard still applies. This skill is the explicit pass. It does not replace the user's goal, and it does not change code unless the user asks for a fix. Do not commit, push, or release unless the user separately asks. Do not probe production systems or other live shared services. Do not execute repository code without a sandbox. This plugin does not provide one. If a check needs that execution, record `needs_validation` and name the missing sandbox.

Every result states what was not checked and why confidence is low, medium, or high. Quick stays in chat.

For a scanner review and a six-phase audit, start with a fresh `run_id` in `run-metadata.json` as the level instructions specify. Run `node <validator> --prepare <level> <reportDir>` with the [packaged validator](scripts/validate-report.mjs) on final `findings.json`. Do not trust unvalidated JSON. Derive `security-summary.md` from validated records, include the Quantum-readiness section when required, and copy the returned marker as the last line. Run `node <validator> --final <level> <reportDir>` before claiming completion. After input changes, repeat both steps. Report unresolved failures as incomplete. Do not validate unit-review or diff-review artifacts with it.

## Quick

Current diff or staged changes only. Apply the finding standard to that diff. Do not run scanners and do not write a report file.

## Review

The diff, the affected modules, and their data flows. Run the scanners named in the level instructions, or the vendored diff review on request. Interpret scanner output through the finding standard, including reachability, and deduplicate it. Use `review` as the report level for a scanner review.

## Audit

Only for an explicit audit, pen-test of the source, or full end-to-end review. Follow [the vendored Cloudflare skill](references/audit-guide.md). Default to its unit review, and use six phases only when the level instructions say so. Scope is the repository or the paths the user names. Do not pass `--yes`.

Use [the auditor](references/auditor.md) for a scanner review or a six-phase audit. In Grok Build, delegate to the read-only `security-auditor` agent. In Codex or OpenCode, delegate a read-only pass with that reference as its instructions. A finding stays `confirmed` only when that pass does not disprove it. If that pass is unavailable, report the six-phase audit as incomplete. A unit review uses its own second check.
