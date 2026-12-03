#!/usr/bin/env python3
"""`tools/export_tank_suspension.parse_physical_wheels` 的回归锁（纯函数）。

11.22 起部分车把 base64 `wheels` 块换成行内 `physicalWheels` 列表。映射口径
（docs/tank-suspension-client-re.md §2/§六）：flag=movable、a=up、b=down；
outside/trackIndex/trackOffset 语义未取证——非零必须 fail-closed。
"""
from __future__ import annotations

import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

import export_tank_suspension as S  # noqa: E402


def main() -> None:
    raw = ("[{down: 0.050000, movable: false, outside: false, trackIndex: 0, "
           "trackOffset: 0.000000, up: 0.090000}, {down: 0.040000, movable: true, "
           "outside: false, trackIndex: 0, trackOffset: 0.000000, up: 0.129703}]")
    assert S.parse_physical_wheels(raw) == [[0, 0.09, 0.05], [1, 0.1297, 0.04]]

    bad = raw.replace("outside: false", "outside: true", 1)
    try:
        S.parse_physical_wheels(bad)
    except S.SuspensionParseError:
        pass
    else:
        raise AssertionError("outside=true must fail closed")

    bad = raw.replace("trackIndex: 0", "trackIndex: 1", 1)
    try:
        S.parse_physical_wheels(bad)
    except S.SuspensionParseError:
        pass
    else:
        raise AssertionError("trackIndex!=0 must fail closed")

    try:
        S.parse_physical_wheels("[]")
    except S.SuspensionParseError:
        pass
    else:
        raise AssertionError("empty physicalWheels must fail closed")
    print("physical wheels tests: PASS")


if __name__ == "__main__":
    main()
