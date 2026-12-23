"""Trace input is explicit test evidence, never a substitute for a replay's missing RNG."""
import hashlib
import json
from pathlib import Path
import unittest
from unittest.mock import patch

from test_attachment_action_queue import commands, connect, literal, fn
from attachment_preview_actions import attachment_actions, apply_attachment_preview
from attachment_scenario_trace import replay


def event(name):
    return {"ScenarioEventNode.eventName": name}


def scene_for(nodes):
    root = {"name": "root", "id": 2, "components": {
        "0": {"comp.typename": "ScenarioComponent", "scenario.scriptId": "x"},
        "1": {"comp.typename": "StateSwitcherComponent", "ssc.activeState": 0,
              "ssc.state0": "empty", "ssc.state1": "live"}}}
    script = {"nodes": nodes, "variables": {"v": literal("int64", 0)}}
    return {"#hierarchy": [root], "#sceneComponents": {"0": {"ssc.scripts": {"x": script}}}}


def random_graph():
    nodes = commands(
        ("enter", "Event", event("Added")),
        ("alarm", "SetAlarmClock", {"defaults": {"delay": literal("float32", .25)}}),
        ("wake", "Event", event("Alarm Clock")),
        ("set", "SetVar", {"scenarioSetVarNode.varPath": "v", "defaults": {"set": literal("int64", 0)}}),
        ("read", "Event", event("Motion Fragment Stop")),
        ("get", "GetVar", {"scenarioGetVarNode.varPath": "v"}),
        ("random", "Function", {"scenarioFunctionNode.className": "Random",
                               "scenarioFunctionNode.functionName": "Random", "defaults": {"n": literal("int64", 1)}}),
        ("switch", "Function", fn("ActivateState", state=literal("int64", 0))),
        ("self", "SceneInfo", {"scenarioSceneInfoNode.infoKind": "GetCurrentEntity"}))
    for edge in [("enter", "event", "alarm", "exec"), ("self", "entity", "alarm", "entity"),
                 ("wake", "event", "set", "exec"), ("random", "result", "set", "set"),
                 ("read", "event", "switch", "exec"), ("get", "value", "switch", "state"),
                 ("self", "entity", "switch", "entity")]:
        connect(nodes, *edge)
    return scene_for(nodes)


def context(data):
    return dict(schema=1, sceneSha256=hashlib.sha256(data).hexdigest(), until=2.,
                events=[dict(at=0., owner=2, entry="enter"), dict(at=.4, owner=2, entry="read")],
                draws=[dict(owner=2, entry="wake", node="random", ordinal=0, n=1, value=1)])


class TraceTests(unittest.TestCase):
    def test_timed_assignment_crosses_events_and_is_scoped_to_one_execution(self):
        data = json.dumps(random_graph()).encode()
        trace = context(data)
        a = replay(data, trace)
        self.assertEqual(a["status"], "ok")
        self.assertEqual([e["at"] for e in a["events"]], [0, .25, .4])
        self.assertEqual(a["events"][-1]["commands"], [(8, 2, 1)])
        self.assertEqual(a["used"], 1)
        trace["draws"][0]["value"] = 0
        self.assertEqual(replay(data, trace)["events"][-1]["commands"], [(8, 2, 0)])
        self.assertEqual(a["events"][-1]["commands"], [(8, 2, 1)])

    def test_missing_wrong_or_reused_observation_cannot_advance_the_random_node(self):
        data = json.dumps(random_graph()).encode()
        for change in [{"n": 2}, {"owner": 3}, {"node": "other"}, {"value": 2}, {"ordinal": 1}]:
            trace = context(data)
            trace["draws"][0].update(change)
            result = replay(data, trace)
            self.assertEqual(result["status"], "review")
            self.assertEqual(result["used"], 0)
            self.assertEqual(result["blocked"][0]["entry"], "wake")
        trace = context(data)
        trace["events"].append(dict(at=1., owner=2, entry="enter"))
        result = replay(data, trace)
        self.assertEqual(result["used"], 1)
        self.assertEqual(result["blocked"][0]["ordinal"], 1)
        with self.assertRaises(ValueError):
            replay(data + b" ", trace)
        trace["draws"] *= 2
        with self.assertRaises(ValueError):
            replay(data, trace)

    def test_unsupported_tail_rolls_back_assignment_and_random_consumption(self):
        scene = random_graph()
        nodes = scene["#sceneComponents"]["0"]["ssc.scripts"]["x"]["nodes"]
        nodes["bad"] = {"type": "ScenarioFunctionNode", "node": fn("Unknown"), "connections": {}}
        connect(nodes, "set", "exit", "bad", "exec")
        data = json.dumps(scene).encode()
        result = replay(data, context(data))
        self.assertEqual(result["used"], 0)
        self.assertEqual(result["events"][-1]["commands"], [(8, 2, 0)])
        self.assertEqual(result["status"], "review")

    def test_fragment_stop_returns_to_parent_state_only_after_natural_finish(self):
        nodes = commands(
            ("finish", "Event", event("Motion Fragment Stop")),
            ("self", "SceneInfo", {"scenarioSceneInfoNode.infoKind": "GetCurrentEntity"}),
            ("parent", "GetMember", {"scenarioGetMemberNode.className": "Entity",
                                     "scenarioGetMemberNode.fieldName": "parent"}),
            ("switch", "Function", fn("ActivateState", state=literal("int64", 1))))
        for edge in [("finish", "event", "switch", "exec"), ("self", "entity", "parent", "object"),
                     ("parent", "parent", "switch", "entity")]:
            connect(nodes, *edge)
        scene = scene_for(nodes)
        root = scene["#hierarchy"][0]
        child = {"name": "intro", "id": 3, "components": {
            "0": root["components"].pop("0"), "1": {"comp.typename": "MotionComponent", "motion.filepath": "intro.anim"},
            "2": {"comp.typename": "ActionComponent", "0": {"act.type": 6, "act.event": 1,
                  "act.entityName": "*** Self ***", "act.delay": 0., "act.stopAfterNRepeats": 1}}}}
        root["#hierarchy"] = [child]
        actions, pending = attachment_actions(scene)
        self.assertFalse(pending)
        timelines = {}
        with patch("export_attachment_motion.read_attachment_clip", return_value=(2., [])):
            _, partial = apply_attachment_preview(scene, actions, (), source=Path("root.sc2"), switch_timelines=timelines)
        self.assertFalse(partial)
        self.assertEqual(timelines[id(root["components"]["1"])], [(0., 0), (2., 1)])
