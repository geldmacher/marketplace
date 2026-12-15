# Web finish review

Check the review packet before handoff or inline review and after each recapture. Use the active host and the absolute skill directory from the Design entry point. Run this read-only command from the resolved app.

```sh
node "<DESIGN_SKILL_ROOT>/scripts/design-cli.mjs" --host <host> check-captures --json
```

Defaults are `.impeccable/review/desktop.png` and `mobile.png` in that directory. For other or additional required captures inside the app, append `--` and the complete list of quoted paths, desktop and mobile first, including any required user viewport.

- 0 `ready-for-review` permits visual review only. Still inspect content, viewport, completeness and quality.
- 2 `recapture` requires fresh copies of the listed images and another check before review.
- 1 `unverified`, a failed command or missing output requires a visible diagnostic. Resolve the cause and check again.

Read the JSON `captures` entries for file paths, dimensions or reasons. Report each affected file, including missing images when another path could not be checked. Withhold visual approval until both the check and review succeed.

Never change files or launch a preview outside the original assignment. If recapture is unavailable, state the gap and leave the verdict open.
