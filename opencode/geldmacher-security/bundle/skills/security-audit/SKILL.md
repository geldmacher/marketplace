---
name: security-audit
description: Run the full security audit. Use only when the user explicitly asks for an audit, a source pen-test, or a full end-to-end security review.
---

# Security audit

This is the audit intensity of [security](../security/SKILL.md). Read that skill and follow its audit level, including [the finding standard](../security/references/finding-standard.md), [the level instructions](../security/references/levels.md), and [the auditor](../security/references/auditor.md). Do not use this skill for a quick look at the current diff or for a diff review of one change.

Scope is the repository, or the paths the user names. Do not probe production systems or other live shared services. Do not execute repository code without a sandbox. Do not pass `--yes`. Network and agent-process steps follow the level instructions, including a coverage gap when the user declines.

The default audit is the vendored unit review. Use the six-phase workflow only when the level instructions say so. The unit review's second check is its adversarial pass. For a six-phase audit, use the read-only `security-auditor` to try to disprove each candidate. In Grok Build, use that agent. In Codex or OpenCode, delegate a read-only pass with the auditor reference as its instructions. If delegation is unavailable, do the refutation in the current session and label it as not independent. A finding stays `confirmed` only if that pass does not disprove it. Do not round `needs_validation` up to `confirmed`.

For a six-phase audit, after independent verification, run [the report script](../security/scripts/validate-report.mjs) with `--prepare audit <reportDir>`. Derive `security-summary.md` from the validated findings, include the Quantum-readiness section when required, and append the returned marker on its own final line. State what was not checked and why confidence is low, medium, or high. Run `--final audit <reportDir>` before declaring completion. Report incomplete work and the exact blocker even when no summary can be finalized. A unit review keeps that workflow's artifacts and does not pass them through the report script.
