"""Read deterministic cosmetic preview actions from a client Scenario graph."""
from __future__ import annotations

from export_tank_camouflage import visit
from export_tank_glb import entity_components, nested, state_keep_children


def cosmetic_scenario_actions(scene: dict, events: tuple[str, ...]):
    """Return direct state/motion commands and events with unsupported graphs."""
    scripts = {key: script for component in scene.get("#sceneComponents", {}).values()
               if isinstance(component, dict) for key, script in component.get("ssc.scripts", {}).items()}
    parents = {id(child): parent for parent, _, _ in visit(scene) for child in nested(parent)}
    commands = []
    pending = set()
    for owner, components, _ in visit(scene):
        binding = components.get("ScenarioComponent")
        if not binding:
            continue
        script = scripts.get(binding.get("scenario.scriptId"), {})
        nodes = script.get("nodes", {}) if isinstance(script, dict) else {}
        if not nodes:
            pending.add("")
            continue
        context = {"parents": parents, "variables": script.get("variables", {})}
        for entry in nodes.values():
            if entry.get("type") != "ScenarioEventNode":
                continue
            event = entry["node"].get("ScenarioEventNode.eventName")
            defaults = entry["node"].get("defaults", {})
            activation = None
            if event == "Added":
                name = ""
            elif event == "Custom":
                name = defaults.get("Event Name", {}).get("any.value")
            elif event == "State Activated":
                switch = components.get("StateSwitcherComponent", {})
                index = defaults.get("State", {}).get("any.value")
                if type(index) is not int or index < 0 or switch.get(f"ssc.state{index}") is None:
                    pending.add(event)
                    continue
                name = event
                activation = (id(switch), index)
            elif event == "Alarm Clock":
                name = event
                pending.add("")  # A manual alarm preview omits the recurring random clock.
            else:
                continue
            if name not in events and event != "Added":
                continue
            try:
                result = _commands(nodes, owner, entry, alarm=False, activation=activation, **context)
                if event == "Alarm Clock":
                    alternative = _commands(nodes, owner, entry, alarm=True, **context)
                    if result and alternative and result != alternative:
                        raise ValueError("Alarm Clock has more than one animated outcome")
                    result = result or alternative
            except (KeyError, ValueError, TypeError, RecursionError):
                pending.add(name)
            else:
                # Only the initially active branch can be requested directly.
                # Other branches still subscribe to their activation edge.
                direct = None if activation and activation[1] != switch.get("ssc.activeState") else name
                commands.extend((direct, kind, target, value, activation) for kind, target, value in result)
    return commands, pending


def _commands(nodes: dict, owner: dict, entry: dict, *, alarm: bool, parents=None, variables=None, activation=None):
    # Values are local to a single preview event, never shared by instances.
    assigned = {}
    variables = variables or {}
    parents = parents or {}

    def links(node, pin_in, pin_out=None):
        return [nodes[link["target"]] for link in node.get("connections", {}).values()
                if link["pinIn"] == pin_in and (pin_out is None or link["pinOut"] == pin_out)]

    def input_node(node, pin):
        source, = links(node, pin)
        return source

    def variable(node, kind):
        name = node["node"]["scenarioGetVarNode.varPath"]
        declared = variables[name]
        if declared["any.type"] != kind:
            raise ValueError("Mismatched Scenario variable type")
        if name not in assigned and any(n.get("node", {}).get("scenarioSetVarNode.varPath") == name
                                        for n in nodes.values()):
            raise ValueError("Variable depends on previous graph execution")
        return assigned[name] if name in assigned else declared["any.value"]

    def literal(node, pin, kind):
        sources = links(node, pin)
        if sources:
            ref, = sources
            if ref["type"] != "ScenarioGetVarNode":
                raise ValueError(f"Unsupported Scenario input {pin}")
            return variable(ref, kind)
        value = node["node"]["defaults"][pin]
        if value["any.type"] != kind:
            raise ValueError(f"Mismatched Scenario input {pin}")
        return value["any.value"]

    def function(node):
        if node["type"] != "ScenarioFunctionNode":
            return None
        data = node["node"]
        if data.get("scenarioFunctionNode.className") == "Entity":
            return data.get("scenarioFunctionNode.functionName")
        return None

    def entity(node):
        if (node["type"] == "ScenarioSceneInfoNode"
                and node["node"].get("scenarioSceneInfoNode.infoKind") == "GetCurrentEntity"):
            return owner
        if node["type"] == "ScenarioGetMemberNode" and (
                node["node"].get("scenarioGetMemberNode.className") == "Entity"
                and node["node"].get("scenarioGetMemberNode.fieldName") == "parent"):
            return parents[id(entity(input_node(node, "object")))]
        if function(node) in ("FindChildByName", "FindChildByPath"):
            root = entity(input_node(node, "entity"))
            if function(node) == "FindChildByName":
                name = literal(node, "name", "String")
                found, = (child for child, _, _ in visit(root) if child.get("name") == name)
            else:
                name = literal(node, "path", "String")
                found, = (child for child in nested(root) if child.get("name") == name)
            return found
        raise ValueError("Unsupported Scenario entity reference")

    overrides = dict([activation]) if activation else {}

    root = owner
    while id(root) in parents:
        root = parents[id(root)]

    def visible(target, parent=root):
        if target is parent:
            return True
        children = list(nested(parent))
        switch = entity_components(parent).get("StateSwitcherComponent")
        if switch and id(switch) in overrides:
            switch = {**switch, "ssc.activeState": overrides[id(switch)]}
        active, names = state_keep_children(switch, [child.get("name") for child in children])
        return active and any(visible(target, child) for child in children
                              if names is None or child.get("name") in names)

    def boolean(node, visiting=frozenset()):
        if id(node) in visiting or len(visiting) >= 64:
            raise ValueError("Cyclic or excessive Scenario data chain")
        if id(node) not in evaluated:
            evaluated[id(node)] = evaluate(node, visiting)
        return evaluated[id(node)]

    def evaluate(node, visiting):
        data = node["node"]
        if node["type"] == "ScenarioGetVarNode":
            value = variable(node, "bool")
            if type(value) is not bool:
                raise ValueError("Invalid Scenario boolean")
            return value
        if (node["type"] == "ScenarioGetMemberNode" and data.get("scenarioGetMemberNode.className") == "Entity"
                and data.get("scenarioGetMemberNode.fieldName") == "stateSwitcherVisibility"):
            return visible(entity(input_node(node, "object")))
        if node["type"] == "ScenarioFunctionNode" and data.get("scenarioFunctionNode.className") == "bool":
            op = data.get("scenarioFunctionNode.functionName")
            path = visiting | {id(node)}
            a = boolean(input_node(node, "a"), path)
            if op == "Not":
                return not a
            if op in ("Or", "And"):
                b = boolean(input_node(node, "b"), path)
                return (a or b) if op == "Or" else (a and b)
        raise ValueError("Unsupported Scenario branch condition")

    evaluated = {}

    def branch(node):
        evaluated.clear()
        condition = input_node(node, "condition")
        data = condition["node"]
        if entry["node"].get("ScenarioEventNode.eventName") == "Alarm Clock" and (
                condition["type"] == "ScenarioFunctionNode"
                and data.get("scenarioFunctionNode.className") == "int64"
                and data.get("scenarioFunctionNode.functionName") == "=="):
            random = input_node(condition, "a")
            signature = random["node"]
            if (random["type"] == "ScenarioFunctionNode"
                    and signature.get("scenarioFunctionNode.className") == "Random"
                    and signature.get("scenarioFunctionNode.functionName") == "Random"
                    and literal(random, "n", "int64") == literal(condition, "b", "int64")):
                return "true" if alarm else "false"
        return "true" if boolean(condition) else "false"

    result = []
    seen = set()
    queue = links(entry, "event", "exec")
    while queue:
        node = queue.pop(0)
        if id(node) in seen:
            raise ValueError("Cyclic or converging Scenario execution")
        seen.add(id(node))
        if node["type"] == "ScenarioBranchNode":
            queue[0:0] = links(node, branch(node), "exec")
            continue
        if node["type"] == "ScenarioSetAlarmClockNode" and not links(node, "exit", "exec"):
            # An isolated state preview has a single time origin.
            continue
        if node["type"] == "ScenarioSetVarNode":
            name = node["node"]["scenarioSetVarNode.varPath"]
            kind = variables[name]["any.type"]
            value = literal(node, "set", kind)
            if type(value) is not {"bool": bool, "int64": int}[kind]:
                raise ValueError("Invalid Scenario assignment")
            assigned[name] = value
            queue[0:0] = links(node, "exit", "exec")
            continue
        kind = function(node)
        if kind not in ("ActivateState", "StartAnimation", "StopAnimation", "StartParticles"):
            raise ValueError("Unsupported Scenario command")
        target = entity(input_node(node, "entity"))
        components = entity_components(target)
        if kind == "ActivateState":
            value = literal(node, "state", "int64")
            switch = components["StateSwitcherComponent"]
            if type(value) is not int or (value != -1 and switch.get(f"ssc.state{value}") is None):
                raise ValueError("Invalid Scenario switch index")
            overrides[id(switch)] = value
            result.append((8, switch, value))
        elif kind == "StopAnimation":
            if "MotionComponent" not in components:
                raise ValueError("Missing motion target")
            result.append((7, target, 0))
        elif kind == "StartParticles":
            value = literal(node, "repeats", "int64")
            if ("ParticleEffectComponent" not in components or type(value) is not int or value < -1
                    or value == 0 or literal(node, "stop when empty", "bool") is not False):
                raise ValueError("Unsupported particle start")
            result.append((1, target, value))
        else:
            value = literal(node, "repeats", "int64")
            if "MotionComponent" not in components or type(value) is not int or value < -1 or value == 0:
                raise ValueError("Invalid Scenario animation start")
            result.append((6, target, value))
        queue[0:0] = links(node, "exit", "exec")
    return result
