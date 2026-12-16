"""Mandatory content contract for new releases. Historical releases keep their old contract."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
import re

from camouflage_pack import read_json, validate_version

VIEWER = ("camouflage", "attachments", "garage")
MODULES = (*VIEWER, "gun-effects")
REQUIRED = {"index.json", "data/data_version.json", "data/tanks.pb", "data/models.pb",
            "research/meta.json", *(name + "/index.json" for name in MODULES),
            *(name + "/inventory.json" for name in VIEWER), "camouflage/catalog.json",
            "camouflage/patterns.json", "camouflage/masks.json", "camouflage/icons.json",
            "attachments/effects/index.json"}


def content_id(manifest: dict) -> str:
    # Bind the finalized file set independently of manifest timestamps and git provenance.
    rows = sorted((row["path"], row["sha256"]) for row in manifest["files"] if row["path"] != "data/data_version.json")
    version = {k: v for k, v in manifest["data_version"].items() if k != "finalized"}
    return hashlib.sha256(json.dumps([version, rows], sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def check_modules(pack: Path, manifest: dict) -> None:
    entries = {entry["path"]: entry for entry in manifest["files"]}
    paths = set(entries)
    missing = REQUIRED - paths
    if missing:
        raise ValueError(f"Missing required asset files: {sorted(missing)}")
    version = read_json(pack / "data/data_version.json")
    if version != manifest["data_version"]:
        raise ValueError("data/data_version.json differs from manifest.data_version")
    if not version.get("client_build"):
        raise ValueError("Missing client build pin")
    for name in VIEWER:
        validate_version(read_json(pack / name / "index.json"), version, name)
        inventory = read_json(pack / name / "inventory.json")["files"]
        expected = {path for path in paths if path.startswith(name + "/")} - {name + "/inventory.json"}
        if len(inventory) != len(expected) or {name + "/" + row["path"] for row in inventory} != expected:
            raise ValueError(f"{name} inventory file set differs from manifest")
        for row in inventory:
            actual = entries[name + "/" + row["path"]]
            if any(row[key] != actual[key] for key in ("bytes", "sha256")):
                raise ValueError(f"{name} inventory mismatch: {row['path']}")

    def require(rel: str) -> None:
        if rel not in paths or entries[rel]["bytes"] <= 0:
            raise ValueError(f"Missing or empty required asset: {rel}")

    for rel in REQUIRED:
        require(rel)
    for prefix in ("sound/wpn/", "tank_images/", "ui/", "attachments/parts/"):
        if not any(path.startswith(prefix) for path in paths):
            raise ValueError(f"Missing asset group: {prefix}")

    roster = {p.split("/")[1] for p in paths if re.fullmatch(r"glb/[0-9]+/model\.glb", p)}
    if not roster or len(roster) != version["tank_count"]:
        raise ValueError("Model count does not match the dataset roster")
    if version.get("export_source") is not None:
        check_full_export(pack, version, entries, roster)
    for tank in sorted(roster):
        for rel in ("model.glb", "collision.glb", "phase.json"):
            require(f"glb/{tank}/{rel}")
        require(f"camouflage/vehicles/{tank}.json")
    maps = {row["key"] for row in read_json(pack / "index.json")["maps"].values()}
    if not maps:
        raise ValueError("Empty map index")
    for key in sorted(maps):
        require(f"map2d/{key}.webp")
        for rel in ("terrain.json", "scenery.glb", "ground.webp", "bases.json"):
            require(f"map/{key}/{rel}")

    for name in ("camouflage", "attachments"):
        index = read_json(pack / name / "index.json")
        if not index["items"] or index.get("vehicleErrors"):
            raise ValueError(f"Incomplete {name} registration or vehicle bindings")
    camouflage = read_json(pack / "camouflage/index.json")
    if camouflage.get("profile") != "runtime":
        raise ValueError("The viewer requires runtime camouflage assets")
    for item in camouflage["items"]:
        for tank, preset in item.get("presets", {}).items():
            if tank not in roster:
                raise ValueError(f"Camouflage vehicle outside dataset: {tank}")
            if file := preset["preview"].get("file"):
                require("camouflage/" + file)
    for item in read_json(pack / "attachments/index.json")["items"]:
        for tank, placement in item["placements"].items():
            if tank not in roster:
                raise ValueError(f"Attachment vehicle outside dataset: {tank}")
            for part in placement["parts"]:
                require("attachments/" + part["file"])
                for state in part.get("states", {}).values():
                    if "file" in state:
                        require("attachments/" + state["file"])

    garage = read_json(pack / "garage/index.json")
    if garage["default"] not in {scene["id"] for scene in garage["scenes"]}:
        raise ValueError("Missing default garage")
    for scene in garage["scenes"]:
        for field in ("file", "preview"):
            require("garage/" + scene[field])
        if scene.get("environmentFile"):
            require("garage/" + scene["environmentFile"])
    effects = read_json(pack / "gun-effects/index.json")
    if effects["schema"] != 1 or not effects["vehicles"] or not effects["effects"]:
        raise ValueError("Empty or invalid gun-effects index")
    for group in effects["effects"].values():
        if not group:
            raise ValueError("Empty effect group")
        for asset in group.values():
            require("gun-effects/" + asset)


def check_full_export(pack: Path, version: dict, entries: dict, roster: set[str]) -> None:
    source = version["export_source"]
    digests = ("snapshot_sha256", "bridge_sha256", "supplement_sha256", "agent_sha256", "research_sha256")
    if source.get("schema") != 1 or any(not re.fullmatch("[0-9a-f]{64}", source.get(key, ""))
                                        for key in digests):
        raise ValueError("Invalid full-export provenance")
    if source["snapshot_sha256"] != version.get("client_snapshot_sha256"):
        raise ValueError("Full export refers to a different client snapshot")
    if source["research_sha256"] != entries["research/meta.json"]["sha256"]:
        raise ValueError("Installed research differs from the full export")
    research = read_json(pack / "research/meta.json")
    if research.get("gameVersion") != version["client_build"]:
        raise ValueError("Research build differs from the frozen client")
    inventory = {f"research/{path}": row for path, row in research["files"].items()
                 if not path.startswith("icons/")}
    if set(inventory) != {path for path in entries if path.startswith("research/")} - {"research/meta.json"}:
        raise ValueError("Research file set differs from the exported inventory")
    tanks: set[str] = set()
    for path, row in inventory.items():
        if row["sha256"] != entries[path]["sha256"]:
            raise ValueError(f"Research inventory hash mismatch: {path}")
        if not re.fullmatch(r"research/modules/[^/]+\.json", path):
            continue
        document = read_json(pack / path)
        if document["meta"]["gameVersion"] != version["client_build"] or document["meta"].get("preview"):
            raise ValueError(f"Mixed-build research module file: {path}")
        for vehicle in document["tanks"].values():
            ident = str(vehicle["tankId"])
            if ident in tanks:
                raise ValueError(f"Duplicate research vehicle ID: {ident}")
            tanks.add(ident)
    if tanks != roster:
        raise ValueError(f"Research roster differs from the exported models: {sorted(tanks ^ roster)}")
    for domain in ("tank", "game_data"):
        ids = {Path(path).stem for path in entries if re.fullmatch(fr"{domain}/[0-9]+\.json", path)}
        if ids != roster:
            raise ValueError(f"{domain} roster differs from the exported models: {sorted(ids ^ roster)}")
    check_unavailable_configs(pack, roster, source.get("unavailable_model_parts", []))


def check_unavailable_configs(pack: Path, roster: set[str], declared: list) -> None:
    if (not isinstance(declared, list) or any(
            not isinstance(row, list) or len(row) != 5 or row[3] not in ("turret", "gun")
            or any(type(value) is not int or not 0 <= value <= 0xFFFFFFFF
                   for value in (*row[:3], row[4]))
            for row in declared)):
        raise ValueError("Invalid unavailable model configuration declaration")
    expected = {}
    for tank, turret, gun, part, node in declared:
        parts = expected.setdefault((tank, turret, gun), {})
        if part in parts:
            raise ValueError("Duplicate unavailable model configuration declaration")
        parts[part] = node
    actual = set()
    for tank in roster:
        for config in read_json(pack / "tank" / f"{tank}.json")["configs"]:
            if config.get("model_mapping_error") is None:
                continue
            row = (int(tank), config["turret_local"], config["gun_local"])
            if (row in actual or not isinstance(config["model_mapping_error"], str)
                    or not config["model_mapping_error"]):
                raise ValueError(f"Invalid unavailable model configuration: {row}")
            for part, node in expected.get(row, {}).items():
                if config[f"{part}_node"] != node or config[f"{part}_index"] is not None:
                    raise ValueError(f"Invalid unavailable model configuration: {row} {part}_{node:02}")
            actual.add(row)
    if expected.keys() != actual:
        raise ValueError(f"Unavailable model configurations differ from declaration: {sorted(expected.keys() ^ actual)}")


def require_finalized(pack: Path, manifest: dict) -> None:
    check_modules(pack, manifest)
    version = manifest["data_version"]
    if not any(re.fullmatch("[0-9a-f]{64}", version.get(key) or "")
               for key in ("client_snapshot_sha256", "source_plan_sha256")):
        raise ValueError("Missing same-client snapshot or incremental plan digest")
    proof = version.get("finalized") or {}
    schema = 2 if version.get("export_source") is not None else 1
    if proof.get("schema") != schema or proof.get("files_sha256") != content_id(manifest):
        raise ValueError("Candidate changed or is incomplete. Run finalize_data_version.py before stamp")
