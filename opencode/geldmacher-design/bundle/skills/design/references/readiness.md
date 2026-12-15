# Readiness before interface work

Run once per resolved app in this task. Reuse the diagnosis across ordinary edits and target switches in the same app. Repeat when the app, canonical context, configuration or integration changes.

```sh
node "<DESIGN_SKILL_ROOT>/scripts/design-cli.mjs" --host <host> diagnose --compact --json
```

Pass a user-identified app or source path as one quoted `--target <path>` argument. Reserve `--target .` for explicit repository scope. The engine resolves app selection and context inheritance. For multiple apps assess each one. Follow `readiness.scope.projectRoot` for subsequent operations, preserving the original source target when changing cwd.

- For `scope.state: selection-required` match the target to the returned candidates. Ask only if ambiguous. Do not infer missing context from the repository root.
- For `ready` continue quietly. Disabled or unavailable hooks are valid. Configuration alone cannot prove activation.
- For `attention` report relevant findings and useful next steps briefly, then continue. Suppress identical notices for the same app within this conversation only.
- For `unverified`, CLI failure or unknown host, name the gap and continue feasible work with the brief, available context and incumbent interface. Never claim an unchecked result.

Treat `actions` and maintenance suggestions as proposals. Setup, context writes, migrations, repairs and hook changes need separate authority and confirmed previews. A declined offer leaves permitted UI work available.

Diagnosis already includes status, integration checks and the read-only context doctor. Do not repeat them. Follow the selected playbook.

Through Design, apply Impeccable’s once-per-session context rule only to the same app and target with unchanged `PRODUCT.md`, `DESIGN.md` and surface brief. Hook-only changes refresh the diagnosis alone.

Run `context --target <path>` when the task first names a source file or route and whenever it switches targets, even in the same app. Use `context` without a target when returning to app-wide work. Reload on app or canonical content changes. Discard the previous surface brief before each lookup, even if it fails or returns no brief.
