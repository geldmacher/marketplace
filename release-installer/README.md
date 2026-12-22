# Shared GitHub release installer

Each plugin ships its own installer for direct GitHub release ZIPs. The [Marketplace installation guide](../README.md#manual-installation-and-migration) lists the entry points. The templates here are for maintainers. Users can run the shipped skills without this repository.

## Check a source checkout

Run these commands from the Marketplace root with Python 3.9+ and Git. The default is read-only. Each check compares the five installer modules, generated `plugin.mjs` identity and `tests/release-install.test.mjs` byte for byte.

```sh
python3 release-installer/vendor.py design ../geldmacher-design --check
python3 release-installer/vendor.py efficiency ../geldmacher-efficiency --check
python3 release-installer/vendor.py security ../geldmacher-security --check
python3 release-installer/vendor.py workflow ../geldmacher-workflow --check
```

To update a plugin, review any local edits first. Replace `--check` with `--write` for that checkout only. This overwrites changed managed files. Review the diff, repeat the check and run `node --test tests/release-install.test.mjs` and `npm run release-check` in the plugin repository with its development dependencies installed. Submit plugin changes in that repository. The Marketplace imports published releases through its existing [release workflow](../docs/maintaining.md#release-synchronization).

## Template ownership

- The three common `.mjs` files in [templates](templates/) are copied verbatim. Each `.mjs.in` file contains one section between `{{design}}`, `{{default}}` and `{{end}}`. Keep each marker on its own line. The selected section replaces the entire marked block.
- Design retains a 160 MiB expanded ZIP limit for rollback to releases through v0.34.0. Other plugins use 128 MiB. Design records two release checks under `commands`. Other plugins record one under `command`. The test fixtures follow the same distinction.
- Plugin identity and skill name come from [vendor.py](vendor.py). Efficiency maintains its own `upgrade-from-schema1.mjs`. The source writer leaves it untouched. Compatibility entry points outside the installer skill stay in the plugin repositories.

## Check released packages

The [read-only workflow](../.github/workflows/check-release-installers.yml) compares each plugin's current `main` to the templates on pull requests, pushes to Marketplace `main`, daily and on manual runs. A source change can therefore appear before the plugin ships. Coordinate the corresponding template and plugin reviews.

The second check reads the plugin commit recorded in [releases.json](../releases.json) directly from its Git objects. It compares all files in the release skill's `scripts/` directory, including Efficiency's compatibility script, with the three host packages. This keeps unreleased source changes out of the package comparison. The check never switches branches, executes upstream code or rewrites packages.

For example, with the recorded Design commit available in your local clone, run

```sh
python3 release-installer/vendor.py design ../geldmacher-design --check-packages
```

In a shallow clone, fetch the exact commit from the plugin's origin first. The installer workflow is independent of Marketplace publication. Run `python3 -m unittest -v` in the Marketplace root for the offline tests.
