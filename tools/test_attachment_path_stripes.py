"""Finite nested ribbons reuse the same sampled trajectory as their sibling sprites."""
import unittest
from unittest.mock import patch

import numpy as np

import export_tank_attachments  # Set up the exporter's module paths.
from export_attachment_particles import _nested_point_sprites, _nested_rate, _socket_stripes, _inside_branch


class NestedPathTests(unittest.TestCase):
    def setUp(self):
        self.lod = [True, True, True, False]
        self.child = dict(layerType="particlesStripe", name="trail", activeLODS=self.lod,
                          inheritPosition=False, particleOrientation=32, spritePath="a", spriteSampler=0x201150,
                          blending=1, life=1., startTime=0., endTime=.1, stripeStartSize=.5, stripeLifetime=.25,
                          stripeVertexSpawnStep=.01, alphaOverLife=.8)
        self.inner = {"type": 0, "layers": [self.child]}
        self.parent = dict(activeLODS=self.lod, inheritPosition=False, number=2, life=1., velocity=3.,
                           startTime=0., endTime=1., innerEmitter=self.inner)

    def bake(self):
        def pose(t):
            matrix = np.eye(4)
            matrix[0, 3] = t
            return matrix

        paths = []
        _, complete = _nested_point_sprites(
            self.parent, {"type": 0, "emissionVector": [0, 0, 1]}, np.eye(4), np.zeros(3), 1., 3., 2.,
            lambda path: (0, []), socket_pose=pose, paths=paths,
            texture_atlas=lambda path, sampler: (1 if path == "noise" else 0, [[0, 0, 1, 1]]))
        return paths, complete

    def test_bakes_socket_at_birth_and_keeps_both_materials_on_same_path(self):
        self.inner["layers"].append({**self.child, "blending": 3, "enableNoise": True, "noisePath": "noise",
                                     "noiseScale": .15, "noiseSampler": 0x201150})
        rows, complete = self.bake()
        self.assertTrue(complete)
        self.assertEqual([r["offset"] for r in rows], [2.5, 2.5, 3., 3.])
        self.assertEqual([r["matrix"][12] for r in rows], [2.5, 2.5, 3., 3.])
        self.assertEqual(rows[0]["parentPath"], rows[1]["parentPath"])
        self.assertEqual(len(rows[0]["parentPath"]), 60)
        self.assertAlmostEqual(rows[0]["parentPath"][-1][2], 59 * 3 / 60)
        self.assertEqual(rows[0]["blend"], "alpha")
        self.assertEqual(rows[1]["blend"], "additive")
        self.assertEqual(rows[1]["noise"], {"texture": 1, "strength": .15})
        self.assertEqual(rows[0]["duration"], 1.25)
        self.assertEqual(rows[0]["opacity"]["keys"][0][1], .8)

    def test_invalid_tail_keeps_its_sibling_but_cannot_claim_full_support(self):
        for bad in [{"stripeLifetime": None}, {"enableNoise": True}, {"inheritPosition": True},
                    {"life": 3}, {"blending": 8}, {"velocity": .2}]:
            self.inner["layers"] = [self.child, {**self.child, **bad}]
            rows, complete = self.bake()
            self.assertEqual(len(rows), 2)
            self.assertFalse(complete)

    def test_nested_rates_intersect_lod_only_with_known_distances(self):
        child = dict(layerType="particles", isSingle=False, inheritPosition=False, endTime=.5,
                     spritePath="child", activeLODS=[False, True, True, True])
        def row(lod):
            return _nested_rate(child, {"type": 4}, self.parent, 1., lambda p: (7, [[0, 0, 1, 1]]), lod)
        with patch("export_map_ambient_sprites._battle_one_shot_layer", return_value=({"shape": "sphere"}, True)):
            self.assertIsNone(row(None))
            self.assertEqual(row([2, 6, 10, 100])["lod"]["active"], [False, True, True, False])
            child["activeLODS"] = [False, False, False, True]
            self.assertIsNone(row([2, 6, 10, 100]))

    def test_point_parent_stays_bound_to_the_correct_branch_and_rejects_unknown_wind(self):
        lod = [3., 35., 75., 150.]
        child = {**self.child, "inheritPosition": True, "inheritChangesRotation": True, "life": 4.}
        layer = {**self.parent, "layerType": "superEmitter", "inheritPosition": True,
                 "inheritChangesRotation": True, "innerEmitter": {"type": 0, "layers": [child]}}
        emitter = {"type": 0, "emissionVector": [0., 0., 1.], "emissionRange": 10.,
                   "generateOnSurface": False, "shockwaveMode": 0}
        effect = {"pe.startFromTime": 0., "pe.effectDuration": 4., "pe.inheritScale": False}
        def bake():
            return _socket_stripes(layer, emitter, effect, (2, np.eye(4)), None, np.array([0., 1., 2.]),
                                   3., lod, 1, lambda path, sampler: (1, [[0, 0, 1, 1]]))
        row, = bake()
        self.assertEqual(row["matrix"][12:15], [0., 1., 2.])
        self.assertAlmostEqual(row["parent"]["cone"], np.pi / 36)
        self.assertEqual(row["parent"]["radius"], 0)
        self.assertTrue(_inside_branch([{"children": [1]}, {"children": [2]}, {}], 0, 2))
        self.assertFalse(_inside_branch([{"children": [1]}, {}, {}], 0, 2))
        layer["forces"] = [{"forceIsActive": True, "forceType": "wind", "forceWindFreq": 3.}]
        self.assertEqual(bake(), [])
        layer["forces"] = []
        effect["pe.inheritScale"] = True
        self.assertEqual(bake(), [])
