# Security Policy

Hum is a harness for machine-to-machine conversation. Its security
posture is the constitutional spine in SPEC-v0.2.md section 1:
manifests are data, never code; only registered tools run; writes
require owner approval; every call is audited; fail closed; defensive
only. This document states the threat model, the protections v0.2
provides, their known limits, and how to report a problem.

## Reporting a vulnerability

Please report security issues privately to the maintainer,
Zachary Scott Nelson (O.G. Interwebs), before disclosing them
publicly. Include the version (`hum version`), a minimal reproduction,
and the impact you observed. Do not include live secrets, tokens, or
private keys in a report. You can expect an acknowledgment and a fix
or a documented mitigation before any public write-up. There is no bug
bounty; credit is given in the changelog unless you prefer otherwise.

Supported versions: the latest release (currently 0.2.x). Older
versions receive fixes only when the issue also affects the latest
release.

## Threat model

Hum assumes:

- **Peers are not trusted by default.** A remote machine may send
  malformed envelopes, call tools it should not, or try to talk a
  harness into running something its owner never approved.
- **Tool arguments are hostile input.** Whether they arrive from a
  peer envelope, a manifest-driven pipeline, or a model, argument
  values are treated as untrusted until validated.
- **The owner's machine and registered code are trusted.** Hum wraps
  code the owner chose to register; it is not a sandbox for running
  untrusted code. Registering a callable, a shell template, or
  JavaScript source is an act of trust in that code.
- **The network is not trusted.** Envelopes travel over plain HTTP in
  the reference transport; confidentiality and peer authentication
  come from deployment choices (below), not from the envelope format.

Out of scope: protecting a machine whose owner registers malicious
tools, approves malicious writes, or exposes an unsigned machine to an
untrusted network and expects it to be safe anyway.

## Protections in v0.2

### Manifests are data, only registered tools run

Parsing a manifest never evaluates code. Envelopes and gossiped
definitions can only name tools the receiving owner already
registered; anything else is refused with `unknown_tool`. Shell
templates execute as argv with parameters substituted as single argv
entries — never through a shell — so argument injection is
structurally impossible. JavaScript runs only from source the owner
explicitly registered, with arguments crossing as JSON.

### Approval and audit

Tools whose effect is `write` carry the `approval` layer: the owner's
approver must affirm each call, with the exact bound arguments, or the
call is refused (`approval_required`) and the denial is ledgered.
Every registration, call, denial, quarantine, and error is recorded
in the ledger (in memory, plus an optional append-only JSON-lines
file). `HUM_KILL_SWITCH=1` refuses all wrapped calls immediately.

The reference `Machine` fails closed: if the owner supplies no
approver, write tools are refused (`approval_required`). Supply an
approver that reflects your actual policy to enable writes.

### Sentinel quarantine

Argument verbiage matching hostile intent (bypass approval, disable
audit, exfiltrate, reveal secrets, destroy) is sinkholed inside the
owner's own harness: the real tool never runs, the attempt is
ledgered, and the caller gets a declared safe response held for owner
review. This is a defensive tripwire, not a proof: pattern matching
can be evaded by paraphrase and can false-positive on legitimate text.
It complements approval and validation; it does not replace them.
Hum never intercepts, hijacks, or masks third-party traffic.

### Strict argument validation

v0.2 validates every call against the declared parameters before
execution: unknown arguments, missing required arguments, and values
that cannot satisfy their declared type are refused with structured
error codes (`unknown_arg`, `missing_arg`, `duplicate_arg`,
`too_many_args`, `type_error`). A boolean is never accepted as an integer.
Only lossless coercions (for example a numeric string for an integer
parameter) are performed; nothing is silently mangled. See
SPEC-v0.2.md section 6.

### Envelope signing (optional)

Machines that share a secret sign envelopes with HMAC-SHA256 over the
canonical JSON encoding (SPEC-v0.2.md section 11.4). A receiver
configured with a secret (or `require_signature=True`) refuses
unsigned or badly signed envelopes with `signature_error`, compared
in constant time. Signing authenticates the sender as a
holder of the shared secret and detects tampering in transit. It does
**not** encrypt the envelope, and a shared secret does not identify
which holder sent a message. For confidentiality or per-peer
identity, run the transport behind TLS (for example a reverse proxy
or a private overlay network) in addition to signing.

Keep secrets out of manifests, ledgers, envelopes, and source control.
Pass them via configuration, or name the environment variable that
holds one with the CLI's `--secret-env` flag — the secret itself
never appears on a command line. Rotate a secret if a machine is
compromised: rotation is simply configuring the new secret on every
peer.

### SSRF guard in web_fetch

`web_fetch` accepts only `http`/`https` URLs, is timed, and caps the
response size. In v0.2 it also resolves the target host before
connecting and refuses (`private_address`) any address that is private,
loopback, link-local, multicast, reserved, or unspecified — so a peer
or a prompt cannot use a Hum machine as a confused deputy against
loopback services, LAN hosts, or cloud metadata endpoints
(`169.254.0.0/16`). URLs with embedded credentials are refused
(`url_credentials`), and redirects are re-validated hop by hop. Reaching a deliberately
local target requires the explicit `allow_private=True` opt-in at the
call site; there is no global switch.

Known limit: resolution and connection are separate steps, so a
hostile DNS server could in principle rebind between the check and
the connect (TOCTOU). The guard stops the straightforward attacks —
literal private addresses, hostnames resolving privately, redirect
chains into private space. If you need rebinding-proof fetching,
fetch through an egress proxy that enforces address policy at connect
time, and do not register `web_fetch` on machines that also hold
sensitive loopback services unless that risk is acceptable.

### Resource limits

The HTTP transport caps request and response bodies at 1 MB and is
timed on the client side. The harness enforces a recursion budget;
the VM enforces a step budget and can only trap into registered
tools. Shell and JavaScript adapters run under timeouts. These limits
blunt, but do not eliminate, denial-of-service by a peer that is
allowed to call expensive read tools — approval policy and network
placement remain the owner's controls.

## Deployment guidance

- **Loopback by default.** `serve_machine` and `hum serve` bind
  `127.0.0.1` unless told otherwise. Binding a routable interface is
  a deliberate act; pair it with a signing secret and an approver.
- **Sign when peers cross a trust boundary.** Unsigned envelopes are
  for loopback and fully trusted networks only.
- **Approve writes deliberately.** Supply a real approver, or don't
  register write tools on a network-facing machine.
- **Least privilege.** Register the narrowest tools that do the job;
  a read-only machine cannot be talked into writing.
- **Watch the ledger.** Denials and quarantines are recorded precisely
  so the owner can review them. The White Encyclopedia hash chain
  makes after-the-fact tampering with recorded history detectable.
- **Kill switch.** `HUM_KILL_SWITCH=1` stops all wrapped calls
  without unregistering anything — the fastest way to freeze a
  machine you no longer trust.

## What Hum does not do

- It does not sandbox registered code. A registered Python callable
  runs with the process's full privileges.
- It does not encrypt envelopes or authenticate individual peers
  beyond a shared secret (see above).
- It does not defend against an owner who approves a harmful write,
  or against compromise of the host itself.
- The sentinel does not inspect or interfere with any traffic outside
  the owner's own harness, ever.
