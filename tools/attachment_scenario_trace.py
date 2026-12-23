"""Replay a bound Scenario graph with externally observed events and random results.

No PRNG and no arena-id fallback. Every observation names a scene, owner, entry,
execution ordinal and random node. A failed event commits no state changes.
"""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
import hashlib
from heapq import heappop, heappush
import json
from math import isfinite
from pathlib import Path

from attachment_preview_scenario import _commands
from export_tank_camouflage import visit
from export_tank_glb import entity_components, nested


def _number(x):
    return type(x) in (int, float) and isfinite(x)


def _checked(kind, value):
    valid = {"int64": type(value) is int and -(1 << 63) <= value < (1 << 63),
             "String": type(value) is str, "bool": type(value) is bool, "float32": _number(value),
             "Vector3": isinstance(value, list) and len(value) == 3 and all(map(_number, value))}
    if not valid.get(kind):
        raise ValueError(f"invalid {kind} value")
    return value


class Execution:
    def __init__(self, session, owner, script, event, ordinal, delta):
        self.script = script
        self.session = session
        self.owner = owner
        self.key = (owner, event, ordinal)
        self.delta = delta
        self.variables = script.get("variables", {})
        self.assigned = session.variables.get(owner, {}).copy()
        self._values_read = 0
        self.switches = session.switches.copy()
        self.cache = {}
        self.pending = []
        self.commands = []
        self.draws = []
        self.observations = set()
        self.evaluating = set()
        self.node_ids = {id(node): key for key, node in script["nodes"].items()}

    def remember(self, node, value):
        self.cache[id(node)] = value

    def read(self, node, kind, literal):
        self._values_read += 1
        if self._values_read > 8192:
            raise ValueError("excessive data pin traversal")
        ref = id(node)
        data = node["node"]
        if node["type"] == "ScenarioGetVarNode":
            name = data["scenarioGetVarNode.varPath"]
            var = self.variables[name]
            if var["any.type"] != kind:
                raise ValueError("variable type mismatch")
            return _checked(kind, self.assigned.get(name, var["any.value"]))
        if ref in self.cache:
            return _checked(kind, self.cache[ref])
        if ref in self.evaluating or len(self.evaluating) >= 64:
            raise ValueError("cyclic or excessive expression")
        self.evaluating.add(ref)
        try:
            value = self._expression(node, literal)
            return _checked(kind, value)
        finally:
            self.evaluating.remove(ref)

    def _expression(self, node, literal):
        data = node["node"]
        if node["type"] == "ScenarioEventNode" and data.get("ScenarioEventNode.eventName") == "Engine Tick":
            if self.node_ids[id(node)] != self.key[1] or not _number(self.delta) or self.delta < 0:
                raise ValueError("missing tick delta")
            return self.delta
        if node["type"] != "ScenarioFunctionNode":
            raise ValueError("unresolved data pin")
        command = (data["scenarioFunctionNode.className"], data["scenarioFunctionNode.functionName"])
        def get(pin, kind="int64"):
            return _checked(kind, literal(node, pin, kind))
        if command == ("Random", "Random"):
            key = (*self.key, self.node_ids[id(node)])
            limit = get("n")
            observed = self.session.draws.get(key)
            if observed is None:
                raise ValueError(f"missing random draw {key}, n={limit}")
            n, value = observed
            if n != limit or not 0 <= value <= limit:
                raise ValueError(f"incompatible random draw {key}")
            self.remember(node, value)
            self.draws.append(key)
            return value
        if command == ("int64", "Add"):
            return get("a") + get("b")
        if command == ("int64", "=="):
            return get("a") == get("b")
        if command == ("float32", "=="):
            return get("a", "float32") == get("b", "float32")
        # The host must supply the actual result at this call site. Never
        # substitute a static visibility bit or a neutral vehicle pose.
        if command == ("Entity", "GetVisibility") or (
                command[0] == "TankComponent" and command[1] in ("GetSpeed", "GetGunAngle", "GetTurretAngle")):
            key = (*self.key, self.node_ids[id(node)])
            if key not in self.session.observations:
                raise ValueError(f"missing host result {command[1]} at {key}")
            self.observations.add(key)
            return _checked("bool" if command[0] == "Entity" else "float32", self.session.observations[key])
        if command == ("float32", "Multiply"):
            return get("a", "float32") * get("b", "float32")
        if command == ("String", "Merge"):
            # Only the authored integer postfix form is bound here.
            if get("Suffix", "String") != "":
                raise ValueError("unsupported string merge")
            return get("Separator", "String") + str(get("Postfix"))
        raise ValueError(f"unsupported expression {command}")

    def alarm(self, target, delay):
        if not _number(delay) or delay <= 0:
            raise ValueError("invalid alarm delay")
        self.pending.append((target["id"], "Alarm Clock", None, delay))

    def activate(self, target, value):
        self.pending.append((target["id"], "State Activated", value, 0.))

    def control(self, name, target, node, literal):
        if name == "TriggerCustomEvent":
            self.pending.append((target["id"], "Custom", literal(node, "event name", "String"), 0.))
            return
        if name == "RotateAroundAxis":
            value = [_checked("Vector3", literal(node, "axis", "Vector3")),
                     _checked("float32", literal(node, "angle", "float32"))]
        else:
            if "MotionComponent" not in entity_components(target):
                raise ValueError("missing motion component")
            pin = "speed" if name == "MotionUpdateSpeed" else "timeElapsed"
            value = _checked("float32", literal(node, pin, "float32"))
            if value < 0:
                raise ValueError("negative motion parameter")
        self.commands.append((name, target, value))


class ScenarioSession:
    """One session per source scene and host instance. Rebuild from evidence on rewind."""
    def __init__(self, scene, draws, observations=()):
        self.scripts = {k: v for component in scene["#sceneComponents"].values() if isinstance(component, dict)
                        for k, v in component.get("ssc.scripts", {}).items()}
        self.parents = {}
        self.owners = {}
        self.targets = {}
        self.bindings = {}
        for entity, comps, _ in visit(scene):
            self.parents.update((id(child), entity) for child in nested(entity))
            key = entity["id"]
            if type(key) is not int or key in self.owners:
                raise ValueError("missing or ambiguous entity id")
            self.owners[key] = entity
            self.targets[id(entity)] = key
            if "StateSwitcherComponent" in comps:
                self.targets[id(comps["StateSwitcherComponent"])] = key
            if "ScenarioComponent" in comps:
                self.bindings[key] = self.scripts[comps["ScenarioComponent"]["scenario.scriptId"]]
        self.draws = {}
        for row in draws:
            key = (row["owner"], row["entry"], row["ordinal"], row["node"])
            if (not isinstance(key[1], str) or not isinstance(key[3], str) or key in self.draws
                    or any(type(row[k]) is not int for k in ("owner", "ordinal", "n", "value"))
                    or row["ordinal"] < 0):
                raise ValueError("duplicate or malformed observation")
            self.draws[key] = row["n"], row["value"]
        self.used = set()
        self.observations = {}
        for row in observations:
            key = (row["owner"], row["entry"], row["ordinal"], row["node"])
            if (type(key[0]) is not int or not isinstance(key[1], str) or type(key[2]) is not int
                    or key[2] < 0 or not isinstance(key[3], str) or key in self.observations):
                raise ValueError("duplicate or malformed host result")
            self.observations[key] = row["value"]
        self.readings = set()
        self.ordinals = defaultdict(int)
        self.variables = {}
        self.switches = {}

    def resolve(self, target, event, arg, delay):
        matches = []
        for key, row in self.bindings.get(target, {}).get("nodes", {}).items():
            if row["type"] != "ScenarioEventNode" or row["node"]["ScenarioEventNode.eventName"] != event:
                continue
            pin = {"Custom": "Event Name", "State Activated": "State"}.get(event)
            if pin and row["node"]["defaults"][pin]["any.value"] != arg:
                continue
            matches.append((target, key, delay))
        if event == "Alarm Clock" and len(matches) != 1:
            raise ValueError("missing or ambiguous alarm receiver")
        if event == "Custom" and not matches:
            raise ValueError("unbound custom event")
        return matches

    def run(self, inputs, until):
        if not _number(until) or until < 0 or len(inputs) > 8192:
            raise ValueError("invalid trace interval or input budget")
        queue, results, blocked = [], [], []
        serial = 0
        def enqueue(at, owner, entry, delta=None):
            nonlocal serial
            if (not _number(at) or at < 0 or serial >= 8192
                    or type(owner) is not int or not isinstance(entry, str)):
                raise ValueError("invalid timestamp or event budget")
            if at <= until:
                heappush(queue, (at, serial, owner, entry, delta))
                serial += 1
        for row in inputs:
            enqueue(row["at"], row["owner"], row["entry"], row.get("delta"))
        while queue:
            at, _, owner, key, delta = heappop(queue)
            ordinal = self.ordinals[owner, key]
            self.ordinals[owner, key] += 1
            try:
                script = self.bindings[owner]
                nodes = script["nodes"]
                entry = nodes[key]
                if entry["type"] != "ScenarioEventNode":
                    raise ValueError("invalid entry")
                tx = Execution(self, owner, script, key, ordinal, delta)
                _commands(nodes, self.owners[owner], entry, alarm=False, parents=self.parents,
                          variables=tx.variables, execution=tx)
                following = [item for pending in tx.pending for item in self.resolve(*pending)]
                commands = [(kind, self.targets[id(target)], value) for kind, target, value in tx.commands]
            except (ValueError, TypeError, KeyError, RecursionError) as exc:
                blocked.append(dict(at=at, owner=owner, entry=key, ordinal=ordinal, reason=str(exc)))
                continue
            self.variables[owner] = tx.assigned
            self.switches = tx.switches
            self.used.update(tx.draws)
            self.readings.update(tx.observations)
            results.append(dict(at=at, owner=owner, entry=key, ordinal=ordinal, commands=commands,
                                draws=[dict(node=k[-1], n=self.draws[k][0], value=self.draws[k][1]) for k in tx.draws]))
            for target, name, delay in following:
                enqueue(at + delay, target, name)
        unused = sorted(self.draws.keys() - self.used)
        unused_host = sorted(self.observations.keys() - self.readings)
        return dict(events=results, blocked=blocked, used=len(self.used), unused=unused, unusedHost=unused_host,
                    status="review" if blocked or unused or unused_host else "ok")


def replay(scene_bytes, trace):
    if trace.get("schema") != 1 or trace.get("sceneSha256") != hashlib.sha256(scene_bytes).hexdigest():
        raise ValueError("trace schema or scene digest mismatch")
    session = ScenarioSession(json.loads(scene_bytes), trace.get("draws", ()), trace.get("observations", ()))
    return {"schema": 1, "sceneSha256": trace["sceneSha256"], "until": trace["until"],
            **session.run(trace["events"], trace["until"])}


def audit(directory):
    """Probe each declared entry once in a fresh scene, with no random observations."""
    counts = Counter()
    failures = []
    for path in sorted(directory.rglob("*.sc2.json")):
        scene = json.loads(path.read_bytes())
        counts["scenes"] += 1
        if not any("ScenarioComponent" in c for _, c, _ in visit(scene)):
            continue
        session = ScenarioSession(scene, ())
        counts["bindings"] += len(session.bindings)
        for owner, script in session.bindings.items():
            for key, entry in script["nodes"].items():
                if entry["type"] != "ScenarioEventNode":
                    continue
                host = ScenarioSession(scene, ())
                report = host.run([dict(at=0., owner=owner, entry=key, delta=1 / 60)], 8.)
                counts[report["status"]] += 1
                if report["blocked"]:
                    failures.append(dict(scene=path.relative_to(directory).as_posix(), owner=owner,
                                         entry=key, blocked=report["blocked"]))
    if not counts["bindings"]:
        raise ValueError("No bound Scenario scripts")
    return dict(status="review" if failures else "ok", counts=counts, diagnostics=failures)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("scene", type=Path)
    parser.add_argument("trace", type=Path, nargs="?")
    parser.add_argument("--audit", action="store_true", help="Audit a directory of exported SC2 JSON files")
    args = parser.parse_args()
    if args.audit == (args.trace is not None):
        parser.error("supply a scene and trace, or --audit and the scene folder")
    report = audit(args.scene) if args.audit else replay(args.scene.read_bytes(), json.loads(args.trace.read_bytes()))
    print(json.dumps(report, ensure_ascii=False, indent=2))
    raise SystemExit(0 if report["status"] == "ok" else 2)
