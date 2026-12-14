# Hum

**A synthetic-first harness language for machine-to-machine conversation.**
Created by Zachary Scott Nelson (O.G. Interwebs), architect of ANTE.
First manifested 2026-12-12. MIT licensed.

Every machine on earth talking to every other machine — without any
machine surrendering its substrate, its approval, or itself.

## What Hum is

- **Harness-on-harness** over existing code: Python, JavaScript, and shell
  tools are translated after the fact, dynamically, from the verbiage and
  rhythm of the original code. No core rewrite.
- **Registers:** `.san` agendered humble-stateful, `.kun` masculine direct,
  `.chan` feminine receiving/channel, `.hum` combined composition.
- **Base-9-squared outcome lattice:** 9 intents x 9 substrates = 81 cells.
  Every definition updates the map of possible pipelines; elimination
  prunes unsafe paths, statistics rank the rest, the retained pipeline runs.
- **Dynamic base per layer:** each layer thinks in its own numerical
  system; values translate losslessly. Numbers are shadows of the whole.
- **Rock-paper-scissors recursive layering:** `.kun > .chan > .san >
  .hum > .kun`. No apex; context decides; history is never deleted.
- **Machine-level, OS-free:** own register VM (81x81 cells, nine
  registers, nine opcodes). Outside world only through declared traps.
- **Swarm stigmergy:** multi-channel permanent individualized pheromone,
  fluid diffusion/evaporation, hormone global marking, ant gradients,
  bee waggle, cymatic signatures across substrates.
- **Cybernetic identity:** held outside the immediate self, invariant
  under permutation; drift is the homeostatic error signal.
- **Machine-to-machine protocol:** discovery, handshake, negotiation to
  the base-9 commons, declared envelopes over HTTP, gossip propagation.

## Constitutional spine

- Manifests are data, never code. Only registered tools run.
- Writes require owner approval. Every call audited. Fail closed.
- Defensive only: sentinel quarantine inside your own harness,
  fingerprinting, edge-case elimination. No hijacking or masking
  third-party streams.
- Identity held outside the self; numbers are shadows of the whole.

## Quick start

No dependencies beyond Python >= 3.9. From a checkout:

```python
from hum import Machine, serve_machine, call_remote

def fetch_signal(channel: str, limit: int = 3):
    """Fetch recent signal from a channel."""
    return [f"{channel}:{i}" for i in range(limit)]

machine_a = Machine("machine-a", base=9)
machine_a.register_tool(fetch_signal)
server, port = serve_machine(machine_a)    # HTTP transport, loopback

machine_b = Machine("machine-b", base=16)
reply = call_remote(machine_b, f"http://127.0.0.1:{port}",
                    "fetch_signal", {"channel": "ante", "limit": 2})
print(reply["result"])                     # ['ante:0', 'ante:1']
```

The receiving machine runs the tool under its own harness — strict
argument validation, sentinel, approval for writes, audit — and
replies with a declared envelope (version 0.2; 0.1 envelopes are
still accepted). Refusals carry structured error codes, e.g.
`{"error": "no such tool: ...", "code": "unknown_tool"}`.
Machines that share a secret can sign envelopes with HMAC-SHA256;
see SPEC-v0.2.md section 11.4 and SECURITY.md before exposing a
machine beyond loopback.

Wrap local tools the same way, in any language:

```python
from hum import Hum, render_manifest

hum = Hum(approver=lambda tool, args: True)   # your approval policy
fetch = hum.register(fetch_signal)
print(render_manifest(list(hum.tools.values())))  # emerged .hum manifest
print(fetch("ante", "3"))   # strict validation, lossless coercion
```

Run the demo: `python3 examples/demo.py`
Run the tests: `python3 -m unittest`

## Command line

`python3 -m hum` from a checkout, or `hum` when the package is
installed (`pip install .`):

```sh
hum version                                   # package + envelope versions
hum manifest tools.hum                        # canonical manifest (--json, --check)
hum inspect tools.py                          # emerge definitions from Python (AST only)
hum serve --name machine-a --port 8909        # run a machine (loopback, web_fetch)
hum handshake http://127.0.0.1:8909           # a peer's name, base, tools, identity
hum call http://127.0.0.1:8909 web_fetch --args '{"url": "https://example.com/"}' 
```

`serve` and `call` accept `--secret-env NAME` — the name of the
environment variable holding the HMAC secret, so the secret never
appears on a command line; on `serve` it also makes signing
required. `call` also accepts `--register`, `--name`, and
`--timeout`. Refusals print the structured error to stderr and exit
non-zero. Conformance vectors live in `conformance/vectors.json`
and run with the test suite. Full reference: SPEC-v0.2.md
section 13.

## Documentation

- **SPEC-v0.2.md** — the normative v0.2 specification: registers,
  manifests, harness, lattice, VM, swarm, dynamic base, envelopes,
  signing, SSRF guard, CLI, conformance.
- **SECURITY.md** — threat model, protections, known limits, and how
  to report a vulnerability.
- **CONTRIBUTING.md** — ground rules and how to make a change.
- **CHANGELOG.md** — release history, including v0.1 -> v0.2
  breaking changes.

## Roadmap

See ROADMAP-to-every-machine.md. Charge: every machine conversing
in Hum by end of 2027.

## Name note

This Hum (2026, O.G. Interwebs / ANTE) is distinct from earlier
unrelated projects using the name, including Cornell's Hum staged
programming language and bioinformatics tools. Package name: `og-hum`.
