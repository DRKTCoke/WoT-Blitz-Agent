"""Read deterministic cosmetic preview actions from a client Scenario graph."""
from __future__ import annotations

from export_tank_camouflage import visit
from export_tank_glb import entity_components, nested, state_keep_children


def cosmetic_scenario_actions(scene: dict, events: tuple[str, ...]):
    """Return direct state/motion commands and events with unsupported graphs."""
    scripts = {key: script for component in scene.get("#sceneComponents", {}).values()
               if isinstance(component, dict) for key, script in component.get("ssc.scripts", {}).items()}
    commands = []
    pending = set()
    for owner, components, _ in visit(scene):
        binding = components.get("ScenarioComponent")
        if not binding:
            continue
        script = scripts.get(binding.get("scenario.scriptId"), {})
        nodes = script.get("nodes", {}) if isinstance(script, dict) else {}
        for entry in nodes.values():
            if entry.get("type") != "ScenarioEventNode":
                continue
            event = entry["node"].get("ScenarioEventNode.eventName")
            defaults = entry["node"].get("defaults", {})
            activation = None
            if event == "Custom":
                name = defaults.get("Event Name", {}).get("any.value")
            elif event == "State Activated":
                switch = components.get("StateSwitcherComponent", {})
                index = defaults.get("State", {}).get("any.value")
                if type(index) is not int or index != switch.get("ssc.activeState"):
                    continue
                name = event
                activation = (id(switch), index)
            elif event == "Alarm Clock":
                name = event
                pending.add("")  # A manual alarm preview omits the recurring random clock.
            else:
                continue
            if name not in events:
                continue
            try:
                result = _commands(nodes, owner, entry, alarm=False)
                if event == "Alarm Clock":
                    alternative = _commands(nodes, owner, entry, alarm=True)
                    if result and alternative and result != alternative:
                        raise ValueError("Alarm Clock has more than one animated outcome")
                    result = result or alternative
            except (KeyError, ValueError, TypeError):
                pending.add(name)
            else:
                commands.extend((name, kind, target, value, activation) for kind, target, value in result)
    return commands, pending


def _commands(nodes: dict, owner: dict, entry: dict, *, alarm: bool):
    def links(node, pin_in, pin_out=None):
        return [nodes[link["target"]] for link in node.get("connections", {}).values()
                if link["pinIn"] == pin_in and (pin_out is None or link["pinOut"] == pin_out)]

    def input_node(node, pin):
        source, = links(node, pin)
        return source

    def literal(node, pin, kind):
        value = node["node"]["defaults"][pin]
        if links(node, pin) or value["any.type"] != kind:
            raise ValueError(f"Unsupported Scenario input {pin}")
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
        if function(node) == "FindChildByName" and entity(input_node(node, "entity")) is owner:
            name = literal(node, "name", "String")
            found, = (child for child, _, _ in visit(owner) if child.get("name") == name)
            return found
        raise ValueError("Unsupported Scenario entity reference")

    overrides = {}

    def visible(target, parent=owner):
        if target is parent:
            return True
        children = list(nested(parent))
        switch = entity_components(parent).get("StateSwitcherComponent")
        if switch and id(switch) in overrides:
            switch = {**switch, "ssc.activeState": overrides[id(switch)]}
        active, names = state_keep_children(switch, [child.get("name") for child in children])
        return active and any(visible(target, child) for child in children
                              if names is None or child.get("name") in names)

    def branch(node):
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
        if (condition["type"] != "ScenarioGetMemberNode"
                or data.get("scenarioGetMemberNode.className") != "Entity"
                or data.get("scenarioGetMemberNode.fieldName") != "stateSwitcherVisibility"):
            raise ValueError("Unsupported Scenario branch condition")
        return "true" if visible(entity(input_node(condition, "object"))) else "false"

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
        kind = function(node)
        if kind not in ("ActivateState", "StartAnimation"):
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
        else:
            value = literal(node, "repeats", "int64")
            if "MotionComponent" not in components or type(value) is not int or value < -1 or value == 0:
                raise ValueError("Invalid Scenario animation start")
            result.append((6, target, value))
        queue[0:0] = links(node, "exit", "exec")
    return result
