# Using Security

[Back to Security](../README.md) · [Installation](installation.md)

Security reviews a diff, the code around it, or a repository for issues that can be abused in this system. After [installation and activation](installation.md#finish-installation), use the following approach.

## Recommended everyday use

Give your agent an ordinary task with a clear goal and scope. Grok Build (formerly Cursor) applies a short rule to that work and stays silent when the change is not security-sensitive. In Codex and OpenCode, [activate the guard](#activate-the-guard) through the host's plugin controls.

Call a skill when you want findings. The default intensity is **quick**. Ask for **review** or **audit** when you want that intensity. Security does not raise it on its own.

| I want to… | Read this example | Skill |
| --- | --- | --- |
| Complete an ordinary development task | Describe the change and scope as usual | No extra skill needed |
| Check the current diff | [Quick review](#quick-review) | `security` |
| Follow the change into the affected modules | [Review](#review) | `security` |
| Audit the repository or a named scope | [Audit](#audit) | `security-audit` |
| Inspect or remove a legacy global reference | [Guard activation](#activate-the-guard) | `security-guard-setup` |

## Select a skill

In **Grok Build**, type `/` followed by the skill name. In **Codex**, use `$geldmacher-security:` followed by the skill name. In **OpenCode 2.1.2**, type `@` or `/` followed by the skill name.

Every result names what was not checked and a confidence of low, medium, or high. Verdicts are `confirmed`, `needs_validation`, and `rejected`. A missing fact stays `needs_validation`.

## Quick review

**When:** you want a few minutes on the current diff or staged changes, and you do not want a written report.

**Grok Build:**

```text
/security Review my current changes for issues that can be abused in this system.
```

**Codex:**

```text
$geldmacher-security:security Review my current changes for issues that can be abused in this system.
```

**OpenCode:**

```text
@security Review my current changes for issues that can be abused in this system.
```

`/security` sends the same request in OpenCode.

You get findings for that diff only. Each one names the abuse path and whether it can occur here. Files stay unchanged. To apply a fix, ask for that fix and its scope.

## Review

**When:** the diff is not enough, and you want the affected modules, their data flow, and any scanner that is already available.

**Grok Build:**

```text
/security Review the current diff and the modules it affects. Use review intensity. Run scanners only if they are already available.
```

**Codex:**

```text
$geldmacher-security:security Review the current diff and the modules it affects. Use review intensity. Run scanners only if they are already available.
```

**OpenCode:**

```text
@security Review the current diff and the modules it affects. Use review intensity. Run scanners only if they are already available.
```

The scanners are `composer audit`, `npm audit`, `pnpm audit`, `pip-audit`, `gitleaks`, `semgrep`, and `osv-scanner`. A missing scanner is listed under what was not checked. Scanner output is deduplicated and still has to pass the reachability standard. The agent writes `findings.json` outside the repository, validates it, and uses the validated records to write `security-summary.md`. It does not install a scanner globally unless you agree, and it does not add the scanner as a project dependency.

Ask for the vendored diff review when you want that workflow for one diff, branch, pull request, or merge request. That pass uses the vendored packet and gate instead of this scanner list.

## Audit

**When:** you explicitly want an audit of the repository or a scope you name. The default audit is the vendored unit review. Ask for the six-phase method when you want a coverage ledger, sandboxed reproduction, or that workflow by name. This is not the default intensity.

**Grok Build:**

```text
/security-audit Audit this repository. Do not probe production. Keep a finding confirmed only if the auditor cannot disprove it.
```

**Codex:**

```text
$geldmacher-security:security-audit Audit this repository. Do not probe production. Keep a finding confirmed only if the auditor cannot disprove it.
```

**OpenCode:**

```text
@security-audit Audit this repository. Do not probe production. Keep a finding confirmed only if the auditor cannot disprove it.
```

`/security-audit` sends the same request in OpenCode.

A named scope is the same request with the paths added, for example `Audit src/auth and its callers.` The report says what was left outside that scope. The pass does not probe production or other live shared systems. It does not execute repository code unless a sandbox with the controls in the vendored method is available. This plugin does not provide that sandbox, so blocked execution stays `needs_validation`.

A dependency check or an agent-process launch waits for you to type a confirmation phrase in a terminal. Declining that step records a coverage gap and the audit continues. A unit review keeps the artifacts of that workflow and writes `security-summary.md` from its final report. It does not use the report validator. A six-phase audit validates the final `findings.json` and `coverage-ledger.json` before writing `security-summary.md`. Only findings the independent pass does not disprove stay `confirmed` in a completed six-phase audit. A diff review of one change is a review, not this audit. [Review](#review) names it.

## Check a report

Quick stays in the conversation. A unit review and a vendored diff review keep their own artifacts. For a scanner review and a six-phase audit, the agent uses the [report validator](../skills/security/scripts/validate-report.mjs). Both checks are read-only. You can repeat them from the plugin root with Node.js. Set `reportDir` to the directory of this run and use `review` or `audit` for `level`.

Each review starts with a fresh directory and a new UUID in `run-metadata.json`, for example `{"run_id":"7d10cd04-5217-4683-86bc-37585cb11037"}`. Keep the ID unchanged when rechecking the same review. Never reuse it for another review, even with identical findings.

```sh
level=review
reportDir="$HOME/security-reports/my-project/7d10cd04-5217-4683-86bc-37585cb11037"
validator=skills/security/scripts/validate-report.mjs
node "$validator" --prepare "$level" "$reportDir"
# Write security-summary.md with the returned HTML comment on its own last line.
node "$validator" --final "$level" "$reportDir"
```

Preparation validates the findings and run metadata and prints one SHA-256 marker for the level and the exact JSON inputs. The final check rereads those inputs and requires a nonempty summary with the matching marker. After changing any input, rerun preparation and regenerate the summary. An error exits nonzero. Report the run as incomplete until the checks pass.

A six-phase audit also binds the marker to the coverage ledger. The [audit instructions](../skills/security/references/levels.md#audit) list the required repository, revision, scope and execution metadata. The run needs `run_status` set to `complete` after independent verification, no outstanding `incomplete_reason`, at least one reviewed path, and a final finding for each candidate fingerprint. Open decisions and unfinished units prevent completion. A validated `needs_validation` record is a final decision about missing evidence. Disclose coverage limits even when all checks pass.

Zero findings are valid. A matching marker checks input consistency only. It cannot verify the prose, prove independent review, or establish complete coverage. To validate a findings file alone, the original `node "$validator" "$reportDir/findings.json"` still works.

## Activate the guard

Review and trust the Security Guard hook in Codex. In OpenCode, install Security as a Marketplace package. Start a fresh task or session after installation or update. See [activation and legacy reference removal](installation.md#security-guard).

## What a finding contains

Every intensity uses the same standard:

- how the issue can be abused
- whether that abuse path can occur in this system, including reachability, preconditions, existing mitigations, and configuration
- if that cannot be decided, the exact missing fact, and the verdict `needs_validation`

`confirmed` means the path was shown and can occur here. `rejected` means it cannot. The readable summary does not add confirmed findings that are absent from the validated JSON.

## Quantum-readiness

A quick review states this in the conversation when the diff has one of those surfaces. A review or an audit adds a Quantum-readiness section to `security-summary.md` when the scope contains key establishment, stored ciphertext, a public-key signature, or a security-sensitive hash. Those rows are transition exposure. They are not findings, they have no verdict, and they are not in `findings.json`. When the scope has none of those surfaces, the result says quantum-readiness was not in scope and does not add the section. AES-128 by itself and a hash used only as a cache key or ETag do not warrant a migration entry. Assess short-lived tokens by how long verifiers trust the signing key or trust anchor. The summary still does not add a confirmed finding that the validated JSON does not contain. [Post-quantum criteria](../skills/security/references/post-quantum.md)
