"""Resolve direct client attachment actions for isolated armor viewer previews."""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from export_tank_glb import entity_components, nested
from export_tank_camouflage import visit
from export_attachment_particles import EffectStart
from attachment_preview_scenario import cosmetic_scenario_actions


# User-event ids as stored in the ActionComponent archive. A preview always
# starts from scene Added; menu entries replay just one subsequent event group.
PREVIEW_EVENTS = {
    "garage": ("TankAliveInHangar", "TankIsShownInNewScreen"),
    "battle": ("TankAliveInBattle", "onBattleStart", "BattleStartWithNoLeague"),
    "idle": ("State Activated",),
    "alarm-clock": ("Alarm Clock",),
    "kill": ("KillEnemy",),
    "ammo-bay": ("KillEnemyAmmoBayDestroyed",),
    "ram": ("KillEnemyRam",),
    "destroyed": ("TankDeadInBattle", "TankDeadInHangar"),
    "hit": ("AttackerDamagedEnemy",),
    "no-penetration": ("AttackerDidNotPierceEnemy",),
    "ricochet": ("AttackerRichochetEmeny",),
    "damaged": ("PlayerHasDamageFromEnemy",),
    "shoot": ("OnShoot",),
    "reload": ("ReloadFinished",),
    "left-track": ("LeftTrackRestored",),
    "right-track": ("RightTrackRestored",),
    "consumable": ("ConsumableUsedAfterburning",),
    "no-league": ("VehicleHasNoLeague",),
    "bronze": ("VehicleHasBronzeLeague",),
    "silver": ("VehicleHasSilverLeague",),
    "gold": ("VehicleHasGoldLeague",),
    "platinum": ("VehicleHasPlatinumLeague",),
    "diamond": ("VehicleHasDiamondLeague",),
}
LEAGUE_STATES = ("no-league", "bronze", "silver", "gold", "platinum", "diamond")


def preview_states(*scenes: dict) -> tuple[str, ...]:
    """States with at least one resolvable action event in any supplied scene.

    Camouflage presets embed the tank scene plus every `customEntities` part,
    so a skin can animate from either the body or one of its mounted parts.
    Only resolved actions create a state; pending events stay diagnostics.
    """
    events = set()
    for scene in scenes:
        actions, _ = attachment_actions(scene)
        events.update(action.event for action in actions if action.event and not action.ambiguous)
    if not events:
        return ()
    return tuple(state for state, group in PREVIEW_EVENTS.items()
                 if state in ("garage", "battle") or events.intersection(group))


def preview_events(state: str | None, actions: list[Action]) -> tuple[str, ...]:
    """Events replayed for one preview state, including the client's battle prefix."""
    events = PREVIEW_EVENTS.get(state, ()) if state is not None else ()
    if state not in (None, "garage", "battle", "idle", "alarm-clock") and state not in LEAGUE_STATES:
        events = ("TankAliveInBattle", *events)
    if state in ("garage", "battle") and any(action.event == "VehicleHasNoLeague"
                                             for action in actions):
        events = ("VehicleHasNoLeague", *events)
    return events


@dataclass(frozen=True)
class Action:
    targets: tuple[dict, ...]
    kind: int
    event: str
    delay: float
    repeats: int
    switch_index: int | None = None
    owner: int | None = None
    relay: str | None = None
    ambiguous: bool = False
    activation: tuple[int, int] | None = None
    finish_owner: int | None = None


def unmapped_action_targets(actions: list[Action]) -> set[int]:
    """Targets with no action reachable from Added or a mapped preview event."""
    groups = {(event, None) for event in {"", *(event for group in PREVIEW_EVENTS.values() for event in group)}}
    queued = list(groups)
    controlled = set()
    for event, owner in queued:
        for action in actions:
            if (action.activation is not None or action.finish_owner is not None or action.event != event
                    or (owner is not None and action.owner != owner)):
                continue
            if action.relay:
                relay = (action.relay, action.owner)
                if relay not in groups:
                    groups.add(relay)
                    queued.append(relay)
            elif not action.ambiguous:
                controlled.update(id(target) for target in action.targets)
    return {id(target) for action in actions if not action.ambiguous and action.activation is None
            and action.finish_owner is None
            for target in action.targets} - controlled


def _resolve_targets(owner: dict, path: str) -> list[dict]:
    if path == "*** Self ***":
        return [owner]
    names = path.split("->")
    # Relative paths encode each direct child. Bare names refer to one
    # unambiguous descendant of the ActionComponent's owner.
    search = [n for n, _, _ in visit(owner) if n is not owner] if len(names) == 1 else nested(owner)
    matches = [node for node in search if node.get("name") == names[0]]
    for name in names[1:]:
        matches = [child for node in matches for child in nested(node) if child.get("name") == name]
    return matches


def attachment_actions(scene: dict, *, report_unsupported: bool = False) -> tuple[list[Action], set[str]]:
    """Return resolvable actions and named events that need other client semantics."""
    actions = []
    pending = set()
    parents = {id(child): parent for parent, _, _ in visit(scene) for child in nested(parent)}
    for owner, components, _ in visit(scene):
        for action in (components.get("ActionComponent") or {}).values():
            if not isinstance(action, dict) or "act.type" not in action:
                continue
            trigger, kind = action.get("act.event"), action["act.type"]
            # Steam 11.22.0 dispatches both codes to the same switch handler.
            if kind == 9:
                kind = 8
            event = "" if trigger == 1 else action.get("act.userEventId", "")
            if kind not in (1, 4, 6, 7, 8, 10):
                if report_unsupported:
                    pending.add(event)
                continue
            delay, path = action.get("act.delay"), action.get("act.entityName")
            repeats = action.get("act.stopAfterNRepeats")
            state = action.get("act.stateActivated", -1)
            switch = components.get("StateSwitcherComponent")
            activation = None
            # The client registers 3 as Fragment Finish and 8 as Sequence Finish.
            # A one-shot file-backed clip reaches both at the same duration.
            completion = (trigger in (3, 8) and kind == 8 and "MotionComponent" in components)
            if trigger == 11 and switch and type(state) is int and state >= 0 and switch.get(f"ssc.state{state}"):
                activation = (id(switch), state)
                if kind not in (1, 4, 6, 7):
                    pending.add(event)
                    continue
            if ((trigger not in (1, 2) and activation is None and not completion) or (trigger == 2 and not event)
                    or (trigger != 11 and state != -1) or not isinstance(path, str)
                    or not isinstance(delay, (int, float)) or not 0 <= delay < float("inf")
                    or action.get("act.delayVariation", 0) != 0
                    or not isinstance(repeats, int) or repeats == 0 or repeats < -1
                    or (kind == 1 and action.get("act.stopWhenEmpty", False))):
                pending.add(event)
                continue
            targets = _resolve_targets(owner, path)
            if completion and not targets:
                parent = parents.get(id(owner))
                while parent is not None and parent.get("name") != path:
                    parent = parents.get(id(parent))
                if parent is not None:
                    targets = [parent]
            if len(targets) != 1:
                pending.add(event)
                if kind == 1:
                    effects = tuple(node for target in targets
                                    for node in (target, *(node for node, _, _ in visit(target)))
                                    if "ParticleEffectComponent" in entity_components(node))
                    actions.append(Action(effects, kind, event, delay, repeats,
                                          owner=id(owner), ambiguous=True, activation=activation))
                continue
            target = targets[0]
            if kind == 8:
                switch = entity_components(target).get("StateSwitcherComponent", {})
                index = action.get("act.switchIndex")
                if not switch or not isinstance(index, int) or (index != -1 and switch.get(f"ssc.state{index}") is None):
                    pending.add(event)
                    continue
                actions.append(Action((switch,), kind, event, delay, repeats, index, owner=id(owner),
                                      finish_owner=id(owner) if completion else None))
            elif kind in (6, 7):
                if "MotionComponent" in entity_components(target):
                    actions.append(Action((target,), kind, event, delay, repeats, owner=id(owner),
                                          activation=activation))
                else:
                    pending.add(event)
            elif kind == 10:
                relay = action.get("act.eventToTrigger")
                if target is owner and isinstance(relay, str) and relay and repeats == 1:
                    actions.append(Action((), kind, event, delay, repeats, owner=id(owner), relay=relay))
                else:
                    pending.add(event)
            else:
                effects = tuple(node for node in (target, *(node for node, _, _ in visit(target)))
                                if "ParticleEffectComponent" in entity_components(node))
                if effects:
                    actions.append(Action(effects, kind, event, delay, repeats, owner=id(owner), activation=activation))
                else:
                    pending.add(event)
    commands, scenario_pending = cosmetic_scenario_actions(scene, tuple(
        dict.fromkeys(event for group in PREVIEW_EVENTS.values() for event in group)))
    pending.update(scenario_pending)
    for event, kind, target, value, activation in commands:
        action = Action((target,), kind, event, 0, value if kind == 6 else -1,
                        switch_index=value if kind == 8 else None)
        actions.append(action)
        if activation is not None and kind == 6:
            actions.append(Action((target,), kind, "", 0, value, activation=activation))
    return actions, pending


def apply_attachment_preview(scene: dict, actions: list[Action], events: tuple[str, ...],
                             *, motion_starts=None, root_hide_times=None, particle_loop_times=None,
                             switch_timelines=None, source: Path | None = None):
    """Play Added and the selected authored events; report switches that change later."""
    controlled = {id(node) for action in actions if action.kind == 1 for node in action.targets}
    starts = {id(node): None if id(node) in controlled else 0.0 for node, c, _ in visit(scene)
              if "ParticleEffectComponent" in c}
    partial = False
    selected = []

    def collect(event, at, order, ancestry=(), owner=None):
        nonlocal partial
        for parent_owner, parent_event, parent_time in ancestry:
            if parent_event != event or (parent_owner is not None and parent_owner != owner):
                continue
            participants = {action.owner for action in actions if action.event == event}
            if (particle_loop_times is not None and parent_time == 0 and at > 0
                    and participants == {owner} and not particle_loop_times):
                particle_loop_times.append(at)
            else:
                partial = True
            return
        for index, action in enumerate(actions):
            if (action.activation is not None or action.finish_owner is not None or action.event != event
                    or (owner is not None and action.owner != owner)):
                continue
            time = at + action.delay
            if action.relay:
                collect(action.relay, time, order, (*ancestry, (owner, event, at)), action.owner)
            elif not action.ambiguous:
                selected.append((time, order, index, action))
                if action.kind == 8:
                    for activation_index, activated in enumerate(actions):
                        if not activated.ambiguous and activated.activation == (id(action.targets[0]), action.switch_index):
                            selected.append((time + activated.delay, order, activation_index, activated))

    for order, event in enumerate(dict.fromkeys(("", *events))):
        collect(event, 0, order)
    callbacks = [action for action in actions if action.finish_owner is not None]
    if callbacks:
        from export_attachment_motion import read_attachment_clip

        for callback in callbacks:
            cues = [(time, order, index, action, target) for time, order, index, action in selected
                    if action.kind in (6, 7) for target in action.targets if id(target) == callback.finish_owner]
            if not cues:
                continue
            time, order, index, action, target = cues[0]
            motion = entity_components(target)["MotionComponent"]
            if (source is None or len(cues) != 1 or action.kind != 6 or action.repeats != 1
                    or motion.get("motion.playbackRate", 1.0) != 1.0):
                partial = True
                continue
            try:
                path = source.parent / (motion["motion.filepath"] + ".dvpl")
                duration, _ = read_attachment_clip(path)
            except (KeyError, OSError, ValueError):
                partial = True
                continue
            at = time + duration + callback.delay
            if any(other.kind == 8 and other.targets[0] is callback.targets[0]
                   and time < other_time < at for other_time, _, _, other in selected):
                partial = True
                continue
            selected.append((at, order, index, callback))
            for activation_index, activated in enumerate(actions):
                if not activated.ambiguous and activated.activation == (id(callback.targets[0]), callback.switch_index):
                    selected.append((at + activated.delay, order, activation_index, activated))
    if motion_starts is not None:
        motion_starts.update((id(target), []) for action in actions if action.kind in (6, 7) for target in action.targets)
    roots = list(nested(scene))
    root_switch = entity_components(roots[0]).get("StateSwitcherComponent") if len(roots) == 1 else None
    for time, _, _, action in sorted(selected, key=lambda row: row[:3]):
        for target in action.targets:
            if action.kind == 1:
                start = EffectStart(time, action.repeats == 1, None if action.repeats < 1 else action.repeats)
                previous = starts.get(id(target))
                if isinstance(previous, EffectStart) and previous != start:
                    partial = True
                    continue
                starts[id(target)] = start
            elif action.kind == 4 and not time:
                starts[id(target)] = None
            elif action.kind in (6, 7):
                if motion_starts is not None:
                    motion_starts[id(target)].append({"at": time, "repeats": action.repeats if action.kind == 6 else 0})
            elif action.kind == 8 and not time:
                target["ssc.activeState"] = action.switch_index
            elif action.kind == 8 and action.switch_index == -1 and target is root_switch and root_hide_times is not None:
                root_hide_times.append(time)
            elif action.kind == 8 and switch_timelines is not None:
                timeline = switch_timelines.setdefault(id(target), [(0., target.get("ssc.activeState", 0))])
                if timeline[-1][0] == time:
                    timeline[-1] = (time, action.switch_index)
                else:
                    timeline.append((time, action.switch_index))
            else:
                partial = True
    return starts, partial
