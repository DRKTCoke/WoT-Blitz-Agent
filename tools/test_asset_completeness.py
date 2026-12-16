"""Regression tests for source completeness, same-client finalization and stamping."""
import hashlib
import json
from pathlib import Path
from types import SimpleNamespace
import tempfile
import unittest
from zipfile import ZipFile

import asset_release as ar
from asset_completeness import check_unavailable_configs, content_id, require_finalized
from export_client_assets import verify_snapshot
from extract_client_snapshot import extract


def encoded(value):
    return json.dumps(value, sort_keys=True).encode()


def entry(name, body):
    return {"path": name, "bytes": len(body), "sha256": hashlib.sha256(body).hexdigest()}


def candidate(pack, profile="runtime"):
    version = {"game_version": "11.4 build", "client_build": "11.4 build", "tank_count": 1,
               "source_plan_sha256": "a" * 64}
    index = {"schema": 1, "gameVersion": version["client_build"]}
    files = {
        "data/tanks.pb": b"t", "data/models.pb": b"m", "research/meta.json": b"{}",
        "sound/wpn/a.ogg": b"s", "tank_images/1.webp": b"i", "ui/flags/a.webp": b"i",
        "index.json": encoded({"maps": {"1": {"key": "test"}}}), "map2d/test.webp": b"i",
        "garage/index.json": encoded(dict(index, default="main", scenes=[
            {"id": "main", "file": "scene.glb", "preview": "preview.webp"}])),
        "garage/scene.glb": b"g", "garage/preview.webp": b"i",
        "camouflage/index.json": encoded(dict(index, profile=profile, items=[{"key": "a"}])),
        "camouflage/vehicles/1.json": b"{}",
        "attachments/index.json": encoded(dict(index, items=[{"placements": {
            "1": {"parts": [{"file": "parts/a.glb"}]}}}])),
        "attachments/parts/a.glb": b"g", "attachments/effects/index.json": b"{}",
        "gun-effects/index.json": encoded({"schema": 1, "vehicles": {"1": {}}, "effects": {"a": {"effect": "a.glb"}}}),
        "gun-effects/a.glb": b"g",
    }
    for name in ("terrain.json", "scenery.glb", "ground.webp", "bases.json"):
        files[f"map/test/{name}"] = b"m"
    for name in ("model.glb", "collision.glb", "phase.json"):
        files[f"glb/1/{name}"] = b"g"
    for name in ("catalog", "patterns", "masks", "icons"):
        files[f"camouflage/{name}.json"] = b"{}"
    for key in ("camouflage", "attachments", "garage"):
        files[key + "/inventory.json"] = encoded({"files": [
            entry(path[len(key) + 1:], body) for path, body in files.items() if path.startswith(key + "/")]})
    manifest = {"version": 1, "data_version": version,
                "files": [entry(name, body) for name, body in files.items()]}
    version["finalized"] = {"schema": 1, "files_sha256": content_id(manifest)}
    files["data/data_version.json"] = encoded(version)
    manifest["files"].append(entry("data/data_version.json", files["data/data_version.json"]))
    for name, body in files.items():
        path = pack / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(body)
    ar.write_json(pack / "manifest.json", manifest)
    return manifest


def stamp_args(pack):
    return SimpleNamespace(pack=pack, dataset_id="ot", game_version=None, variant=None, label=None,
                           release="ot-build", min_client=None, notes=None, status="active", dry_run=False)


class Completeness(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.pack = self.root / "pack"

    def test_legacy_full_candidate_must_be_reexported_to_stamp(self):
        manifest = candidate(self.pack)
        version = manifest["data_version"]
        version["client_snapshot_sha256"] = version.pop("source_plan_sha256")
        version["finalized"]["files_sha256"] = content_id(manifest)
        ar.write_json(self.pack / "data/data_version.json", version)
        ar.write_json(self.pack / "manifest.json", manifest)
        require_finalized(self.pack, manifest)
        with self.assertRaisesRegex(ar.ReleaseError, "export_data_version"):
            ar.command_stamp(stamp_args(self.pack))

    def test_full_export_rejects_resealed_stale_or_incomplete_research(self):
        from asset_completeness import check_full_export

        module_path = "research/modules/test.json"
        manifest = candidate(self.pack)
        version = manifest["data_version"]
        version["client_snapshot_sha256"] = version.pop("source_plan_sha256")
        version["export_source"] = dict.fromkeys(
            ("snapshot_sha256", "bridge_sha256", "supplement_sha256", "agent_sha256"), "a" * 64)
        version["export_source"]["schema"] = 1
        entries = {item["path"]: item for item in manifest["files"]}
        for name in ("tank/1.json", "game_data/1.json"):
            entries[name] = entry(name, b"{}")
        (self.pack / "tank").mkdir()
        (self.pack / "tank/1.json").write_bytes(encoded({"configs": []}))
        (self.pack / module_path).parent.mkdir()
        for meta_build, module_build, ident, error in [
            ("old build", "11.4 build", 1, "Research build"),
            ("11.4 build", "old build", 1, "Mixed-build research"),
            ("11.4 build", "11.4 build", 9, "Research roster"),
            ("11.4 build", "11.4 build", 1, None),
        ]:
            modules = encoded({"meta": {"gameVersion": module_build}, "tanks": {"x": {"tankId": ident}}})
            (self.pack / module_path).write_bytes(modules)
            entries[module_path] = entry(module_path, modules)
            research = encoded({"gameVersion": meta_build, "files": {
                "modules/test.json": entries[module_path]}})
            (self.pack / "research/meta.json").write_bytes(research)
            entries["research/meta.json"] = entry("research/meta.json", research)
            version["export_source"]["research_sha256"] = entries["research/meta.json"]["sha256"]
            if error:
                with self.assertRaisesRegex(ValueError, error):
                    check_full_export(self.pack, version, entries, {"1"})
            else:
                check_full_export(self.pack, version, entries, {"1"})

    def test_unavailable_export_requires_exact_configuration_and_null_gun_index(self):
        folder = self.pack / "tank"
        folder.mkdir(parents=True)
        config = {"turret_local": 4, "gun_local": 13, "gun_node": 7,
                  "gun_index": None, "model_mapping_error": "visual gun_07 missing"}
        path = folder / "513.json"
        path.write_bytes(encoded({"configs": [config]}))
        expected = [[513, 4, 13, "gun", 7]]
        check_unavailable_configs(self.pack, {"513"}, expected)
        with self.assertRaisesRegex(ValueError, "differ from declaration"):
            check_unavailable_configs(self.pack, {"513"}, [])
        with self.assertRaisesRegex(ValueError, "Invalid unavailable model configuration"):
            check_unavailable_configs(self.pack, {"513"}, [[513, 4, 13, "gun", 6]])
        with_two_gaps = dict(config, turret_node=2, turret_index=None)
        path.write_bytes(encoded({"configs": [with_two_gaps]}))
        check_unavailable_configs(self.pack, {"513"}, [*expected, [513, 4, 13, "turret", 2]])
        path.write_bytes(encoded({"configs": [dict(config, gun_index=2)]}))
        with self.assertRaisesRegex(ValueError, "Invalid unavailable model configuration"):
            check_unavailable_configs(self.pack, {"513"}, expected)

    def test_incremental_animation_change_invalidates_both_consumers(self):
        from finalize_data_version import required_viewer_exports

        def plan(name):
            return {"planes": {"client": {"files": {"changed": [name]}}}}
        self.assertEqual(required_viewer_exports(plan("3D/Tanks/Animations/a.anim.dvpl")),
                         {"camouflage", "attachments"})
        self.assertEqual(required_viewer_exports(plan("3d/Maps/hangar_main_2022/a.sc2")), {"garage"})
        self.assertEqual(required_viewer_exports(plan("ui/unrelated")), set())

    def test_stamp_and_verify(self):
        candidate(self.pack)
        args = stamp_args(self.pack)
        args.dry_run = True
        self.assertEqual(ar.command_stamp(args), 0)
        self.assertFalse((self.pack / "version.json").exists())
        args.dry_run = False
        self.assertEqual(ar.command_stamp(args), 0)
        self.assertEqual(ar.verify_dataset(self.pack, full=True)["asset_contract"], 1)
        with self.assertRaises(ar.ReleaseError):
            ar.command_stamp(args)

    def test_omitted_section_never_stamps_even_after_manifest_refresh(self):
        doc = candidate(self.pack)
        for name in ("garage", "attachments", "camouflage", "gun-effects"):
            removed = [row for row in doc["files"] if row["path"].startswith(name + "/")]
            for row in removed:
                (self.pack / row["path"]).unlink()
            doc["files"] = [row for row in doc["files"] if row not in removed]
            ar.write_json(self.pack / "manifest.json", doc)
            ar.validate_pack_content(self.pack, doc, full=True)
            with self.assertRaisesRegex(ar.ReleaseError, name):
                ar.command_stamp(stamp_args(self.pack))
            self.assertFalse((self.pack / "version.json").exists())
            doc = candidate(self.pack)

    def test_source_only_camouflage_cannot_replace_runtime(self):
        candidate(self.pack, profile="full")
        with self.assertRaisesRegex(ar.ReleaseError, "runtime camouflage"):
            ar.command_stamp(stamp_args(self.pack))
        self.assertFalse((self.pack / "version.json").exists())

    def test_modified_bytes_and_mismatched_build_rejected(self):
        doc = candidate(self.pack)
        old = doc["files"][0]["sha256"]
        doc["files"][0]["sha256"] = "f" * 64
        with self.assertRaisesRegex(ValueError, "finalize"):
            require_finalized(self.pack, doc)
        doc["files"][0]["sha256"] = old
        file = self.pack / "garage/index.json"
        index = ar.load_json(file)
        index["gameVersion"] = "other build"
        ar.write_json(file, index)
        with self.assertRaisesRegex(ValueError, "garage version"):
            require_finalized(self.pack, doc)

    def test_archive_includes_customizations_and_detects_source_loss(self):
        archive = self.root / "test.zip"
        with ZipFile(archive, "w") as z:
            for path in ("version.txt.dvpl", "3d/Tanks/Customization/set.sc2", "3d/FX/test", "3d/Tanks/Animations/test"):
                z.writestr("client/Data/" + path, b"asset")
            z.writestr("client/other", b"skip")
        snapshot = self.root / "snapshot"
        extract(archive, snapshot)
        data = snapshot / "Data"
        self.assertTrue(verify_snapshot(data, snapshot / "snapshot.json"))
        file = data / "3d/Tanks/Customization/set.sc2"
        file.write_bytes(b"wrong")
        with self.assertRaisesRegex(ValueError, "mismatch"):
            verify_snapshot(data, snapshot / "snapshot.json")
        file.unlink()
        with self.assertRaisesRegex(ValueError, "file set"):
            verify_snapshot(data, snapshot / "snapshot.json")

    def test_ambiguous_archive_is_not_installed(self):
        for entry in ("../escaped", "VERSION.TXT.dvpl"):
            with ZipFile(self.root / "test.zip", "w") as z:
                z.writestr("Data/version.txt.dvpl", b"a")
                z.writestr("Data/" + entry, b"x")
            with self.assertRaises(ValueError):
                extract(self.root / "test.zip", self.root / "output")
            self.assertFalse((self.root / "output").exists())


if __name__ == "__main__":
    unittest.main()
