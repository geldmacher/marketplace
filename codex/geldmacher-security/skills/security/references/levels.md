# Intensity levels

The default is quick. Do not raise it unless the user asks.

## Quick

Review the current diff, or the staged changes when the user asks for those. Do not tour the rest of the repository. Do not run scanners. Do not write `findings.json`. State the findings in the conversation using the finding standard, then state what was not checked and the confidence.

If that diff changes key establishment, transport encryption, end-to-end encryption, stored ciphertext, a public-key signature, a certificate, code signing, or a security-sensitive hash, apply [post-quantum.md](post-quantum.md) to the diff only. Otherwise skip it. Say any transition exposure in the conversation, apart from the findings. Do not search the rest of the repository for algorithm names.

## Review

Read the diff and the modules it affects, including the data flow from the changed input to the operation that matters. Then run a deterministic scanner only when that scanner is already on `PATH`, or when the package manager can run it once without a global install and without editing the target project, its lockfile, or its dependencies.

The scanners are: `composer audit`, `npm audit`, `pnpm audit`, `pip-audit`, `gitleaks`, `semgrep`, and `osv-scanner`. Use the one that matches the ecosystem. Never install a scanner globally without an explicit yes. Never add it as a project dependency. A missing scanner is something that was not checked, not a clean result.

Do not execute the target project's code, tests, or build. This plugin does not provide a sandbox. If the decisive fact needs that execution, the verdict is `needs_validation` and the missing sandbox is the blocker. Advisory network calls made by a scanner are not a probe of the target's production system. Do not probe production systems or other live shared services.

Deduplicate scanner output with manual findings by root cause. A scanner result still has to pass the finding standard. Unreachable or already-mitigated hits are `rejected` or `needs_validation`, not `confirmed`. A scanner hit that only names RSA, elliptic-curve cryptography, Diffie-Hellman, MD5, SHA-1, or AES-128 also has to pass [post-quantum.md](post-quantum.md). Apply that reference to cryptographic surfaces this diff changes. When the diff has none, skip it and say that quantum-readiness was not in scope.

Start each review outside the target repository in a new directory under `~/security-reports/<repo-name>/` unless the user selects another location. Generate a fresh UUID (for example with `node -p "require('node:crypto').randomUUID()"`). Use it for the directory name and write `{"run_id":"<uuid>"}` with that value to `run-metadata.json`. Keep that ID for retries of this review only.

Write `findings.json` in the same directory. Run [the report script](../scripts/validate-report.mjs) with `--prepare review <reportDir>`. Derive `security-summary.md` from the validated records in the same directory. The summary states what was not checked and the confidence. When post-quantum.md was applied, add its Quantum-readiness section after those findings. Keep it separate from the JSON findings. Append the marker returned by `--prepare` as the last line and check `--final review <reportDir>` before reporting completion.

## Audit

Use this level only when the user explicitly asks for an audit, a source pen-test, or a full end-to-end review, or invokes `security-audit`.

Follow the six phases in [the Cloudflare audit guide `audit-guide.md`](audit-guide.md). In the vendored references, `SKILL.md` means this guide.

1. Reconnaissance — [RECONNAISSANCE.md](RECONNAISSANCE.md)
2. Coverage-led hunting — [HUNTING.md](HUNTING.md) and [ATTACK-CLASSES.md](ATTACK-CLASSES.md), plus the domain files that the attack-class index selects. When reconnaissance shows key establishment, stored ciphertext, a public-key signature, or a security-sensitive hash inside the scope, the parent also applies [post-quantum.md](post-quantum.md) to those paths. Do not add a coverage unit whose purpose is searching for algorithm names, and do not paste that reference into a hunter prompt as a vendored attack-class block.
3. Candidate validation — [VALIDATION-AND-REPORTING.md](VALIDATION-AND-REPORTING.md)
4. Structured output — `findings.json`, checked with `validate-findings.cjs` through [the report script](../scripts/validate-report.mjs), and `coverage-ledger.json` checked with [validate-coverage-ledger.cjs](validate-coverage-ledger.cjs)
5. Independent record verification — a fresh pass using [auditor.md](auditor.md)
6. After phase 5, use `--prepare audit <reportDir>` to validate the final inputs before writing the summary. Append the returned marker as its last line and run `--final audit <reportDir>` before claiming completion.

Scope is the repository, or the paths the user names. A scoped run says what was left out. Do not probe production systems, shared infrastructure, or live control planes. Do not execute target code without the sandbox described in the vendored skill. If that sandbox is not available, keep the blocked lead at `needs_validation`.

In Grok Build, the phase 5 pass is the read-only `security-auditor` agent. In Codex or OpenCode, delegate a read-only agent with `auditor.md` and the finding standard as its instructions. If delegation is unavailable, do the refutation in the current session, label it as not independent and report an incomplete audit. A finding stays `confirmed` only when that pass does not disprove it.

Initialize `run-metadata.json` before delegation. Give each run a fresh `run_id`. Record `repo`, absolute `target`, `source_ref` (revision and working tree state as text), `profile` (`quick`, `standard` or `deep`), and `scope_paths` (use `["."]` for the whole repository). Include `budget` as an invocation count or `null`, `execution_policy` as `sandboxed-source-and-local-only`, string arrays `selected_companion_files` and `prior_run_paths` (empty if unused), and `shared_file_owners` mapping shared files to their owner.

Start with `run_status` set to `in_progress`. Set it to `complete` only after all candidates receive independent final decisions. An incomplete run keeps `run_status` set to `incomplete` with its `incomplete_reason`. Both report checks require a complete run without an outstanding reason and at least one reviewed path.

In `coverage-ledger.json`, keep each adjudicated candidate linked to its final fingerprint. Record a `needs_validation` finding's evidence gaps in the finding itself. Reserve the candidate's `unresolved` list for pending decisions. Disclose blocked, deferred and excluded work separately. If a check fails, correct the inputs and regenerate the summary, or report the exact reason for an incomplete run.

Write the artifacts outside the repository unless the user selects a gitignored directory inside it. The summary is `security-summary.md`. It matches the JSON verdicts. State what was not checked and the confidence. When post-quantum.md was applied, its Quantum-readiness section follows the findings, carries no verdict, and is the only place for transition exposure. When it was not applied, say that quantum-readiness was not in scope.
