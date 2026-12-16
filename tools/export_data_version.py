#!/usr/bin/env python3
"""Build a publishable dataset from one frozen client snapshot."""
from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys

from asset_release import ReleaseError, command_stamp, validate_dataset_id, verify_dataset
from common_io import sha256_file
from export_client_assets import export_assets, verify_snapshot
from export_ui_elements import client_version
from finalize_data_version import VIEWER, export_bases, finalize, seal
from check_asset_coverage import authored_track_absences, require_coverage
from pack_incremental import sync_tree

TOOLS = Path(__file__).resolve().parent
ROOT = TOOLS.parent


def run(script, *args, cwd=ROOT, stdout=None):
    subprocess.run([sys.executable, "-X", "utf8", str(script), *map(str, args)],
                   cwd=cwd, stdout=stdout, check=True)


def write_json(path, doc):
    path.write_text(json.dumps(doc, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")


def collect_core(args, work):
    from export_equalizer import REL_CSV, ZIP_REL
    from zipfile import ZipFile

    data = work / "data"
    data.mkdir()
    bridge = args.bridge or work / "bridge.json"
    client = args.game_data
    if args.bridge is None:
        run(TOOLS / "extract_vehicles.py", "--game-data", client, "--bridge", bridge,
            "--from-client", "--emit-bridge")
    roster = set(json.loads(bridge.read_bytes()))
    if not roster:
        raise ValueError("Empty vehicle bridge")
    local = work / "vehicle-source"
    client_args = ("--game-data", client, "--bridge", bridge)
    run(TOOLS / "extract_vehicles.py", *client_args, "--all", "--out", local)
    for name in ("tanks", "models"):
        rows = json.loads((local / f"{name}.json").read_bytes())
        if len(rows) != len(roster) or {str(row["tank_id"]) for row in rows} != roster:
            raise ValueError(f"{name} extraction did not cover the bridge roster")
    run(TOOLS / "emit_vehicle_pb.py", "--local-dir", local, "--out-dir", data,
        "--supplement", args.supplement, "--mask-slices-out", data / "gun_mask_slices.json")
    run(TOOLS / "export_research_loadout.py", *client_args, "--out", data / "research",
        "--with-research-graph")
    run(TOOLS / "export_tank_mechanics.py", *client_args, "--out",
        data / "tank_mechanics.json")
    has_equalizer = (client / REL_CSV).is_file()
    archive = client / "XML/item_defs.zip"
    if not has_equalizer and archive.is_file():
        with ZipFile(archive) as bundle:
            has_equalizer = ZIP_REL in bundle.namelist()
    if has_equalizer:
        run(TOOLS / "export_equalizer.py", *client_args, "--out", data / "equalizer.json",
            "--roster", bridge)
    return bridge, roster


def agent(args, work, *command, stdout=None):
    subprocess.run([str(args.agent_bin), *map(str, command)], cwd=work, stdout=stdout, check=True)


def export_maps(args, work):
    cache = work / "data/cache/maps"
    map_index = work / "map-index.json"
    with map_index.open("wb") as target:
        agent(args, work, "dump-map-index", stdout=target)
    maps = json.loads(map_index.read_bytes())
    if not maps:
        raise ValueError("Empty client map registry")
    client_args = ("--game-data", args.game_data)
    agent(args, work, "fetch-terrain", "--force")
    agent(args, work, "fetch-minimaps", "--force")
    run(TOOLS / "export_map_glb.py", *client_args, "--output-dir", cache, "--jobs", args.jobs)
    run(TOOLS / "export_map_lighting.py", *client_args, "--out-dir", cache)
    run(TOOLS / "export_map_ibl.py", *client_args, "--out-dir", cache)
    run(TOOLS / "export_map_destructibles.py", *client_args, "--output-dir", cache,
        *(arg for row in maps for arg in ("--map", row["key"])))
    for row in maps:
        key, space = row["key"], row["space"]
        for path in (work / "data/cache/terrain" / f"{key}.hm.c2.u16.bin",
                     cache / f"{space}.glb", cache / f"{space}.ground.webp",
                     cache / key / "destructibles.json"):
            if not path.is_file():
                raise ValueError(f"Missing same-client map export: {path}")
    return map_index


def export_vehicle_assets(args, work, roster):
    client = args.game_data
    data = work / "data"
    cache = data / "cache"
    viewer = work / "viewer"
    pb = data / "tanks.pb"
    export_assets(pb, client, viewer, args.frontend, args.localizations, args.jobs)
    shutil.move(viewer / "models", cache / "models")
    run(TOOLS / "export_tank_icons.py", "--game-data", client, "--pb", pb,
        "--all", "--jobs", args.jobs, "--out", cache / "tank_images")
    run(TOOLS / "export_tank_icons.py", "--emit-crops", "--out", cache / "tank_images",
        "--crops-out", cache / "tank_icon_crops.json")
    run(TOOLS / "export_tank_suspension.py", "--game-data", client, "--tanks-pb", pb,
        "--out", data / "tank_suspension")
    run(TOOLS / "export_tank_tread.py", "--game-data", client, "--tanks-pb", pb,
        "--out", data / "tank_tread", "--textures-out", data / "tank_tread_textures")
    run(TOOLS / "export_gun_sounds.py", "--game-data", client, "--out", work / "sound",
        "--vgmstream", args.vgmstream)
    run(TOOLS / "export_ui_elements.py", "--all", "--data-root", client, "--out", cache / "ui")
    shutil.move(viewer / "gun-effects", data / "replay_gun_effects")
    agent(args, work, "update-data", "--game-dir", client, "--offline", "--force")
    export_tank_data(args, work, roster)


def export_tank_data(args, work, roster):
    data = work / "data"
    command = ["dump-tank-data", "--out", data / "tank_data"]
    if args.unavailable_model_parts is not None:
        command.extend(("--unavailable-model-parts", args.unavailable_model_parts))
    agent(args, work, *command)
    agent(args, work, "dump-shell-kinds", "--out", data / "shell_kinds.json")
    for name in ("game_data", "tank_data"):
        actual = {p.stem for p in (data / name).glob("*.json")}
        if actual != roster:
            raise ValueError(f"{name} roster differs from the vehicle bridge: {sorted(actual ^ roster)}")


def derive_maps(args, work, map_index, pack):
    run_path = args.frontend / "scripts/bake-ground-overhead.mjs"
    subprocess.run(["node", run_path, "--pack", pack, "--map-index", map_index, "--all"],
                   cwd=args.frontend, check=True)
    renders = work / "overhead"
    run(TOOLS / "archive_overhead_bake.py", "--pack", pack, "--dest", renders, "--clear-pack")
    expected = {row["key"] for row in json.loads((pack / "index.json").read_bytes())["maps"].values()}
    actual = {path.name.removesuffix(".meta.json") for path in renders.glob("*.meta.json")}
    if expected != actual:
        raise ValueError(f"Overhead bake differs from the map roster: {sorted(expected ^ actual)}")
    for key in expected:
        if json.loads((renders / f"{key}.meta.json").read_bytes()).get("ground") is not True:
            raise ValueError(f"Overhead bake did not include ground: {key}")
    run(TOOLS / "composite_overhead.py", "--pack", pack, "--render-dir", renders,
        "--base-dir", work / "data/cache/maps", "--map-index", map_index, "--all", "--write")
    run(TOOLS / "materialize_destructible_variants.py", "--pack", pack, "--map-index",
        map_index, "--cache-maps", work / "data/cache/maps")
    run(TOOLS / "export_2d_basemaps.py", "--pack", pack, "--out", work / "map2d",
        "--manifest", work / "map2d-manifest.json")
    export_bases(pack, args.game_data)


def full_source(args):
    client = args.game_data
    if args.work.is_relative_to(client) or client.is_relative_to(args.work):
        raise ValueError("Build workspace must be separate from the frozen client")
    validate_dataset_id(args.dataset_id)
    os.environ["WOTB_CLIENT_SNAPSHOT"] = "1"
    os.environ["WOTB_CLIENT_DATA"] = str(client)
    os.environ["WOTB_PINNED_LOCALIZATIONS"] = os.pathsep.join(map(str, args.localizations))
    localization_files = [
        {path.name: sha256_file(path) for path in sorted(directory.glob("*.yaml"))}
        for directory in args.localizations
    ]
    if any(not files for files in localization_files):
        raise ValueError("Each localization directory must contain frozen YAML files")
    snapshot = verify_snapshot(client, args.snapshot)
    build = client_version(client)
    if not build:
        raise ValueError("Missing client build")
    return snapshot, build, localization_files


def full(args):
    work = args.work
    source = full_source(args)
    work.mkdir(parents=True, exist_ok=False)
    bridge, roster = collect_core(args, work)
    (work / "data/cache").mkdir()
    with ThreadPoolExecutor(max_workers=2) as pool:
        maps = pool.submit(export_maps, args, work)
        export_vehicle_assets(args, work, roster)
        map_index = maps.result()
    assemble_full(args, bridge, map_index, source)


def assemble_full(args, bridge, map_index, source):
    work = args.work
    snapshot, build, localization_files = source
    data = work / "data"
    pack = work / "pack"
    version = json.loads((data / "data_version.json").read_bytes())
    version.update(game_version=build, client_build=build, client_snapshot_sha256=snapshot)
    version["export_source"] = {
        "schema": 1, "snapshot_sha256": snapshot, "bridge_sha256": sha256_file(bridge),
        "supplement_sha256": sha256_file(args.supplement), "agent_sha256": sha256_file(args.agent_bin),
        "research_sha256": sha256_file(data / "research/meta.json"),
        "localization_files": localization_files,
    }
    if args.unavailable_model_parts is not None:
        version["export_source"]["unavailable_model_parts"] = sorted(
            json.loads(args.unavailable_model_parts.read_bytes()))
    write_json(data / "data_version.json", version)
    run(ROOT / "scripts/export_asset_pack.py", "--data", data, "--out", pack,
        "--map-index", map_index, "--dataset-id", args.dataset_id,
        *(item for name in ("camouflage", "attachments", "garage") for item in
          (f"--{name}-dir", work / "viewer" / name)))
    sync_tree(pack, "sound/wpn", work / "sound")
    derive_maps(args, work, map_index, pack)
    status = data / "cache/models/_export_status.json"
    absent = authored_track_absences(status)
    require_coverage(pack / "glb", pack / "ui", absent)
    if absent:
        version["no_authored_track_damage"] = sorted(absent)
    seal(pack, version)
    finish(args, pack)


def finish(args, pack):
    args.pack = pack
    if args.release:
        command_stamp(args)
        verify_dataset(pack, full=True)
    print(f"Validated dataset: {pack}", flush=True)


def incremental(args):
    from plan_data_version import digest_dir, source_digest

    validate_dataset_id(args.dataset_id)
    if args.work.is_relative_to(args.base_pack) or args.work.is_relative_to(args.game_data):
        raise ValueError("Build workspace must be separate from the base pack and frozen client")
    plan = json.loads(args.plan.read_bytes())
    if not plan.get("strict_source_sha256") or plan["planes"].get("maps-deferred"):
        raise ValueError("Incremental export requires a strict plan with all map changes")
    if source_digest(digest_dir(args.game_data)) != plan["strict_source_sha256"]:
        raise ValueError("The frozen client differs from the source plan")
    verify_dataset(args.base_pack, full=True)
    args.work.mkdir(parents=True, exist_ok=False)
    pack = args.work / "pack"
    optional = ("pb_dir", "gun_mask_slices")
    run(TOOLS / "apply_data_version.py", "--base-pack", args.base_pack, "--out-pack", pack,
        "--game-data", args.game_data, "--bridge", args.bridge, "--plan", args.plan,
        "--map-index", args.map_index, "--render-dir", args.render_dir,
        "--agent-bin", args.agent_bin, "--dataset-id", args.dataset_id, "--jobs", args.jobs,
        *(item for name in optional if getattr(args, name) is not None
          for item in ("--" + name.replace("_", "-"), getattr(args, name))))
    args.pack = pack
    args.export_all = None
    finalize(args)
    finish(args, pack)


def existing_path(value):
    return Path(value).resolve(strict=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_subparsers(dest="mode", required=True)
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--game-data", type=existing_path, required=True)
    common.add_argument("--agent-bin", type=existing_path, required=True)
    common.add_argument("--work", type=lambda value: Path(value).resolve(), required=True)
    common.add_argument("--jobs", type=int, default=4)
    common.add_argument("--dataset-id", required=True)
    common.add_argument("--release", help="Stamp this new immutable release ID after validation")
    common.add_argument("--variant")
    common.add_argument("--label")
    common.set_defaults(game_version=None, min_client=None, notes=None, status="active", dry_run=False)
    command = modes.add_parser("full", parents=[common],
                               help="Rebuild every domain from a verified Data snapshot")
    command.add_argument("--snapshot", type=existing_path, required=True)
    command.add_argument("--frontend", type=existing_path, required=True)
    command.add_argument("--vgmstream", type=existing_path, required=True)
    command.add_argument("--bridge", type=existing_path)
    command.add_argument("--supplement", type=existing_path, default=ROOT / "data/local_pb_supplement.json")
    command.add_argument("--localizations", type=existing_path, action="append", default=[])
    command.add_argument("--unavailable-model-parts", type=existing_path,
                         help="Reviewed [tank, turret local, gun local, part, node] asset gaps")
    command.set_defaults(export=full)
    overlay = modes.add_parser("incremental", parents=[common],
                               help="Apply a strict source plan and validate the completed candidate")
    overlay.add_argument("--base-pack", type=existing_path, required=True)
    overlay.add_argument("--bridge", type=existing_path, required=True)
    overlay.add_argument("--plan", type=existing_path, required=True)
    overlay.add_argument("--map-index", type=existing_path, default=ROOT / "map_index.json")
    overlay.add_argument("--render-dir", type=existing_path, default=ROOT / "release/overhead-bake")
    overlay.add_argument("--pb-dir", type=existing_path)
    overlay.add_argument("--gun-mask-slices", type=existing_path)
    for name in VIEWER:
        overlay.add_argument(f"--{name}-dir", type=existing_path)
    overlay.set_defaults(export=incremental)
    args = parser.parse_args()
    if args.jobs < 1:
        parser.error("--jobs must be positive")
    try:
        args.export(args)
    except (ValueError, OSError, KeyError, ReleaseError, subprocess.CalledProcessError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
