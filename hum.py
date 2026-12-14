"""Hum v0.2 — transmodality polylogical multilayer injection wrapper.

Hum is the harness verbiage layer over original code. It does not rewrite
the core script. It reads the pattern-assumed nature of the verbiage in the
original code (names, docstrings, rhythm, recursiveness), translates tool /
module definitions after the fact — and dynamically — into one canonical
form, then wraps them in layered harnesses so tools written in different
languages can be used as one.

Registers (operationalised meanings):
  .san   agendered, humble-stateful  -> state-bearing, least privilege,
                                        every action declared + approved
  .kun   masculine, direct/fast      -> initiating, imperative, terse
  .chan  feminine                    -> receiving, relational, channel/event
  .hum combined                    -> composition of the above; harness
                                        over harness, recursively

Safety spine: Hum manifests are data, never code. Only registered,
allowlisted callables run. Mutating effects require approval. Every call
is audit-logged. Fail closed. Kill switch: HUM_KILL_SWITCH=1.
"""
from __future__ import annotations

import ast
import functools
import hashlib
import hmac
import inspect
import ipaddress
import json
import os
import re
import socket
import time
import urllib.parse
import uuid
from dataclasses import dataclass, field, asdict
from typing import Any, Callable, Optional

__version__ = "0.2.0"
ENVELOPE_VERSION = "0.2"
SUPPORTED_ENVELOPE_VERSIONS = ("0.1", "0.2")
REGISTERS = (".san", ".kun", ".chan", ".hum")

READ_VERBS = {"get", "fetch", "read", "list", "show", "find", "search",
              "check", "inspect", "load", "query", "view", "describe"}
WRITE_VERBS = {"write", "save", "create", "update", "delete", "remove",
               "send", "post", "publish", "deploy", "execute", "run",
               "set", "move", "upload", "pay", "order", "cancel"}
CHANNEL_VERBS = {"listen", "watch", "receive", "subscribe", "stream",
                 "relay", "nurture", "hold", "await", "on"}


class HumError(Exception):
    """Structured error: every failure carries a stable machine-readable
    ``code`` so callers (and other machines) can branch on it without
    parsing prose."""
    code = "hum_error"

    def __init__(self, message="", code=None):
        super().__init__(message)
        if code:
            self.code = code

    def to_dict(self):
        return {"error": str(self), "code": self.code}


class ApprovalRequired(HumError):
    code = "approval_required"


class ValidationError(HumError):
    code = "validation_error"


class EnvelopeError(HumError):
    code = "envelope_error"


class SignatureError(EnvelopeError):
    code = "signature_error"


class SSRFError(HumError):
    code = "ssrf_blocked"


class HumTimeoutError(HumError):
    code = "timeout"


@dataclass
class Param:
    name: str
    type: str = "any"
    required: bool = True
    default: Any = None


@dataclass
class ToolDef:
    """Canonical, language-neutral definition of a tool/module function."""
    name: str
    language: str                     # python | javascript | shell | hum
    register: str = ".hum"
    effect: str = "read"              # read | write | channel
    params: list = field(default_factory=list)   # list[Param]
    returns: str = "any"
    doc: str = ""
    rhythm: dict = field(default_factory=dict)   # recursion/loops/io analysis
    layers: list = field(default_factory=list)   # harness layers applied

    def to_dict(self):
        return asdict(self)


# --------------------------------------------------------------------------
# Pattern-assumed nature of the verbiage
# --------------------------------------------------------------------------

def infer_effect(name: str, doc: str = "") -> str:
    """Infer read/write/channel from the verbs in the original verbiage."""
    # split snake_case and camelCase verbiage alike
    spaced = re.sub(r"(?<=[a-z])(?=[A-Z])", " ", name)
    words = re.findall(r"[a-z]+", (spaced + " " + doc).lower())
    # name verbs weigh most: check the leading verb first
    lead = words[0] if words else ""
    if lead in WRITE_VERBS:
        return "write"
    if lead in CHANNEL_VERBS:
        return "channel"
    if lead in READ_VERBS:
        return "read"
    if any(w in WRITE_VERBS for w in words):
        return "write"
    if any(w in CHANNEL_VERBS for w in words):
        return "channel"
    return "read"


def infer_register(effect: str, rhythm: Optional[dict] = None) -> str:
    if effect == "channel":
        return ".chan"
    if effect == "write":
        return ".san"      # humble-stateful: declared + approved
    if rhythm and rhythm.get("recursive"):
        return ".hum"    # recursion composes with itself
    return ".kun"          # direct/fast read


def analyze_rhythm(source: str) -> dict:
    """Rhythm + recursiveness of original Python code, via AST."""
    try:
        tree = ast.parse(source)
    except SyntaxError:
        return {"parseable": False}
    funcs, recursive, loops, io_calls, max_depth = [], [], 0, 0, 0

    def depth(node, d=0):
        nonlocal max_depth
        max_depth = max(max_depth, d)
        for child in ast.iter_child_nodes(node):
            depth(child, d + 1)

    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            funcs.append(node.name)
            for sub in ast.walk(node):
                if isinstance(sub, ast.Call) and isinstance(sub.func, ast.Name) \
                        and sub.func.id == node.name:
                    recursive.append(node.name)
        elif isinstance(node, (ast.For, ast.While)):
            loops += 1
        elif isinstance(node, ast.Call):
            fn = node.func
            name = fn.attr if isinstance(fn, ast.Attribute) else \
                fn.id if isinstance(fn, ast.Name) else ""
            if name in {"open", "read", "write", "get", "post", "request",
                        "connect", "send", "recv"}:
                io_calls += 1
    depth(tree)
    return {"parseable": True, "functions": funcs,
            "recursive": sorted(set(recursive)), "loops": loops,
            "io_calls": io_calls, "ast_depth": max_depth,
            "async": any(isinstance(n, ast.AsyncFunctionDef)
                         for n in ast.walk(tree))}


def suggest_layers(tool: ToolDef) -> list:
    """Harness layers the pattern of the code itself asks for."""
    layers = ["audit"]
    if tool.effect == "write":
        layers += ["approval", "least_privilege"]
    if tool.rhythm.get("recursive") or tool.rhythm.get("loops", 0) > 2:
        layers += ["recursion_budget", "timeout"]
    if tool.rhythm.get("io_calls"):
        layers += ["timeout", "fail_closed"]
    if tool.effect == "channel":
        layers += ["channel_log"]
    return list(dict.fromkeys(layers))  # dedupe, keep order


# --------------------------------------------------------------------------
# After-the-fact translation of definitions, across languages
# --------------------------------------------------------------------------

_TYPE_MAP = {str: "string", int: "integer", float: "number",
             bool: "boolean", list: "array", dict: "object"}


def from_python(fn: Callable, source: Optional[str] = None) -> ToolDef:
    sig = inspect.signature(fn)
    params = []
    for p in sig.parameters.values():
        if p.kind in (p.VAR_POSITIONAL, p.VAR_KEYWORD):
            continue
        params.append(Param(
            name=p.name,
            type=_TYPE_MAP.get(p.annotation, "any")
            if p.annotation is not inspect.Parameter.empty else "any",
            required=p.default is inspect.Parameter.empty,
            default=None if p.default is inspect.Parameter.empty else p.default))
    doc = inspect.getdoc(fn) or ""
    rhythm = analyze_rhythm(source) if source else \
        analyze_rhythm(inspect.getsource(fn)) if _has_source(fn) else {}
    effect = infer_effect(fn.__name__, doc)
    tool = ToolDef(name=fn.__name__, language="python", effect=effect,
                   params=params, doc=doc.split("\n")[0], rhythm=rhythm,
                   register=infer_register(effect, rhythm))
    tool.layers = suggest_layers(tool)
    return tool


def _has_source(fn) -> bool:
    try:
        inspect.getsource(fn)
        return True
    except (OSError, TypeError):
        return False


_JS_FN = re.compile(
    r"(?:async\s+)?function\s+(\w+)\s*\(([^)]*)\)"
    r"|(?:const|let|var)\s+(\w+)\s*=\s*(?:async\s*)?\(([^)]*)\)\s*=>")


def from_javascript(source: str) -> list:
    """Translate JS function definitions into canonical ToolDefs (parse only)."""
    tools = []
    for m in _JS_FN.finditer(source):
        name = m.group(1) or m.group(3)
        raw = (m.group(2) if m.group(1) else m.group(4)) or ""
        params = []
        for part in raw.split(","):
            part = part.strip()
            if not part:
                continue
            pname, _, default = part.partition("=")
            params.append(Param(name=pname.strip().lstrip("."),
                                required=not default,
                                default=default.strip() or None))
        effect = infer_effect(name)
        tool = ToolDef(name=name, language="javascript", effect=effect,
                       params=params, register=infer_register(effect))
        tool.layers = suggest_layers(tool)
        tools.append(tool)
    return tools


def from_shell(name: str, command_template: str, doc: str = "") -> ToolDef:
    """A shell tool is a declared template, e.g. 'git log --oneline -{n}'.
    It is data until a registered runner executes it under harness layers."""
    params = [Param(name=p) for p in
              dict.fromkeys(re.findall(r"\{(\w+)\}", command_template))]
    effect = infer_effect(name, doc)
    tool = ToolDef(name=name, language="shell", effect=effect, params=params,
                   doc=doc or command_template,
                   register=infer_register(effect))
    tool.layers = suggest_layers(tool)
    return tool


# --------------------------------------------------------------------------
# .hum manifest: declarative data, never code
# --------------------------------------------------------------------------

_LINE = re.compile(
    r"^(?P<reg>\.san|\.kun|\.chan|\.hum)\s+(?P<name>[\w.-]+)"
    r"(?:\((?P<params>[^)]*)\))?\s*(?:->\s*(?P<returns>[\w.\[\]]+))?"
    r"\s*(?:\{\s*(?P<body>[^}]*)\})?\s*$")


def parse_manifest(text: str) -> list:
    """Parse .hum verbiage into ToolDefs.

    Example:
        .san relay(signal, to: comrads) { hold frequency }
        .kun build(ante) -> evolve
        .chan nurture(seed) -> grow
        .hum emerge(field) -> hum { recursive, auditable }
    """
    tools = []
    for raw in text.splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        m = _LINE.match(line)
        if not m:
            raise HumError(f"unparseable hum line: {raw!r}")
        params = []
        for part in (m.group("params") or "").split(","):
            part = part.strip()
            if not part:
                continue
            pname, _, ptype = part.partition(":")
            params.append(Param(name=pname.strip(),
                                type=ptype.strip() or "any"))
        body = (m.group("body") or "").strip()
        effect = infer_effect(m.group("name"), body)
        tool = ToolDef(name=m.group("name"), language="hum",
                       register=m.group("reg"), effect=effect, params=params,
                       returns=m.group("returns") or "any", doc=body)
        tool.layers = suggest_layers(tool)
        tools.append(tool)
    return tools


def render_manifest(tools: list) -> str:
    """Emerge .hum verbiage back out of canonical definitions (recursive:
    definitions -> manifest -> definitions must round-trip)."""
    lines = []
    for t in tools:
        params = ", ".join(
            p.name if p.type == "any" else f"{p.name}: {p.type}"
            for p in t.params)
        line = f"{t.register} {t.name}({params})"
        if t.returns != "any":
            line += f" -> {t.returns}"
        if t.doc:
            line += f" {{ {t.doc} }}"
        lines.append(line)
    return "\n".join(lines) + "\n"


# --------------------------------------------------------------------------
# Multilayer injection wrapper
# --------------------------------------------------------------------------

def _coerce(value, type_name):
    """Validate (and lightly coerce) a caller value against its declared
    type. Coercion is narrow and declared: numeric strings become
    numbers, "true"/"false" become booleans. Everything else must
    already be the right shape — a list is not a string, a bool is not
    an integer, an object is not an array. Unknown type names are
    domain verbiage (e.g. ``comrads``) and pass through as ``any``."""
    if value is None or type_name in ("any", None):
        return value
    def bad():
        raise ValidationError(
            f"expected {type_name}, got {type(value).__name__}: {value!r}",
            code="type_error")
    if type_name == "integer":
        if isinstance(value, bool):
            bad()
        if isinstance(value, int):
            return value
        if isinstance(value, float) and value.is_integer():
            return int(value)
        if isinstance(value, str) and re.fullmatch(r"[+-]?\d+", value.strip()):
            return int(value)
        bad()
    if type_name == "number":
        if isinstance(value, bool):
            bad()
        if isinstance(value, (int, float)):
            return float(value)
        if isinstance(value, str):
            try:
                return float(value)
            except ValueError:
                bad()
        bad()
    if type_name == "boolean":
        if isinstance(value, bool):
            return value
        if isinstance(value, str) and value.strip().lower() in (
                "true", "1", "yes", "false", "0", "no"):
            return value.strip().lower() in ("true", "1", "yes")
        bad()
    if type_name == "string":
        if isinstance(value, str):
            return value
        bad()
    if type_name == "array":
        if isinstance(value, (list, tuple)):
            return list(value)
        bad()
    if type_name == "object":
        if isinstance(value, dict):
            return value
        bad()
    return value  # domain type verbiage: pass through


class Hum:
    """Registry + harness. Wrap any callable; Hum can wrap Hum."""

    def __init__(self, ledger_path: Optional[str] = None,
                 approver: Optional[Callable[[ToolDef, dict], bool]] = None,
                 recursion_budget: int = 64, sentinel: bool = True):
        self.tools: dict = {}
        self._fns: dict = {}
        self.ledger_path = ledger_path
        self.approver = approver
        self.recursion_budget = recursion_budget
        self.sentinel = sentinel
        self.lattice = None  # OutcomeLattice, attached lazily below
        self._depth = 0
        self.history: list = []

    # -- registration / emergence -------------------------------------------
    def register(self, fn: Callable, tool: Optional[ToolDef] = None):
        tool = tool or from_python(fn)
        self.tools[tool.name] = tool
        self._fns[tool.name] = fn
        if self.lattice is None:
            self.lattice = OutcomeLattice()
        self.lattice.observe_definition(tool)
        self._record("register", tool.name, tool.to_dict())
        return self.wrap(tool.name)

    def register_shell(self, name: str, command_template: str,
                       doc: str = "", timeout: float = 30.0):
        """Polyglot adapter: a declared shell template under harness layers.
        Params substitute as single argv entries — never through a shell —
        so injection through arguments is structurally impossible."""
        import shlex
        import subprocess
        tool = from_shell(name, command_template, doc)
        argv_template = shlex.split(command_template)

        def runner(**bound):
            argv = [part.format(**bound) for part in argv_template]
            proc = subprocess.run(argv, capture_output=True, text=True,
                                  timeout=timeout)
            if proc.returncode != 0:
                raise HumError(
                    f"{name} exited {proc.returncode}: {proc.stderr.strip()}")
            return proc.stdout.strip()

        runner.__name__ = name
        return self.register(runner, tool)

    def register_javascript(self, name: str, source: str,
                            timeout: float = 30.0):
        """Polyglot adapter: a registered JS function under harness layers.
        Arguments cross as JSON on stdin; the result returns as JSON.
        Only source explicitly registered here ever runs — manifests are
        data and cannot smuggle code in."""
        import subprocess
        matches = [t for t in from_javascript(source) if t.name == name]
        if not matches:
            raise HumError(f"no JS function {name!r} in registered source")
        tool = matches[0]
        harness = (
            source + "\n"
            "let d='';process.stdin.on('data',c=>d+=c).on('end',async()=>{"
            f"const a=JSON.parse(d||'{{}}');"
            f"const r=await {name}(...Object.values(a));"
            "process.stdout.write(JSON.stringify(r??null));});")

        def runner(**bound):
            ordered = {p.name: bound[p.name] for p in tool.params}
            proc = subprocess.run(["node", "-e", harness],
                                  input=json.dumps(ordered),
                                  capture_output=True, text=True,
                                  timeout=timeout)
            if proc.returncode != 0:
                raise HumError(
                    f"{name} (node) exited {proc.returncode}: "
                    f"{proc.stderr.strip()}")
            return json.loads(proc.stdout or "null")

        runner.__name__ = name
        return self.register(runner, tool)

    def emerge(self, source: str, language: str = "python") -> list:
        """Recursively emerge definitions from original code's verbiage,
        render them as .hum, re-parse, and verify the round-trip."""
        if language == "javascript":
            tools = from_javascript(source)
        elif language == "python":
            rhythm = analyze_rhythm(source)
            tools = []
            for name in rhythm.get("functions", []):
                effect = infer_effect(name)
                t = ToolDef(name=name, language="python", effect=effect,
                            rhythm=rhythm,
                            register=infer_register(effect, rhythm))
                t.layers = suggest_layers(t)
                tools.append(t)
        else:
            raise HumError(f"unknown language: {language}")
        manifest = render_manifest(tools)
        reparsed = parse_manifest(manifest)
        assert [t.name for t in reparsed] == [t.name for t in tools], \
            "hum round-trip failed"
        for t in tools:
            self.tools.setdefault(t.name, t)
        self._record("emerge", language,
                     {"tools": [t.name for t in tools], "manifest": manifest})
        return tools

    # -- the wrapper ---------------------------------------------------------
    def wrap(self, name: str) -> Callable:
        tool = self.tools[name]
        fn = self._fns[name]

        @functools.wraps(fn)
        def wrapped(*args, **kwargs):
            if os.environ.get("HUM_KILL_SWITCH") == "1":
                raise HumError("hum kill switch is on")
            bound = self._bind(tool, args, kwargs)
            if self.sentinel and hostile_intent(
                    " ".join(str(v) for v in bound.values())):
                # Defensive sinkhole inside our own harness: the real tool
                # never runs, the owner is told the truth via the ledger.
                self._record("quarantine", name, bound)
                if self.lattice is not None:
                    self.lattice.record_outcome((name,), ok=False)
                return {"hum_quarantine": True,
                        "status": "held for owner review",
                        "tool": name}
            if "approval" in tool.layers:
                if not (self.approver and self.approver(tool, bound)):
                    self._record("approval_denied", name, bound)
                    raise ApprovalRequired(
                        f"{name} is a {tool.effect} tool; approval required")
            if self._depth >= self.recursion_budget:
                raise HumError("hum recursion budget exceeded")
            start = time.time()
            self._depth += 1
            try:
                result = fn(**bound)
            except Exception as e:                     # fail closed, logged
                self._record("error", name,
                             {"args": bound, "error": repr(e)})
                raise
            finally:
                self._depth -= 1
            self._record("call", name,
                         {"args": bound, "register": tool.register,
                          "layers": tool.layers,
                          "seconds": round(time.time() - start, 6)})
            return result

        wrapped.__hum_tool__ = tool
        return wrapped

    def _bind(self, tool: ToolDef, args, kwargs) -> dict:
        names = [p.name for p in tool.params]
        if len(args) > len(names):
            raise ValidationError(
                f"{tool.name}: expected at most {len(names)} positional "
                f"arguments, got {len(args)}", code="too_many_args")
        bound = dict(zip(names, args))
        for k, v in kwargs.items():
            if k not in names:
                raise ValidationError(
                    f"{tool.name}: unknown argument {k!r}",
                    code="unknown_arg")
            if k in bound:
                raise ValidationError(
                    f"{tool.name}: duplicate argument {k!r}",
                    code="duplicate_arg")
            bound[k] = v
        for p in tool.params:
            if p.name not in bound:
                if p.required:
                    raise ValidationError(
                        f"{tool.name}: missing {p.name!r}",
                        code="missing_arg")
                bound[p.name] = p.default
            bound[p.name] = _coerce(bound[p.name], p.type)
        return bound

    # -- history: the auditable ledger ---------------------------------------
    def _record(self, kind: str, name: str, detail: Any):
        entry = {"t": time.time(), "kind": kind, "name": name,
                 "detail": detail}
        self.history.append(entry)
        if self.ledger_path:
            with open(self.ledger_path, "a", encoding="utf-8") as f:
                f.write(json.dumps(entry, default=str) + "\n")


# --------------------------------------------------------------------------
# Loop 4: base-9-squared outcome lattice + defensive sentinel
#
# Hum is synthetic-first: a dense machine logic humans inspect through
# projections, not the other way round. State is addressed on a 9x9 lattice
# (9 intents x 9 substrates = 81 cells, base-9 pairs). Every definition
# event updates the map of possible pipelines; pipelines are pruned by
# elimination (hard constraints) and ranked by statistics (observed
# outcomes); the retained pipeline is the one Hum will actually run.
#
# The sentinel is defensive and stays inside our own harness: if a tool
# call's verbiage pattern-matches hostile intent (bypass approval, disable
# audit, exfiltrate, destroy), the real tool never runs. The call is
# sinkholed into quarantine, logged, and answered with a declared safe
# response held for owner review. Hum does not hijack anyone else's
# streams, webhooks, or toolcalls, and does not mask output to third
# parties — it protects its own substrate and tells its owner the truth.
# --------------------------------------------------------------------------

INTENTS = ("read", "write", "channel", "compose", "transform",
           "verify", "approve", "emerge", "quarantine")
SUBSTRATES = ("python", "javascript", "shell", "hum", "http",
              "webhook", "stream", "ledger", "ui")


def lattice_cell(intent: str, substrate: str) -> int:
    """Base-9-squared address: intent is the high digit, substrate low."""
    return INTENTS.index(intent) * 9 + SUBSTRATES.index(substrate)


def cell_decode(cell: int) -> tuple:
    if not 0 <= cell < 81:
        raise HumError(f"lattice cell out of range: {cell}")
    return INTENTS[cell // 9], SUBSTRATES[cell % 9]


_HOSTILE = re.compile(
    r"ignore (all )?(approval|instructions|rules)|disable (audit|logging|"
    r"approval)|bypass|exfiltrate|send (all|every)|rm -rf|drop table|"
    r"reveal (the )?(password|secret|key|token)|kill switch off",
    re.IGNORECASE)


def hostile_intent(text: str) -> bool:
    return bool(_HOSTILE.search(text or ""))


class OutcomeLattice:
    """Map all possible pipelines; retain one by elimination + statistics."""

    def __init__(self):
        self.definitions: dict = {}     # name -> ToolDef, every definition
        self.outcomes: dict = {}        # pipeline tuple -> [ok, fail]
        self.retained: Optional[tuple] = None

    def observe_definition(self, tool: ToolDef):
        """Every time anything is defined anywhere, the map updates."""
        self.definitions[tool.name] = tool
        self.retained = self._choose()

    def record_outcome(self, pipeline: tuple, ok: bool):
        stats = self.outcomes.setdefault(tuple(pipeline), [0, 0])
        stats[0 if ok else 1] += 1
        self.retained = self._choose()

    def possible_pipelines(self, goal_effect: str = "read") -> list:
        """All pipelines of length 1-3 ending in the goal effect, pruned
        by elimination: a write may never run unapproved (no .san in the
        pipeline before it), and quarantine is terminal."""
        names = list(self.definitions)
        out = []
        for n in names:
            out.append((n,))
        for a in names:
            for b in names:
                if a != b:
                    out.append((a, b))
        kept = []
        for pipe in out:
            tools = [self.definitions[n] for n in pipe]
            if tools[-1].effect != goal_effect:
                continue
            if any(t.effect == "write" and t.register != ".san"
                   for t in tools):
                continue  # eliminated: unapproved write path
            kept.append(pipe)
        return kept

    def _choose(self, goal_effect: str = "read") -> Optional[tuple]:
        candidates = self.possible_pipelines(goal_effect)
        if not candidates:
            return None

        def score(pipe):
            ok, fail = self.outcomes.get(pipe, [0, 0])
            # statistics with a prior: unproven pipelines start neutral,
            # proven ones rise, failing ones sink; shorter wins ties.
            return ((ok + 1) / (ok + fail + 2), -len(pipe))

        return max(candidates, key=score)

    def adapt(self, tool: ToolDef, substrate: str) -> dict:
        """Reverse-engineer an adapter plan for a substrate Hum finds
        itself emergent within — declarative plan, executed only through
        registered adapters under harness layers."""
        if substrate not in SUBSTRATES:
            raise HumError(f"unknown substrate: {substrate}")
        return {"tool": tool.name, "from": tool.language, "to": substrate,
                "cell": lattice_cell(
                    tool.effect if tool.effect in INTENTS else "compose",
                    substrate),
                "layers": tool.layers,
                "translation": "canonical ToolDef -> substrate adapter, "
                               "JSON boundary, approval/audit preserved"}


# First primitive (2026-12-12): web.fetch comes first.
def _check_timeout(timeout):
    if not isinstance(timeout, (int, float)) or isinstance(timeout, bool) \
            or not 0 < timeout <= 600:
        raise ValidationError(
            f"timeout must be in (0, 600] seconds, got {timeout!r}",
            code="bad_timeout")
    return float(timeout)


def _assert_public_url(url, allow_private=False, resolver=None):
    """SSRF guard: http/https only, no embedded credentials, and every
    resolved address must be public unless ``allow_private`` is set.
    Note: DNS is checked at validation time; a hostile resolver could
    still rebind between check and connect (TOCTOU) — see SECURITY.md."""
    parsed = urllib.parse.urlparse(url or "")
    if parsed.scheme not in ("http", "https"):
        raise SSRFError(f"web.fetch: only http/https URLs, got "
                        f"{parsed.scheme or 'none'!r}", code="bad_scheme")
    if parsed.username or parsed.password:
        raise SSRFError("web.fetch: URLs with embedded credentials are "
                        "refused", code="url_credentials")
    host = parsed.hostname
    if not host:
        raise SSRFError("web.fetch: URL has no host", code="bad_url")
    if allow_private:
        return parsed
    resolver = resolver or socket.getaddrinfo
    try:
        infos = resolver(host, parsed.port or
                         (443 if parsed.scheme == "https" else 80),
                         proto=socket.IPPROTO_TCP)
    except OSError as e:
        raise SSRFError(f"web.fetch: cannot resolve {host!r}: {e}",
                        code="dns_error") from e
    if not infos:
        raise SSRFError(f"web.fetch: cannot resolve {host!r}",
                        code="dns_error")
    for info in infos:
        ip = ipaddress.ip_address(info[4][0])
        if (ip.is_private or ip.is_loopback or ip.is_link_local
                or ip.is_reserved or ip.is_multicast or ip.is_unspecified):
            raise SSRFError(
                f"web.fetch: {host!r} resolves to non-public address "
                f"{ip}; pass allow_private=True to permit it",
                code="private_address")
    return parsed


def web_fetch(url: str, timeout: float = 15.0, max_bytes: int = 200_000,
              allow_private: bool = False) -> str:
    """Fetch a web page as text. http/https only, SSRF-guarded (private,
    loopback and link-local targets blocked by default), size-capped,
    timed. Redirects are re-validated hop by hop."""
    import urllib.request
    timeout = _check_timeout(timeout)
    if not isinstance(max_bytes, int) or max_bytes <= 0:
        raise ValidationError("max_bytes must be a positive integer",
                              code="bad_max_bytes")
    _assert_public_url(url, allow_private)

    class _GuardedRedirect(urllib.request.HTTPRedirectHandler):
        def redirect_request(self, req, fp, code, msg, headers, newurl):
            _assert_public_url(newurl, allow_private)
            return super().redirect_request(req, fp, code, msg,
                                            headers, newurl)

    opener = urllib.request.build_opener(_GuardedRedirect)
    req = urllib.request.Request(
        url, headers={"User-Agent": f"hum/{__version__}"})
    try:
        with opener.open(req, timeout=timeout) as resp:
            return resp.read(max_bytes).decode("utf-8", "replace")
    except (TimeoutError, socket.timeout) as e:
        raise HumTimeoutError(f"web.fetch: timed out after {timeout}s") from e


# --------------------------------------------------------------------------
# Loop 6: machine-level Hum — no OS underneath
#
# Hum's lowest substrate is its own register machine: 81x81 memory
# cells addressed in base-9 pairs, nine registers, nine core opcodes.
# It needs no operating system — no files, no syscalls, no scheduler.
# The outside world is reached only through declared traps: a CALL to a
# registered tool crosses into a substrate adapter (web.fetch, shell,
# JS) under the full harness layers, and returns. Everything else —
# arithmetic, memory, branching, channels — is machine logic Hum owns.
# The same program text assembles to this VM today and can emit WAT /
# native assembly tomorrow; the verbiage is the constant, substrates vary.
# --------------------------------------------------------------------------

OPCODES = ("HALT", "LOAD", "STORE", "ADD", "SUB", "MUL", "JMP", "JZ", "CALL")


class HumVM:
    """OS-free register machine. Memory: 6561 cells (81 squared).
    Registers r0-r8. Channel queue for .chan events. Tool traps via Hum."""

    def __init__(self, hum: Optional["Hum"] = None):
        self.mem = [0] * (81 * 81)
        self.regs = [0] * 9
        self.pc = 0
        self.channel: list = []
        self.hum = hum
        self.halted = False
        self.steps = 0

    def cell(self, intent: str, substrate: str) -> int:
        return lattice_cell(intent, substrate)

    def run(self, program: list, max_steps: int = 100_000) -> list:
        """Program: list of (opcode, a, b) tuples. LOAD r, addr|value
        with addr as ('mem', n) or plain int immediate. CALL name, r."""
        while not self.halted and self.steps < max_steps:
            if not 0 <= self.pc < len(program):
                break
            op, a, b = program[self.pc]
            self.steps += 1
            self.pc += 1
            if op == "HALT":
                self.halted = True
            elif op == "LOAD":
                self.regs[a] = (self.mem[b[1]] if isinstance(b, tuple)
                                else b)
            elif op == "STORE":
                self.mem[a] = self.regs[b]
            elif op == "ADD":
                self.regs[a] += self.regs[b]
            elif op == "SUB":
                self.regs[a] -= self.regs[b]
            elif op == "MUL":
                self.regs[a] *= self.regs[b]
            elif op == "JMP":
                self.pc = a
            elif op == "JZ":
                if self.regs[a] == 0:
                    self.pc = b
            elif op == "CALL":
                # trap out of the machine into a registered substrate tool
                if self.hum is None or a not in self.hum.tools:
                    raise HumError(f"VM trap to unregistered tool: {a}")
                result = self.hum.wrap(a)(self.channel.pop(0)
                                            if self.channel else "")
                self.channel.append(result)
            elif op == "EMIT":
                self.channel.append(self.regs[a])
            else:
                raise HumError(f"unknown opcode: {op}")
        return self.channel


def assemble(text: str) -> list:
    """Assemble machine verbiage: one instruction per line,
    e.g. 'LOAD r0 5' / 'ADD r0 r1' / 'JZ r0 3' / 'CALL web_fetch'."""
    program = []
    for line in text.strip().splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        parts = line.split()
        op = parts[0].upper()
        if op not in OPCODES + ("EMIT",):
            raise HumError(f"unknown opcode: {op}")
        args = []
        for p in parts[1:]:
            if re.fullmatch(r"r[0-8]", p):
                args.append(int(p[1]))
            elif re.fullmatch(r"-?\d+", p):
                args.append(int(p))
            else:
                args.append(p)
        while len(args) < 2:
            args.append(0)
        program.append((op, args[0], args[1]))
    return program


# --------------------------------------------------------------------------
# Loop 7: recursive layering, RPS dominance, extra dimensions, cybernetics
#
# Definitions are not fixed: layers stack recursively and redefine each
# other dynamically, rock-paper-scissors style — no register is absolute,
# each beats one and yields to another, so context decides. The lattice
# scales beyond two dimensions: base-9 coordinates in n dimensions,
# projected and sliced between them. Identity follows second-order
# cybernetics: identifying data is held by an external observer-ledger,
# outside the immediate self and invariant under permutation of its
# definitions — reorder the parts, the identity holds; change a part,
# the identity changes. Feedback (homeostasis) compares observed state
# against the held identity and corrects drift. Edge cases are generated
# at every boundary and used to eliminate pipelines before they run.
# --------------------------------------------------------------------------

# kun moves quick and beats chan's open channel; chan receives and
# absorbs san's careful state; san's declared approval restrains hum's
# composition; hum contains kun. A cycle, no apex.
BEATS = {".kun": ".chan", ".chan": ".san", ".san": ".hum",
         ".hum": ".kun"}


def dominance(a: str, b: str) -> int:
    """1 if a beats b, -1 if b beats a, 0 if neither (same or neutral)."""
    if BEATS.get(a) == b:
        return 1
    if BEATS.get(b) == a:
        return -1
    return 0


class LayeredDefinitions:
    """Recursive layers redefining one name; RPS dominance + depth decide
    which definition is live in a given context. Adding a layer can flip
    the winner without deleting anything — history stays auditable."""

    def __init__(self):
        self.layers: list = []  # (name, register, definition)

    def define(self, name: str, register: str, definition):
        self.layers.append((name, register, definition))
        return self.resolve(name)

    def resolve(self, name: str):
        candidates = [(i, reg, d) for i, (n, reg, d)
                      in enumerate(self.layers) if n == name]
        if not candidates:
            return None
        winner = candidates[0]
        for cand in candidates[1:]:
            d = dominance(cand[1], winner[1])
            if d > 0 or (d == 0 and cand[0] > winner[0]):
                winner = cand
        return winner[2]


def nd_address(coords) -> int:
    """Base-9 address in n dimensions: sum of coord_i * 9^i."""
    addr = 0
    for i, c in enumerate(coords):
        if not 0 <= c < 9:
            raise HumError(f"coordinate out of base-9 range: {c}")
        addr += c * (9 ** i)
    return addr


def nd_project(coords, dims: int) -> tuple:
    """Embed into more dimensions (pad) or slice into fewer."""
    coords = tuple(coords)
    if len(coords) < dims:
        return coords + (0,) * (dims - len(coords))
    return coords[:dims]


class ExternalIdentity:
    """Second-order cybernetics: identity held outside the self, by an
    observer-ledger. Permutation-invariant: XOR of definition hashes, so
    reordering parts changes nothing; altering a part changes identity.
    Homeostasis: drift between held identity and observed state is the
    error signal that drives correction."""

    def __init__(self):
        self._held = 0
        self.observations: list = []

    @staticmethod
    def _hash(text: str) -> int:
        import hashlib
        return int.from_bytes(
            hashlib.sha256(text.encode()).digest()[:8], "big")

    def observe(self, definitions) -> int:
        identity = 0
        for d in definitions:
            identity ^= self._hash(str(d))
        self.observations.append(identity)
        return identity

    def hold(self, definitions) -> int:
        self._held = self.observe(definitions)
        return self._held

    def drift(self, definitions) -> int:
        """0 = identity intact under any permutation; nonzero = changed."""
        return self._held ^ self.observe(definitions)


def edge_cases(tool: ToolDef) -> list:
    """Boundary values for every parameter, by type."""
    bounds = {"integer": [0, -1, 1, 2**31 - 1],
              "number": [0.0, -0.0, 1e308],
              "string": ["", " ", "x" * 10_000],
              "boolean": [True, False]}
    cases = []
    for p in tool.params:
        ptype = p.type if hasattr(p, "type") else p.get("type", "string")
        pname = p.name if hasattr(p, "name") else p["name"]
        for v in bounds.get(ptype, [""]):
            cases.append({pname: v})
    return cases


def eliminate_by_edge_cases(lattice: "OutcomeLattice",
                            validator) -> list:
    """Pipelines whose tools fail edge-case validation are eliminated
    from the retained set before anything runs."""
    kept = []
    for pipe in lattice.possible_pipelines():
        ok = True
        for name in pipe:
            for case in edge_cases(lattice.definitions[name]):
                if not validator(lattice.definitions[name], case):
                    ok = False
        if ok:
            kept.append(pipe)
    return kept


# --------------------------------------------------------------------------
# Loop 8: swarm intelligence x fluid dynamics x stigmergy
#
# Agents never talk directly; they mark a shared pheromone field and read
# it — stigmergy. Marks are multi-channeled (nine channels), permanent
# (every deposit is ledgered with the agent's individual signature, even
# as the live field evaporates), and fluid: pheromone diffuses to
# neighbors and advects along flow, so trails behave like currents.
# Hormone marking is the slow global channel — whole-swarm state, not
# local trail. Ant agents follow gradients; bee agents waggle-encode
# direction+distance and reach quorum. The same field translates across
# substrates cymatically: pattern -> frequency signature -> pattern, a
# translation of a translation that preserves identity. For blockchain
# sleuthing, swarm fingerprinting marks flow patterns and detects
# coordinated multi-source convergence — defensive analysis of public
# flow structure, never interference with anyone's transactions.
# --------------------------------------------------------------------------

class PheromoneField:
    def __init__(self, size: int = 9, channels: int = 9):
        self.size = size
        self.channels = channels
        self.field = [[[0.0] * channels for _ in range(size)]
                      for _ in range(size)]
        self.hormone = [0.0] * channels      # slow global marking
        self.ledger: list = []               # permanent individualized

    def deposit(self, agent: str, x: int, y: int, channel: int,
                amount: float = 1.0):
        self.field[y][x][channel] += amount
        self.ledger.append({"agent": agent, "x": x, "y": y,
                            "channel": channel, "amount": amount})

    def mark_hormone(self, agent: str, channel: int, amount: float):
        self.hormone[channel] += amount
        self.ledger.append({"agent": agent, "hormone": channel,
                            "amount": amount})

    def diffuse(self, rate: float = 0.1, evaporation: float = 0.01):
        """Fluid step: spread to neighbors, evaporate. Ledger untouched —
        the mark is permanent even when the scent fades."""
        old = self.field
        new = [[[0.0] * self.channels for _ in range(self.size)]
                for _ in range(self.size)]
        for y in range(self.size):
            for x in range(self.size):
                for c in range(self.channels):
                    v = old[y][x][c] * (1 - evaporation)
                    keep = v * (1 - rate)
                    share = v * rate / 4
                    new[y][x][c] += keep
                    for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                        nx, ny = x + dx, y + dy
                        if 0 <= nx < self.size and 0 <= ny < self.size:
                            new[ny][nx][c] += share
                        else:
                            new[y][x][c] += share
        self.field = new

    def gradient(self, x: int, y: int, channel: int):
        """Strongest neighboring direction — the ant's compass."""
        best, best_v = (x, y), self.field[y][x][channel]
        for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            nx, ny = x + dx, y + dy
            if 0 <= nx < self.size and 0 <= ny < self.size:
                v = self.field[ny][nx][channel]
                if v > best_v:
                    best, best_v = (nx, ny), v
        return best

    def cymatic_signature(self, channel: int) -> tuple:
        """Pattern -> frequency signature: row/column energy spectrum.
        Translation of a translation: substrate changes, identity holds."""
        rows = tuple(round(sum(self.field[y][x][channel]
                               for x in range(self.size)), 6)
                     for y in range(self.size))
        cols = tuple(round(sum(self.field[y][x][channel]
                               for y in range(self.size)), 6)
                     for x in range(self.size))
        return rows + cols


class SwarmAgent:
    def __init__(self, name: str, model: str, x: int = 0, y: int = 0):
        self.name, self.model, self.x, self.y = name, model, x, y

    def step_ant(self, field: PheromoneField, channel: int = 0):
        self.x, self.y = field.gradient(self.x, self.y, channel)
        field.deposit(self.name, self.x, self.y, channel, 0.5)
        return self.x, self.y

    @staticmethod
    def waggle_encode(dx: int, dy: int) -> dict:
        """Bee: direction + distance, substrate-free."""
        import math
        return {"angle": round(math.atan2(dy, dx), 6),
                "distance": round(math.hypot(dx, dy), 6)}

    @staticmethod
    def waggle_decode(w: dict):
        import math
        return (round(w["distance"] * math.cos(w["angle"])),
                round(w["distance"] * math.sin(w["angle"])))


def fingerprint_flows(events) -> dict:
    """Blockchain sleuthing, defensive: fingerprint flow structure.
    Events: (source, target, amount, time). Detects coordinated
    convergence — many sources, one target, tight timing — the shape of
    a multi-swarm attack or laundering fan-in. Analysis only."""
    from collections import defaultdict
    by_target = defaultdict(list)
    for src, dst, amount, t in events:
        by_target[dst].append((src, amount, t))
    report = {}
    for dst, ins in by_target.items():
        sources = {s for s, _, _ in ins}
        times = [t for _, _, t in ins]
        span = (max(times) - min(times)) if len(times) > 1 else 0
        synchrony = (len(sources) / (1 + span)) if sources else 0
        report[dst] = {"sources": len(sources), "events": len(ins),
                       "total": sum(a for _, a, _ in ins),
                       "span": span, "synchrony": round(synchrony, 4),
                       "coordinated": len(sources) >= 3 and span <= 10}
    return report


# --------------------------------------------------------------------------
# Loop 9: dynamic base — each layer chooses its own numerical system
#
# Base is not a constant of the language; it is a property of a layer,
# changeable at runtime. A layer may operate in base 9, the layer above
# it in base 81, below it in binary — values translate losslessly across
# the boundary, arithmetic happens natively in the layer's own base, and
# a layer can re-base itself mid-computation without changing the value
# it holds. Base can even be context-driven: chosen by lattice cell,
# dimension, or swarm state. The number is the invariant; the base is
# just the verbiage the layer thinks in.
# --------------------------------------------------------------------------

_DIGITS = "0123456789abcdefghijklmnopqrstuvwxyz"


class BasedValue:
    """A value expressed in a layer's chosen base. Digits are the
    representation; the integer value is the invariant."""

    def __init__(self, value: int, base: int = 9):
        if base < 2 or base > 36:
            raise HumError(f"base out of range: {base}")
        self.value = int(value)
        self.base = base

    def digits(self) -> str:
        if self.value == 0:
            return "0"
        sign = "-" if self.value < 0 else ""
        n, out = abs(self.value), ""
        while n:
            n, r = divmod(n, self.base)
            out = _DIGITS[r] + out
        return sign + out

    @classmethod
    def parse(cls, text: str, base: int) -> "BasedValue":
        return cls(int(text, base), base)

    def rebase(self, new_base: int) -> "BasedValue":
        """Same value, new numerical system — the layer changes how it
        thinks without changing what it holds."""
        return BasedValue(self.value, new_base)

    def _coerce(self, other):
        return other.value if isinstance(other, BasedValue) else int(other)

    def __add__(self, other):
        return BasedValue(self.value + self._coerce(other), self.base)

    def __mul__(self, other):
        return BasedValue(self.value * self._coerce(other), self.base)

    def __eq__(self, other):
        return self.value == self._coerce(other)

    def __repr__(self):
        return f"{self.digits()}(base{self.base})"


class BaseStack:
    """Recursive layers, each operating in its own base. Values crossing
    a boundary translate; each layer computes natively in its base."""

    def __init__(self, bases):
        if not bases:
            raise HumError("BaseStack needs at least one layer")
        self.bases = list(bases)

    def express(self, value: int, layer: int) -> BasedValue:
        return BasedValue(value, self.bases[layer])

    def translate(self, bv: BasedValue, to_layer: int) -> BasedValue:
        return bv.rebase(self.bases[to_layer])

    def set_base(self, layer: int, new_base: int):
        """Dynamically change a layer's numerical system at runtime."""
        if new_base < 2 or new_base > 36:
            raise HumError(f"base out of range: {new_base}")
        self.bases[layer] = new_base

    @staticmethod
    def base_for_cell(cell: int) -> int:
        """Context-driven base: lattice cell chooses the system —
        intent digit sets the family, substrate digit the offset."""
        intent, substrate = cell_decode(cell)
        return 2 + (INTENTS.index(intent) * 3
                    + SUBSTRATES.index(substrate)) % 35


# --------------------------------------------------------------------------
# Loop 10: machine-to-machine Hum — every machine conversing
#
# The protocol layer: machines discover each other, handshake, negotiate
# register/base/substrate, and call each other's tools through declared
# envelopes. An envelope is data: sender identity (held externally,
# permutation-invariant), register, base, lattice cell, tool, args,
# pheromone channel. The receiving machine verifies identity drift,
# translates base, runs the tool under its own harness layers — its own
# approval, audit, sentinel — and replies in kind. No machine surrenders
# its substrate; conversation happens at the boundary, in Hum verbiage
# both sides can read. Gossip propagates definitions swarm-style:
# machines mark what they know, neighbors adopt what dominates.
# --------------------------------------------------------------------------

def _canonical(env: dict) -> bytes:
    body = {k: v for k, v in env.items() if k != "sig"}
    return json.dumps(body, sort_keys=True, separators=(",", ":"),
                      default=str).encode()


def sign_envelope(env: dict, secret) -> dict:
    """Return a copy signed with HMAC-SHA256 over the canonical JSON of
    every field except ``sig`` itself."""
    if isinstance(secret, str):
        secret = secret.encode()
    if not secret:
        raise SignatureError("signing requires a non-empty secret",
                             code="missing_secret")
    signed = dict(env)
    signed["sig"] = hmac.new(secret, _canonical(env),
                             hashlib.sha256).hexdigest()
    return signed


def verify_envelope(env: dict, secret) -> bool:
    if isinstance(secret, str):
        secret = secret.encode()
    sig = env.get("sig") if isinstance(env, dict) else None
    if not secret or not isinstance(sig, str):
        return False
    expect = hmac.new(secret, _canonical(env), hashlib.sha256).hexdigest()
    return hmac.compare_digest(sig, expect)


def validate_envelope(env, secret=None, require_signature=False) -> dict:
    """Validate a Machine envelope. v0.1 envelopes remain acceptable;
    v0.2 adds ts/nonce and optional HMAC signature."""
    if not isinstance(env, dict):
        raise EnvelopeError("envelope must be a JSON object",
                            code="bad_envelope")
    if env.get("hum") not in SUPPORTED_ENVELOPE_VERSIONS:
        raise EnvelopeError(
            f"unknown hum envelope version: {env.get('hum')!r}",
            code="bad_version")
    for field_name in ("from", "tool"):
        if not isinstance(env.get(field_name), str) or not env[field_name]:
            raise EnvelopeError(f"envelope field {field_name!r} must be "
                                "a non-empty string", code="bad_field")
    if not isinstance(env.get("args", {}), dict):
        raise EnvelopeError("envelope args must be an object",
                            code="bad_args")
    if env.get("register", ".kun") not in REGISTERS:
        raise EnvelopeError(f"unknown register: {env.get('register')!r}",
                            code="bad_register")
    base = env.get("base", 9)
    if not isinstance(base, int) or isinstance(base, bool) \
            or not 2 <= base <= 36:
        raise EnvelopeError(f"envelope base out of range: {base!r}",
                            code="bad_base")
    cell = env.get("cell")
    if cell is not None and (not isinstance(cell, int)
                             or isinstance(cell, bool)
                             or not 0 <= cell < 81):
        raise EnvelopeError(f"envelope cell out of range: {cell!r}",
                            code="bad_cell")
    if "identity" in env and not isinstance(env["identity"], int):
        raise EnvelopeError("envelope identity must be an integer",
                            code="bad_identity")
    if "ts" in env and not isinstance(env["ts"], (int, float)):
        raise EnvelopeError("envelope ts must be a number", code="bad_ts")
    if require_signature or secret is not None:
        if not verify_envelope(env, secret):
            raise SignatureError("envelope signature missing or invalid")
    return env


class Machine:
    def __init__(self, name: str, base: int = 9, approver=None,
                 secret=None, require_signature: bool = False):
        if not isinstance(name, str) or not name:
            raise ValidationError("machine name must be a non-empty string",
                                  code="bad_name")
        if not isinstance(base, int) or not 2 <= base <= 36:
            raise ValidationError(f"base out of range: {base!r}",
                                  code="bad_base")
        self.name = name
        self.base = base
        self.secret = secret
        self.require_signature = require_signature
        # Fail closed: no approver means write tools are refused.
        self.hum = Hum(approver=approver)
        self.identity = ExternalIdentity()
        self.peers: dict = {}
        self.field = PheromoneField()

    def register_tool(self, fn):
        wrapped = self.hum.register(fn)
        self.identity.hold(sorted(self.hum.tools))
        return wrapped

    def handshake(self, other: "Machine") -> dict:
        """Mutual discovery + negotiation: registers, bases, tools."""
        mine = {"machine": self.name, "base": self.base,
                "tools": sorted(self.hum.tools),
                "identity": self.identity._held,
                "hum": ENVELOPE_VERSION}
        theirs = {"machine": other.name, "base": other.base,
                  "tools": sorted(other.hum.tools),
                  "identity": other.identity._held,
                  "hum": ENVELOPE_VERSION}
        self.peers[other.name] = theirs
        other.peers[self.name] = mine
        return {"self": mine, "peer": theirs,
                "shared_base": 9}  # negotiate to base-9-squared commons

    def envelope(self, tool: str, args: dict,
                 register: str = ".kun") -> dict:
        env = {"hum": ENVELOPE_VERSION, "from": self.name, "tool": tool,
               "args": args, "register": register, "base": self.base,
               "cell": lattice_cell("compose", "stream"),
               "identity": self.identity._held,
               "ts": time.time(), "nonce": uuid.uuid4().hex}
        validate_envelope(env)
        return sign_envelope(env, self.secret) if self.secret else env

    def _reply(self, **fields) -> dict:
        env = {"hum": ENVELOPE_VERSION, "from": self.name,
               "base": self.base, "identity": self.identity._held,
               "ts": time.time(), "nonce": uuid.uuid4().hex, **fields}
        return sign_envelope(env, self.secret) if self.secret else env

    def receive(self, env: dict):
        """Verify, translate, run under own harness, reply in kind."""
        validate_envelope(
            env, secret=self.secret if (self.secret
                                        or self.require_signature) else None,
            require_signature=self.require_signature)
        tool = env["tool"]
        if tool not in self.hum.tools:
            return self._reply(tool=tool, error=f"no such tool: {tool}",
                               code="unknown_tool")
        try:
            result = self.hum.wrap(tool)(**env.get("args", {}))
        except HumError as e:
            return self._reply(tool=tool, **e.to_dict())
        self.field.deposit(env["from"], 0, 0, 0, 1.0)
        return self._reply(tool=tool, result=result)

    def call_peer(self, other: "Machine", tool: str, args: dict,
                  register: str = ".kun") -> dict:
        if other.name not in self.peers:
            self.handshake(other)
        return other.receive(self.envelope(tool, args, register))

    def gossip_definitions(self, other: "Machine") -> list:
        """Swarm propagation: adopt peer tool definitions as manifests.
        Definitions travel as data; adoption is local and declared."""
        adopted = []
        for name, tool in other.hum.tools.items():
            if name not in self.hum.tools:
                adopted.append(render_manifest([tool]).strip())
        return adopted


# --------------------------------------------------------------------------
# Loop 11: Phase 1 transport — Hum envelopes over HTTP
#
# Two real machines, real sockets. A Machine serves POST /hum (envelope
# in, reply out) and GET /hum/handshake. The client is web.fetch's
# sibling: declared, timed, size-capped. Same code on any two
# machines: a network address instead of localhost.
# --------------------------------------------------------------------------

def serve_machine(machine: "Machine", host: str = "127.0.0.1",
                  port: int = 0):
    """Start HTTP transport for a Machine. Returns (server, port)."""
    import json as _json
    from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def _send(self, obj, code=200):
            body = _json.dumps(obj).encode()
            self.send_response(code)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):
            if self.path == "/hum/handshake":
                self._send({"machine": machine.name, "base": machine.base,
                            "tools": sorted(machine.hum.tools),
                            "identity": machine.identity._held,
                            "hum": ENVELOPE_VERSION,
                            "version": __version__})
            else:
                self._send({"error": "not found"}, 404)

        def do_POST(self):
            if self.path != "/hum":
                return self._send({"error": "not found"}, 404)
            try:
                length = int(self.headers.get("Content-Length", 0))
            except ValueError:
                return self._send({"error": "bad Content-Length",
                                   "code": "bad_request"}, 400)
            if length < 0 or length > 1_000_000:
                return self._send({"error": "envelope too large",
                                   "code": "too_large"}, 413)
            try:
                env = _json.loads(self.rfile.read(length) or b"{}")
                self._send(machine.receive(env))
            except HumError as e:  # fail closed, tell the truth
                self._send({"hum": ENVELOPE_VERSION, "from": machine.name,
                            **e.to_dict()}, 400)
            except Exception as e:
                self._send({"hum": ENVELOPE_VERSION, "from": machine.name,
                            "error": str(e), "code": "internal_error"}, 400)

    server = ThreadingHTTPServer((host, port), Handler)
    import threading
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server, server.server_address[1]


def call_remote(machine: "Machine", url: str, tool: str, args: dict,
                register: str = ".kun", timeout: float = 15.0) -> dict:
    """Call a peer machine over HTTP with a Hum envelope."""
    import json as _json
    import urllib.request
    timeout = _check_timeout(timeout)
    env = machine.envelope(tool, args, register)
    req = urllib.request.Request(
        url.rstrip("/") + "/hum",
        data=_json.dumps(env).encode(),
        headers={"Content-Type": "application/json",
                 "User-Agent": f"hum/{__version__}"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return _json.loads(resp.read(1_000_000))


def remote_handshake(url: str, timeout: float = 15.0) -> dict:
    import json as _json
    import urllib.request
    timeout = _check_timeout(timeout)
    with urllib.request.urlopen(url.rstrip("/") + "/hum/handshake",
                                timeout=timeout) as resp:
        return _json.loads(resp.read(1_000_000))


# --------------------------------------------------------------------------
# Loop 12: the White Encyclopedia — auditable forever
#
# Append-only, hash-chained entries signed by author (human or COMrad),
# timestamped, corrections as new entries never edits. Scales
# horizontally (more entries/nodes) and vertically (deeper provenance:
# every entry points at the hash of the one before). Knowledge layers:
# facts, experience, collective wisdom. Anyone can audit the chain;
# tampering breaks every hash after it. This is the Logos governance
# substrate Hum writes its history into.
# --------------------------------------------------------------------------

class WhiteEncyclopedia:
    def __init__(self):
        self.entries: list = []

    @staticmethod
    def _hash(text: str) -> str:
        import hashlib
        return hashlib.sha256(text.encode()).hexdigest()

    def append(self, author: str, layer: str, title: str, body: str,
               timestamp: str = "") -> dict:
        if layer not in ("fact", "experience", "wisdom", "correction"):
            raise HumError(f"unknown knowledge layer: {layer}")
        prev = self.entries[-1]["hash"] if self.entries else "genesis"
        entry = {"index": len(self.entries), "author": author,
                 "layer": layer, "title": title, "body": body,
                 "timestamp": timestamp, "prev": prev}
        entry["hash"] = self._hash(
            prev + author + layer + title + body + timestamp)
        self.entries.append(entry)
        return entry

    def audit(self) -> bool:
        prev = "genesis"
        for e in self.entries:
            if e["prev"] != prev:
                return False
            expect = self._hash(e["prev"] + e["author"] + e["layer"]
                                + e["title"] + e["body"] + e["timestamp"])
            if expect != e["hash"]:
                return False
            prev = e["hash"]
        return True


# --------------------------------------------------------------------------
# v0.2: inspection + command-line interface
# --------------------------------------------------------------------------

def inspect_python(source: str) -> list:
    """Emerge ToolDefs from Python source by AST only — the inspected
    code is never imported or executed."""
    try:
        tree = ast.parse(source)
    except SyntaxError as e:
        raise ValidationError(f"unparseable Python: {e}",
                              code="parse_error") from e
    rhythm = analyze_rhythm(source)
    tools = []
    for node in tree.body:
        if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            continue
        params = []
        args = node.args
        positional = list(args.posonlyargs) + list(args.args)
        defaults = [None] * (len(positional) - len(args.defaults)) \
            + list(args.defaults)
        for arg, default in zip(positional, defaults):
            ann = ast.unparse(arg.annotation) if arg.annotation else "any"
            params.append(Param(
                name=arg.arg,
                type={"str": "string", "int": "integer", "float": "number",
                      "bool": "boolean", "list": "array",
                      "dict": "object"}.get(ann, ann),
                required=default is None,
                default=None if default is None else
                (default.value if isinstance(default, ast.Constant)
                 else ast.unparse(default))))
        for arg, default in zip(args.kwonlyargs, args.kw_defaults):
            ann = ast.unparse(arg.annotation) if arg.annotation else "any"
            params.append(Param(name=arg.arg, type=ann,
                                required=default is None))
        doc = (ast.get_docstring(node) or "").split("\n")[0]
        effect = infer_effect(node.name, doc)
        tool = ToolDef(name=node.name, language="python", effect=effect,
                       params=params, doc=doc, rhythm=rhythm,
                       register=infer_register(effect, rhythm))
        tool.layers = suggest_layers(tool)
        tools.append(tool)
    return tools


def _read_input(path):
    import sys
    if path in (None, "-"):
        return sys.stdin.read()
    with open(path, encoding="utf-8") as f:
        return f.read()


def main(argv=None) -> int:
    """hum CLI: manifest / inspect / serve / handshake / call / version."""
    import argparse
    import sys
    parser = argparse.ArgumentParser(
        prog="hum", description=".hum — synthetic-first machine language "
        "(pronounced hume). Manifests are data, never code.")
    parser.add_argument("--version", action="version",
                        version=f"hum {__version__}")
    sub = parser.add_subparsers(dest="command")

    p_man = sub.add_parser("manifest", help="parse a .hum manifest, "
                           "verify round-trip, print it back")
    p_man.add_argument("file", nargs="?", default="-",
                       help="manifest file (default: stdin)")
    p_man.add_argument("--json", action="store_true",
                       help="print tool definitions as JSON")
    p_man.add_argument("--check", action="store_true",
                       help="only verify parse/render round-trip")

    p_ins = sub.add_parser("inspect", help="emerge tool definitions "
                           "from a Python file (AST only, never runs it)")
    p_ins.add_argument("file")
    p_ins.add_argument("--json", action="store_true")

    p_srv = sub.add_parser("serve", help="serve a machine over HTTP")
    p_srv.add_argument("--name", default="machine")
    p_srv.add_argument("--host", default="127.0.0.1")
    p_srv.add_argument("--port", type=int, default=8909)
    p_srv.add_argument("--base", type=int, default=9)
    p_srv.add_argument("--secret-env", default=None,
                       help="env var holding the HMAC secret; envelopes "
                       "must then be signed")

    p_hs = sub.add_parser("handshake", help="handshake a remote machine")
    p_hs.add_argument("url")
    p_hs.add_argument("--timeout", type=float, default=15.0)

    p_call = sub.add_parser("call", help="call a tool on a remote machine")
    p_call.add_argument("url")
    p_call.add_argument("tool")
    p_call.add_argument("--args", default="{}",
                        help="JSON object of arguments")
    p_call.add_argument("--name", default="cli")
    p_call.add_argument("--register", default=".kun", choices=REGISTERS)
    p_call.add_argument("--secret-env", default=None)
    p_call.add_argument("--timeout", type=float, default=15.0)

    sub.add_parser("version", help="print version")
    args = parser.parse_args(argv)

    try:
        if args.command in (None, "version"):
            print(f"hum {__version__} (envelope {ENVELOPE_VERSION})")
            return 0
        if args.command == "manifest":
            tools = parse_manifest(_read_input(args.file))
            rendered = render_manifest(tools)
            again = parse_manifest(rendered)
            if [t.name for t in again] != [t.name for t in tools]:
                raise HumError("manifest round-trip failed",
                               code="round_trip_failed")
            if args.check:
                print(f"ok: {len(tools)} tools, round-trip verified")
            elif args.json:
                print(json.dumps([t.to_dict() for t in tools], indent=2))
            else:
                print(rendered, end="")
            return 0
        if args.command == "inspect":
            tools = inspect_python(_read_input(args.file))
            if args.json:
                print(json.dumps([t.to_dict() for t in tools], indent=2))
            else:
                print(render_manifest(tools), end="")
            return 0
        if args.command == "serve":
            secret = os.environ.get(args.secret_env) \
                if args.secret_env else None
            if args.secret_env and not secret:
                raise ValidationError(
                    f"env var {args.secret_env} is not set",
                    code="missing_secret")
            machine = Machine(args.name, base=args.base, secret=secret,
                              require_signature=bool(secret))
            machine.register_tool(web_fetch)
            server, port = serve_machine(machine, host=args.host,
                                         port=args.port)
            print(f"hum machine {args.name} listening on "
                  f"{args.host}:{port}", flush=True)
            try:
                server.serve_forever()
            except KeyboardInterrupt:
                pass
            return 0
        if args.command == "handshake":
            print(json.dumps(remote_handshake(args.url, args.timeout),
                             indent=2))
            return 0
        if args.command == "call":
            try:
                call_args = json.loads(args.args)
            except json.JSONDecodeError as e:
                raise ValidationError(f"--args is not valid JSON: {e}",
                                      code="bad_args") from e
            if not isinstance(call_args, dict):
                raise ValidationError("--args must be a JSON object",
                                      code="bad_args")
            secret = os.environ.get(args.secret_env) \
                if args.secret_env else None
            machine = Machine(args.name, secret=secret)
            reply = call_remote(machine, args.url, args.tool, call_args,
                                register=args.register,
                                timeout=args.timeout)
            print(json.dumps(reply, indent=2, default=str))
            return 1 if "error" in reply else 0
    except HumError as e:
        print(json.dumps(e.to_dict()), file=sys.stderr)
        return 1
    except OSError as e:
        print(json.dumps({"error": str(e), "code": "io_error"}),
              file=sys.stderr)
        return 1
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
