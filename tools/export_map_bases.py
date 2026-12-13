"""Export per-map mode bases (capture points) from the client map scene.

Mirrors the semantics of the WotbTools `extract_map_bases.py` extractor exactly (strategicpoint
→ Supremacy A/B/C by baseID, controlpoint → Encounter/Assault defender point, variant labels
grouped by minimal numeric suffix) but emits ONE dataset asset per map:

    {"supremacy": [...], "assault": [...], "variants": {...}?>

so the frontend can read bases from the dataset instead of its bundled table, letting new maps
ship their bases without a frontend release.
"""

import argparse
import json
import pathlib
import re
import sys
from typing import Any

TOOLS = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(TOOLS / "wotbtools"))

from wotb_sc2 import (  # noqa: E402
    decode_dvpl,
    entity_position,
    entity_properties,
    read_sc2,
    scene_entities,
)

SUPREMACY_BASE_IDS = ["A", "B", "C", "D"]
VARIANT_LABEL_RE = re.compile(r"^([A-Za-z]+)(\d+)$")


class ExtractError(RuntimeError):
    pass


def capture_points(raw: bytes, map_code: str):
    points = []
    for entity in scene_entities(read_sc2(decode_dvpl(raw))):
        properties = entity_properties(entity)
        point_type = properties.get("type")
        if point_type not in ("strategicpoint", "controlpoint"):
            continue
        position = entity_position(entity)
        if position is None:
            continue
        label = None
        components = entity.get("components") or {}
        if isinstance(components, dict):
            for component in components.values():
                if not isinstance(component, dict):
                    continue
                if component.get("comp.typename") != "LabelComponent":
                    continue
                labels = component.get("lc.labels") or []
                if len(labels) == 1:
                    label = str(labels[0])
        points.append((str(point_type), properties, position, label))
    return points


def base_variant_label(points, map_code):
    suffixes = []
    for _point_type, _properties, _position, label in points:
        if label is None:
            continue
        match = VARIANT_LABEL_RE.match(label)
        if not match:
            raise ExtractError(f"{map_code}: variant label {label!r} is not <letters><number>")
        suffixes.append((int(match.group(2)), label))
    return min(suffixes)[1] if suffixes else None


def select_base_variant_points(points, map_code):
    base_label = base_variant_label(points, map_code)
    return [
        point for point in points
        if point[3] is None or base_label is None or point[3] == base_label
    ]


def round4(value):
    return round(float(value), 4)


def group_points(points, map_code):
    supremacy, assault = [], []
    for point_type, properties, (x, y, _z), _label in points:
        radius = properties.get("radius")
        if point_type == "strategicpoint":
            index = properties.get("baseID")
            if not isinstance(index, int) or not 0 <= index < len(SUPREMACY_BASE_IDS):
                raise ExtractError(f"{map_code}: strategicpoint has unusable baseID {index!r}")
            supremacy.append({
                "baseId": SUPREMACY_BASE_IDS[index],
                "x": round4(x),
                "y": round4(y),
                "radius": round4(radius) if radius is not None else None,
            })
        else:
            team = properties.get("team")
            if team is not None and team not in (1, 2):
                raise ExtractError(f"{map_code}: assault point has unusable team {team!r}")
            assault.append({
                "x": round4(x),
                "y": round4(y),
                "radius": round4(radius) if radius is not None else None,
                "team": team,
            })
    supremacy.sort(key=lambda base: base["baseId"])
    seen = [base["baseId"] for base in supremacy]
    if len(seen) != len(set(seen)):
        raise ExtractError(f"{map_code}: duplicate Supremacy baseId in {seen}")
    if seen and seen != SUPREMACY_BASE_IDS[:len(seen)]:
        raise ExtractError(f"{map_code}: Supremacy baseIds are not contiguous from A: {seen}")
    assault.sort(key=lambda base: (base["x"], base["y"]))
    return {"supremacy": supremacy, "assault": assault}


def variant_groups(points, map_code):
    labels = sorted(
        {point[3] for point in points if point[3] is not None},
        key=lambda label: int(VARIANT_LABEL_RE.match(label).group(2)),
    )
    groups = {}
    for label in labels:
        subset = [point for point in points if point[3] is None or point[3] == label]
        groups[label] = group_points(subset, map_code)
    return groups


def extract_map(raw: bytes, map_code: str):
    points = capture_points(raw, map_code)
    base_label = base_variant_label(points, map_code)
    groups = variant_groups(points, map_code)
    base = groups[base_label] if base_label is not None else group_points(points, map_code)
    result = dict(base)
    if groups:
        result["variants"] = groups
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--scene", type=pathlib.Path, required=True,
                        help="<map_id>/<map_id>.sc2.dvpl in the client root")
    parser.add_argument("--map-code", required=True)
    parser.add_argument("--out", type=pathlib.Path, required=True)
    args = parser.parse_args()

    if not args.scene.exists():
        raise SystemExit(f"scene not found: {args.scene}")
    raw = args.scene.read_bytes()
    try:
        result = extract_map(raw, args.map_code)
    except ExtractError as error:
        raise SystemExit(str(error))
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(result, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(f"{args.map_code}: {len(result['supremacy'])} supremacy, {len(result['assault'])} assault "
          f"-> {args.out}")


if __name__ == "__main__":
    main()
