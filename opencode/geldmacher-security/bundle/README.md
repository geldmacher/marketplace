# Security for OpenCode

**Review changes for issues that can be abused in this system.**

Security reviews a diff, the affected code, or a repository in OpenCode 2.1.2. Quick is the default. It says when reachability is still unknown instead of promoting that finding.

This package targets [OpenCode 2.1.2](https://opencode.ai/changelog) only (`npm` package `@opencode/cli`). The `opencode-ai` package remains OpenCode 1.x and is not supported. Skill discovery follows the [OpenCode 2.1 skills guide](https://opencode.ai/v2/docs/skills/). Slash commands follow the [commands guide](https://opencode.ai/v2/docs/commands/).

OpenCode configuration and commands are shared. Merge only this plugin's entries and preserve all unrelated settings, skill paths, and commands. Keep originals in memory for recovery within the same run. Uninstall removes only this plugin's entries and package. Roll back by installing an older GitHub release.

## Install and update

Use the [Geldmacher Marketplace](https://github.com/geldmacher/marketplace) when it supports OpenCode, or follow the [verified release ZIP instructions](docs/installation.md#manual-installation). Older local copies and release installs are not removed automatically. [Upgrading from older installs](docs/installation.md#upgrading-from-older-installs) explains how to keep the Marketplace copy and remove the older OpenCode paths.

## How skills are selected

OpenCode lists each skill that has a description. Model auto-invocation stays enabled: these skills do not set `opencode/autoinvoke` or `disable-model-invocation`. You can also select one yourself:

- Type `@security` to load that skill by id. The default intensity is quick.
- Type `/security` to run the matching command, which loads the same skill.
- Type `@security-audit` or `/security-audit` for a full audit. The default is the vendored unit review.

The same pair works for `security-guard-setup`.

Try a quick review:

> @security Review my current changes for issues that can be abused in this system.

Files stay unchanged until you ask for a specific fix. See [usage examples](docs/usage.md).

The Marketplace server plugin loads the guard from this bundle on each model request. Registering only the skills and commands from the ZIP does not run the server plugin. Use `@security-guard-setup` to inspect or preview removal of a legacy global reference.
