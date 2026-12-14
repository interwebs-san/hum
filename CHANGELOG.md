# Changelog

All notable changes to Hum (`og-hum`) are recorded here. The format
follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and
the package uses [Semantic Versioning](https://semver.org/). Envelope
versions are tracked separately from package versions; see
SPEC-v0.2.md section 15.

## [Unreleased]

## [0.2.0] - 2026-12-14

Hardening and protocol release. The harness model is unchanged;
v0.2 makes refusals strict, structured, and verifiable, and gives Hum
a command line and a conformance contract.

### Added

- **Command-line interface.** `python3 -m hum` (or `hum` when
  installed) with subcommands `version`, `manifest`, `inspect`,
  `serve`, `handshake`, and `call`. Secrets are passed by
  environment-variable name (`--secret-env`), never on the command
  line. See SPEC-v0.2.md section 13.
- **Structured error codes.** Every `HumError` carries a stable
  machine-readable `code` (`unknown_tool`, `missing_arg`,
  `approval_required`, `private_address`, and peers; full table in
  SPEC-v0.2.md section 6.2), with subclasses `ValidationError`,
  `EnvelopeError`, `SignatureError`, `SSRFError`, and
  `HumTimeoutError`. Wire error replies now carry the `code` beside
  the `error` message instead of a bare string alone.
- **Optional envelope signing.** Machines configured with a shared
  secret sign envelopes and replies with HMAC-SHA256 over canonical
  JSON; receivers configured with a secret (or
  `require_signature=True`) refuse unsigned or badly signed
  envelopes (`signature_error`). Unsigned operation remains
  available for loopback and trusted networks. Envelopes and replies
  also gain `ts` and `nonce` fields. See SPEC-v0.2.md section 11.4
  and SECURITY.md.
- **SSRF guard in `web_fetch`.** Targets resolving to private,
  loopback, link-local, multicast, reserved, or unspecified
  addresses are refused by default (`private_address`), including
  across redirects; URLs with embedded credentials are refused too.
  Deliberately local fetches opt in explicitly with
  `allow_private=True`.
- **Conformance vectors.** `conformance/vectors.json` is the
  machine-readable contract for manifest round-trips, lattice
  addressing, argument validation, and envelope acceptance/refusal,
  run by the test suite.
- **Documentation.** SPEC-v0.2.md (normative), SECURITY.md, and
  CONTRIBUTING.md; README quickstart and CLI sections rewritten.

### Changed

- **Envelope version 0.2.** Senders emit `"hum": "0.2"`; receivers
  accept both `0.2` and `0.1` and always reply as `0.2`. Malformed
  envelopes (missing fields, wrong types, undeclared register,
  out-of-range cell or base) are refused with the matching
  structured code (`bad_version`, `bad_args`, `bad_register`,
  `bad_cell`, and peers) before any tool lookup.
- **Strict argument validation.** Unknown arguments, duplicate
  arguments, excess positionals, missing required arguments, and
  values that cannot satisfy their declared type are refused before
  execution (`unknown_arg`, `duplicate_arg`, `too_many_args`,
  `missing_arg`, `type_error`). A boolean is no longer accepted as
  an integer, a list is not a string, and a non-integral number is
  not an integer. Lossless coercions from v0.1 (numeric string to
  integer, `true`/`1`/`yes`/`false`/`0`/`no` to boolean) are
  retained.

### Breaking

- Wire error replies gain a `code` field beside the `error` message.
  Peers that treat the whole reply as an error string must update.
- Calls that v0.1 coerced or ignored — undeclared arguments,
  ill-typed values — now fail. This is deliberate: fail closed.
- `web_fetch` to private or loopback targets now fails unless the
  caller passes `allow_private=True`.

## [0.1.0] - 2026-12-12

First manifestation. A synthetic-first harness language for
machine-to-machine conversation, by Zachary Scott Nelson
(O.G. Interwebs).

### Added

- **Registers** `.san` (agendered, humble-stateful), `.kun`
  (masculine, direct/fast), `.chan` (feminine, receiving/channel),
  and `.hum` (combined composition), with effect/register inference
  from the verbiage and rhythm of the original code.
- **Canonical ToolDefs** translated after the fact from Python
  (introspection), JavaScript (parse), shell command templates
  (declared data), and `.hum` manifests, with manifest
  parse/render round-tripping. Manifests are data, never code.
- **Layered harness:** audit always; approval and least-privilege for
  writes; recursion budget and timeout for recursive/loopy code;
  fail-closed and timeout for IO; channel log for `.chan`. Kill
  switch via `HUM_KILL_SWITCH=1`. Hum wraps Hum, recursively.
- **Polyglot execution adapters** under the same layers: shell
  templates as argv substitution (never through a shell) and
  JavaScript via Node with JSON in/out.
- **Base-9-squared outcome lattice:** 9 intents x 9 substrates = 81
  cells; pipelines pruned by elimination (no unapproved write) and
  ranked by observed-outcome statistics. Defensive sentinel
  quarantine of hostile-verbiage calls inside the owner's own
  harness.
- **Machine-level VM:** 81x81 memory cells, nine registers, nine core
  opcodes plus `EMIT`, channel queue, and declared traps into
  registered tools. No OS underneath.
- **Recursive layering** with rock-paper-scissors dominance
  (`.kun > .chan > .san > .hum > .kun`, no apex), n-dimensional
  base-9 addressing, second-order-cybernetic external identity
  (permutation-invariant, drift as error signal), and edge-case
  generation with pipeline elimination.
- **Swarm stigmergy:** multi-channel permanent individualized
  pheromone marks, fluid diffusion/evaporation, hormone global
  marking, ant gradient-following, bee waggle encoding, cymatic
  signatures, and defensive flow fingerprinting.
- **Dynamic base per layer:** values translate losslessly across
  bases 2-36, layers re-base at runtime, base can be chosen by
  lattice cell.
- **Machine-to-machine protocol:** discovery, handshake, negotiation
  to the base-9 commons, declared envelopes (version `0.1`) over
  HTTP (`POST /hum`, `GET /hum/handshake`), receive-side verification
  with execution under the receiver's own harness, and gossip
  definition propagation. First primitive: `web_fetch`.
- **White Encyclopedia:** append-only, hash-chained, author-signed
  entries in fact/experience/wisdom/correction layers; corrections
  are new entries, never edits; full-chain audit.
