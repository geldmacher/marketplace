# Shared GitHub release installer

Each plugin ships its own installer for direct GitHub release ZIPs. The [Marketplace installation guide](../README.md#direct-release-installer) lists the entry points. The templates here are for maintainers. Users can run the shipped skills without this repository.

## Check a source checkout

Run these commands from the Marketplace root with Python 3.9+ and Git. The default is read-only. Each check compares the five installer modules, generated `plugin.mjs` identity and `tests/release-install.test.mjs` byte for byte.

```sh
python3 release-installer/vendor.py design ../geldmacher-design --check
python3 release-installer/vendor.py efficiency ../geldmacher-efficiency --check
python3 release-installer/vendor.py security ../geldmacher-security --check
python3 release-installer/vendor.py workflow ../geldmacher-workflow --check
```

To update a plugin, review any local edits first. Replace `--check` with `--write` for that checkout only. This overwrites changed managed files. Review the diff, repeat the check and run `node --test tests/release-install.test.mjs` and `npm run release-check` in the plugin repository with its development dependencies installed. Submit plugin changes in that repository. The Marketplace imports published releases through its existing [release workflow](../docs/maintaining.md#release-synchronization).

## Shared files and release compatibility

The five modules and one regression test in [templates](templates/) are copied verbatim. Only `plugin.mjs` varies. [vendor.py](vendor.py) supplies identity, release skill name and trusted package constraints. The source check also rejects installer aliases, npm lifecycle hooks on `install:release`, unexpected helpers, and a redirected `npm run install:release`. Both checks inspect installer names and direct calls from other scripts, commands and skills. These static checks do not execute upstream code or interpret dynamically constructed commands. Remove obsolete files explicitly before writing. The tool never deletes them.

- All four plugins use `<plugin>-install-release`, a 128 MiB expanded archive limit and schema 3 provenance. The ordered `release_gate.commands` are `npm run release-check` and `git diff --check`. Only Design includes agent files for Codex and OpenCode.
- Publishers, direct installers and the Marketplace verify `content_sha256` before host-specific packaging. Sort full POSIX file paths relative to the plugin root by UTF-8 bytes. Exclude directories. Hash the concatenated UTF-8 records `path\0mode\0sha256(file bytes)\n` with SHA-256, using literal NUL and LF delimiters, lowercase hexadecimal digests and Git file modes `755` (executable) or `644`.
- Direct updates require a matching source tree and complete evidence from this format. Earlier installations require a one-time clean reinstall as described in the plugin release notes. The installer refuses downgrades.
- Deploy the schema 3 Marketplace importer before publishing any plugin with the new format. The existing catalog remains available during the transition.

## Coordinate a template change

Merge plugin changes first. To compare a Marketplace PR with an open plugin PR before merge, include one line per coordinated plugin in the same-repository Marketplace PR description. Replace the example number and SHA with the exact plugin PR head.

```html
<!-- installer-source design 45 aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa -->
```

The workflow checks out the corresponding `refs/pull/<number>/head` from the fixed plugin repository and checks its SHA before reading files. Review each new head before updating the line. An edit retriggers comparison. Remove the lines after the plugin merges to verify `main` before merging this PR. Other events, forks and unpaired plugins always use `main`. Upstream code is never executed.

## Check released packages

The [read-only workflow](../.github/workflows/check-release-installers.yml) compares the selected plugin source to the templates on pull requests, pushes to Marketplace `main`, daily and on manual runs. A source change can therefore appear before the plugin ships. Coordinate the corresponding template and plugin reviews.

The second check reads the plugin commit recorded in [releases.json](../releases.json) directly from its Git objects. It discovers the single installer path in that tree and compares all files in the release skill's `scripts/` directory, including any previously released helper, with the three host packages. It permits a historical redirect only at its published script path when the released adapter matches. Reintroducing the retired skill or a command alongside it fails the check. This keeps unreleased source changes out of the package comparison. The check never switches branches, executes upstream code or rewrites packages.

For example, with the recorded Design commit available in your local clone, run

```sh
python3 release-installer/vendor.py design ../geldmacher-design --check-packages
```

In a shallow clone, fetch the exact commit from the plugin's origin first. The installer workflow is independent of Marketplace publication. Run `python3 -m unittest -v` in the Marketplace root for the offline tests.
