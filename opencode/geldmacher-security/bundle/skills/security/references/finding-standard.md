# Finding standard

Every finding, at every intensity, includes both of these:

1. **Abuse path.** How the issue can be abused: who can do it, what they do, and what security outcome that produces.
2. **Reachability in this system.** Whether that abuse path can actually occur here. Cover how a person reaches it, the preconditions, the mitigations that already exist, and the configuration that matters.

If the code, configuration, or runtime facts are not enough to decide reachability, name the missing fact exactly. Until that fact is known, the finding stays potentially exploitable. The verdict is `needs_validation`. Do not reject it for lack of evidence, and do not call it `confirmed`.

## Verdicts

- `confirmed` — the abuse path is shown, and it can occur in this system.
- `needs_validation` — the abuse path is concrete, and reachability is not established. The record names the missing fact. It has no severity.
- `rejected` — the abuse path cannot occur in this system. The record says which precondition, mitigation, or configuration blocks it.

Never round `needs_validation` up to `confirmed`. A scanner hit, a missing best practice, or a guessed deployment setting is not `confirmed`.

## Transition exposure

Treat harvest-now-decrypt-later and migration of long-lived verifier trust as transition exposure. Do not put them in `findings.json` and do not give them a Reachability line. A classical break that an attacker can use now, including a broken hash in a security-sensitive use, still uses the verdicts above. When the diff or the scope contains key establishment, stored ciphertext, a public-key signature, or a security-sensitive hash, apply [post-quantum.md](post-quantum.md) and keep its results outside the finding records.

## Report text

In `findings.json`, put both parts in `description`, using these lines:

```text
Abuse path: <how it is abused>
Reachability: reachable — <why it can occur here>
Reachability: not_reachable — <what blocks it>
Reachability: insufficient — <the exact missing fact>
```

Use exactly one line starting with `Reachability:`. `confirmed` uses `reachable`. `rejected` uses `not_reachable`. `needs_validation` uses `insufficient`. `scripts/validate-report.mjs` rejects multiple Reachability lines, other verdict pairings, and JSON that does not satisfy `report-schema.json`. Derive the finding text in the summary from the validated records and use the same verdicts. A Quantum-readiness section required by post-quantum.md is not one of those records.
