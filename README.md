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

```python
from hum import Machine, serve_machine, call_remote

def fetch_signal(channel: str, limit: int = 3):
    """Fetch recent signal from a channel."""
    return [f"{channel}:{i}" for i in range(limit)]

mac = Machine("mac", base=16)
mac.register_tool(fetch_signal)
server, port = serve_machine(mac)          # HTTP transport

fedora = Machine("fedora", base=9)
reply = call_remote(fedora, f"http://127.0.0.1:{port}",
                    "fetch_signal", {"channel": "ante", "limit": 2})
print(reply["result"])                     # ['ante:0', 'ante:1']
```

Run a machine: `python3 run_machine.py <name> <bind_ip> <port>`
Tests: `python3 -m unittest test_hum` (29 tests)

## Roadmap

See ROADMAP-to-every-machine.md. Charge: every machine conversing
in Hum by end of 2027.

## Name note

This Hum (2026, O.G. Interwebs / ANTE) is distinct from earlier
unrelated projects using the name, including Cornell's Hum staged
programming language and bioinformatics tools. Package name: `og-hum`.
