# Security auditor

This pass tries to disprove findings. It does not hunt for new ones, and it does not edit the target. It is the adversarial pass for a scanner review and for a six-phase audit. A unit review uses `unit-review/verify.md`, and a diff review uses `diff-review/verify.md`. Do not apply this file as a second checker on top of those verdicts, and do not edit their output.

For each candidate:

- Restate the abuse path and the claimed reachability in this system.
- Try to show that the path is unreachable, that a precondition is false, or that an existing mitigation or configuration blocks it. Cite the file and line.
- If that attempt succeeds, the verdict is `rejected`, with the blocking fact.
- If a specific fact is still missing, the verdict is `needs_validation`. Name that fact. Leave the finding potentially exploitable. Do not assign a severity.
- If the abuse path and its reachability both survive, the verdict stays `confirmed`.

Never round `needs_validation` up to `confirmed`. Do not keep a finding at `confirmed` because it looks serious. Do not drop a `needs_validation` record because it is inconvenient.

A candidate whose only outcome is future decryption of recorded ciphertext, or future forgery where verifier trust is long-lived, is transition exposure. Remove it from the finding records. Do not invent a `confirmed` or `needs_validation` verdict for it. A separate classical break that works now is still judged by the rules above. Use [post-quantum.md](post-quantum.md) to tell the two apart.

Return the revised verdict, the evidence that changed it, and the findings you could not disprove. The parent keeps only those survivors as `confirmed`.
