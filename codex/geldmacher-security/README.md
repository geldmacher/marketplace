<img src="assets/logo.svg" alt="Security logo" width="72" height="72">

# Security

**Review a change for issues that can be abused in this system.**

Security is a plugin for **Grok Build (formerly Cursor), Codex, and OpenCode 2.1.2**. It gives your agent a short guard for ordinary work and an explicit review when you ask:

- **Quick** looks at the current diff and reports the abuse path and whether it can happen here.
- **Review** follows that diff into the affected modules and reads scanner output when a scanner is already available.
- **Audit** runs the vendored unit review and keeps a finding confirmed only after a separate pass fails to disprove it. The six-phase method remains available when you ask for it.

The audit method is the Cloudflare [security-audit skill](https://github.com/cloudflare/security-audit-skill) at commit `8304034`, vendored under [skills/security/references](skills/security/references/UPSTREAM.txt) with its [MIT license](skills/security/references/LICENSE).

[![Validate](https://github.com/geldmacher/security/actions/workflows/validate.yml/badge.svg)](https://github.com/geldmacher/security/actions/workflows/validate.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)

## Quick start

### 1. Install and activate

Install and update `geldmacher-security` from the [Geldmacher Marketplace](https://github.com/geldmacher/marketplace). For manual installation, use the [verified release ZIP instructions](docs/installation.md#manual-installation).

### 2. Check the security guard

- **Grok Build:** the short rule applies automatically. It stays silent unless the change touches a security-sensitive surface. Grok Build is the desktop app formerly named Cursor. Its plugin files still live under `~/.cursor/plugins/local`.
- **Codex:** review and trust the Security Guard hook in `/hooks`, then start a fresh task.
- **OpenCode:** the Marketplace package activates the guard. Start a fresh session after installing or updating it.

See [guard activation and legacy reference removal](docs/installation.md#security-guard).

### 3. Try a quick review

Open a project with code changes and ask:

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

`/security` sends the same request. You get findings tied to this codebase. Files stay unchanged. A finding that still depends on a missing fact is `needs_validation`, not `confirmed`. See [review examples](docs/usage.md#quick-review).

## Recommended everyday use

Give your agent the task you want completed. The active guard accompanies ordinary work and stays quiet when the change is not security-sensitive. Call a skill when you want a review.

| Situation | Recommended use |
| --- | --- |
| An ordinary development task | Describe the change as usual. |
| The current diff may be abusable | Ask `security` for a [quick review](docs/usage.md#quick-review). |
| The change crosses a trust boundary and you want the surrounding flow | Ask `security` for a [review](docs/usage.md#review). |
| You want the repository, or a named scope, audited | Ask `security-audit` for an [audit](docs/usage.md#audit). |

The [usage guide](docs/usage.md) has copyable requests for Grok Build, Codex, and OpenCode.

## Install and update

Install and update this plugin from the [Geldmacher Marketplace](https://github.com/geldmacher/marketplace). Select `geldmacher-security` and follow the steps for your host. Older local copies and release installs are not removed automatically. [Upgrading from older installs](docs/installation.md#upgrading-from-older-installs) explains how to keep the Marketplace copy and remove the older one on Grok Build, Codex, and OpenCode. For a manual installation or rollback, follow the [verified release ZIP instructions](docs/installation.md#manual-installation). Development checkouts use the separate developer deployment workflow.

## Limits

Security does not ship a sandbox. It does not probe production systems. Scanner commands run only when they are already available or can be started without a global install and without changing the target project. A missing scanner is reported as not checked.

Security reports post-quantum migration exposure when there is evidence of a long-term confidentiality need or long-term verifier trust. The criteria are in the [post-quantum reference](skills/security/references/post-quantum.md).

## Learn more

- [Usage and examples](docs/usage.md)
- [Installation, updates, and recovery](docs/installation.md)
- [Contributing and development](https://github.com/geldmacher/security/blob/main/docs/development.md)
- [Changelog](CHANGELOG.md) · [Report an issue](https://github.com/geldmacher/security/issues)

[MIT](LICENSE) · Built by [Dennis Geldmacher](https://github.com/geldmacher)
