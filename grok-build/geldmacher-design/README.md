# Design

**Build clearer, more consistent websites and web apps with Grok Build (formerly Cursor).**

Design helps your AI assistant plan pages, improve layouts, mobile behavior, accessibility, and UI text, and prioritize usability problems. It works with your product goals, components, and visual style.

## Quick start

With Design installed, open your website or web-app project and name the page or files you want to change. Replace `app/checkout` with your own target:

```text
/design Improve the labels and error messages in app/checkout so customers can complete the form. Keep the existing components, fields, and step order. Verify keyboard use and mobile error states.
```

Send this as a message to your assistant. Commands are optional: describe the outcome in your own language, including German, and Design selects a suitable operation. It can also be selected automatically for matching interface requests; an explicit choice of another skill takes precedence.

## Recommended workflows

| Your situation | Start here | Next step |
| --- | --- | --- |
| You know the problem | Request a specific change, as in the example above | Check the affected behavior and states |
| You are unsure what needs improvement | `/design critique app/checkout` | Choose the most useful findings, then request their implementation |
| A new flow needs a plan | `/design shape an onboarding flow for new teams` | Decide on the plan, then explicitly request the build |
| You want to check a branch's UI changes | `/design review quick branch` | Read the findings, then request any follow-up changes |

Critique and review report findings; shape produces a plan. Implementation needs an explicit request. See [worked examples](https://github.com/geldmacher/design/blob/main/docs/usage.md#recommended-workflows) and [how to work efficiently](https://github.com/geldmacher/design/blob/main/docs/usage.md#work-efficiently) for prompts, expected results, and focused checks.

## Install and update

Use the [Geldmacher Marketplace](https://github.com/geldmacher/marketplace) when it supports your host, or follow the [verified release ZIP instructions](docs/installation.md#manual-installation). Older local copies and release installs are not removed automatically. See [upgrading from older installs](docs/installation.md#upgrading-from-older-installs). Design requires Node.js 22 or newer. On the first Impeccable engine run for a pinned version, Design downloads only the active OS/architecture binary over HTTPS, verifies its vendored SHA-256 checksum, and caches it locally (see [first-run engine download and local cache](docs/installation.md#first-run-engine-download-and-local-cache)).

Reload the desktop app after installing. On macOS, it may be named `Grok Build.app` or `Cursor.app`. Local plugins use `~/.cursor/plugins/local/`.

## Your project, your decisions

Design uses your existing PRODUCT.md, DESIGN.md, and .impeccable/ context. Use `/design setup` when you need to establish that context, or `/design status` to inspect it. Guided setup confirms each context step. Run `/design checks` to preview optional UI checks; they stay off until enabled. Missing context is reported and permitted interface work continues where feasible.

## Learn more

- [Online usage guide](https://github.com/geldmacher/design/blob/main/docs/usage.md) — examples for each operation and project setup.
- [Motion examples](https://github.com/geldmacher/design/blob/main/docs/usage.md#animate-with-motion) — animation direction, implementation, and free documentation prerequisites. Local guidance works offline; online documentation needs the bundled Motion MCP connection.
- [Installation guide](docs/installation.md) — updates, activation, and recovery.

The online usage guide follows the repository version and may be newer than this package.
