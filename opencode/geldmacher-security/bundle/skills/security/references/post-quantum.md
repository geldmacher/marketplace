# Post-quantum transition

Read this file only when the diff or the named scope shows one of these surfaces: key establishment, transport encryption, end-to-end encryption, encrypted backups or other stored ciphertext, a public-key signature, a certificate, code signing, or a hash used for a password, a signature, integrity, an HMAC, or a token. Skip it otherwise. Do not search the repository for algorithm names. A name in a comment, a test vector, a document, or a dependency manifest is not a result.

This is not a scanner and it does not add a verdict. `confirmed` still means an attacker can produce the security outcome in this system now. Future decryption of recorded ciphertext and future forgery where verifier trust is long-lived are transition exposure. They do not go in `findings.json`, they do not get a Reachability line, and they are not `confirmed`, `needs_validation`, or `rejected`. A classical break that works on today's computers stays on [the finding standard](finding-standard.md). Examples are RSA with broken padding, ECDSA nonce reuse, a public key small enough to factor classically, and certificate checks that are turned off. Do not describe how to carry those attacks out.

Public guidance on 2026-12-02 and 2026-12-03 asked operators to move encrypted systems to the NIST post-quantum standards sooner. The joint statement was from Amazon, Anthropic, Apple, Cloudflare, Google, Microsoft, OpenAI, and Oracle. Cloudflare's CEO, Matthew Prince, named RSA and elliptic-curve cryptography and said not to treat the warning as optional. The same public government statements said the disclosures were not an immediate widespread break of deployed systems. Do not treat that news as proof that this repository is exploitable today.

## Key establishment

These algorithms are the harvest-now-decrypt-later problem. A cryptographically relevant quantum computer that runs Shor's algorithm breaks the hard problem they rely on. An observer who keeps the ciphertext and the public exchange can recover the plaintext later, while the data still has to stay secret:

- RSA key transport or RSA encryption, including RSA-OAEP and RSA-KEM
- finite-field Diffie-Hellman and MQV
- elliptic-curve Diffie-Hellman, including ECDH, X25519, X448, and the NIST curves P-256, P-384, and P-521

Write an `HNDL` row only when the source or configuration shows all three:

1. Source or configuration shows that one of those algorithms establishes or wraps the data key or directly encrypts the data.
2. An adversary can obtain the ciphertext and any corresponding material needed for later decryption, such as the public handshake, recipient public key, or wrapped data key.
3. The data has an evidenced long-term confidentiality need. Use a documented requirement, data classification, or supported lifecycle evidence to explain what needs protection and for how long. An archive or retention period alone only shows how long a copy is kept.

The usual places are TLS, QUIC, IKE, SSH, and other transport handshakes; end-to-end encryption; and encrypted backups, archives, and long-term field or object encryption. A hybrid that already includes ML-KEM on that path is not a row. Apply the same three criteria to any classical-only fallback this path still accepts. Name the fallback in the resulting row.

For plausible exposure, use `Gap` to name the specific missing fact, such as the negotiated group, access to the relevant ciphertext or key material, or the required confidentiality period. Omit a row for public data or data with a known short confidentiality period. Use repository evidence for the negotiated group and keep gaps outside the finding records.

Prefer the hybrid key exchange the existing TLS stack, library, mesh, or terminator already implements. The widely deployed TLS 1.3 hybrid is X25519 with ML-KEM-768, negotiated as X25519MLKEM768. ML-KEM is [FIPS 203](https://csrc.nist.gov/pubs/fips/203/final). [NIST IR 8547](https://doi.org/10.6028/NIST.IR.8547) (October 2026) recommends ML-KEM-768 as the default parameter set. Do not implement ML-KEM in application code, and do not concatenate shared secrets by hand. Use the combiner that the stack already documents. Re-encrypting new data does not make a harvested copy secret; say so when rotation is the remedy. Do not disable the classical exchange until the clients that must connect already accept the hybrid. FN-DSA and HQC were not finished standards on 2026-12-03. Do not target either one, and do not delay a migration that ML-KEM, ML-DSA, or SLH-DSA already covers.

## Signatures and PKI

RSA signatures, DSA, ECDSA, and EdDSA (including Ed25519 and Ed448) are quantum-vulnerable signature algorithms. Assess future forgery in this section and reserve `HNDL` for confidentiality.

Write a `Signatures` row when evidence shows long-term verifier trust in an in-scope quantum-vulnerable signature, signing key, certificate, or trust anchor. Check code signing, firmware, document archives, pinned trust anchors, and long-lived machine credentials. For a 15-minute RS256 or ES256 access token, check how long verifiers will accept newly issued tokens under the same signing key or trust anchor. Write a row when that trust is long-lived, even if the key is used only for those tokens.

For plausible exposure with an unknown trust duration, write a `Gap` that names the missing fact, such as the verifier's key retirement policy. Omit a row when verifier trust is known to be short-lived. Apply these criteria to TLS certificates and prioritize key establishment when long-term confidentiality is at stake.

The migration is cryptographic agility first: an algorithm identifier, a second key, and a verifier that can change algorithms without a flag day. The signature standards to move toward are ML-DSA ([FIPS 204](https://csrc.nist.gov/pubs/fips/204/final)) and SLH-DSA ([FIPS 205](https://csrc.nist.gov/pubs/fips/205/final)). Do not implement either in application code. Do not replace the key-establishment work with a certificate swap and call that the urgent fix.

NIST IR 8547 deprecates quantum-vulnerable public-key algorithms after 2030 and disallows them under NIST guidelines after 2035. Federal high-value systems have earlier dates: post-quantum key establishment by 2030-12-31 and post-quantum signatures by 2031-12-31. Those dates order the work. They are not a severity and not a finding.

## Hashes

MD5 and SHA-1 are classically broken for collision resistance. The replacement is SHA-256 or SHA-3, or SHA-384 or SHA-512 when the profile requires it. It is not a post-quantum algorithm. Judge a security-sensitive use with the finding standard, and keep it out of the Quantum-readiness section:

- a password hash, when an attacker can use it now (the replacement is a password hashing function such as Argon2, scrypt, or bcrypt; SHA-256 is not a password hash)
- a signature hash, a certificate fingerprint, or an integrity check over attacker-influenced data, when the collision changes what a verifier accepts
- an HMAC or a token MAC that protects a trust boundary (HMAC-MD5 and HMAC-SHA-1 are not broken by the MD5 and SHA-1 collision attacks; call this a classical migration to HMAC-SHA-256, not a confirmed collision break)

A hash used only as a cache key, an ETag, a shard key, or a non-security deduplication id is not a finding and not a transition row.

## Symmetric encryption

AES-128 is not this problem. NIST places it in Category 1 and does not require a post-quantum migration off approved symmetric primitives that already provide 128 bits of classical security. Grover's algorithm is a quadratic speedup against key search. It does not place AES-128 in the same class as RSA or elliptic-curve key agreement. Do not report AES-128 by itself.

AES-256 is the preference for long-term secrets when the repository itself requires CNSA 2.0 or an equivalent 256-bit symmetric profile. Mention that preference in the Quantum-readiness section only in that case, still without a verdict. CNSA 2.0 also prefers ML-KEM-1024 and ML-DSA-87 for national-security systems. Do not report ML-KEM-768 for failing that profile unless the repository requires it.

Classical misuse of a symmetric primitive stays a finding when the abuse path works now. That includes ECB, unauthenticated encryption where integrity matters, a static IV, and nonce reuse. Leave those in `findings.json`.

## What to write

If this file was skipped, do not add a section. Say that quantum-readiness was not in scope. Quick says that in the conversation only when the user asked about cryptography and the diff had none of these surfaces; otherwise it stays silent. Review and audit put that clause in what was not checked.

If this file was applied, quick states the result in the conversation and does not write a file. Review and audit add one `## Quantum-readiness` section to `security-summary.md`, after the findings derived from the validated JSON. The section is not a finding. Use one of these shapes:

- `Nothing to report.` Name the surface that was checked and the reason it produced no row, such as a hybrid that already includes ML-KEM.
- Rows, each one sentence, using these labels only: `HNDL`, `Signatures`, `Dismissed`, and `Gap`. `Dismissed` records a present use that this file tells you not to treat as exposure, such as AES-128, a cache-key hash, or a hybrid that already includes ML-KEM.

Do not copy these rows into `findings.json`, the coverage ledger, or a verdict.
