#!/usr/bin/env python3
"""`tools/extract_vehicles.rarity_flags` 的回归锁（纯函数，无客户端依赖）。

口径：收藏身份 = 客户端 list.xml tags 的 `collectible` 标记；金币价只决定 premium。
11.22 `A201_Jezevec` 是隐藏/测试车（`7500<gold/>` 后跟 `<price>0</price>`，重复
`<price>` last-wins ⇒ gold=False），但 tags 仍为 `collectible`，BlitzKit 同版 pb 也判
collector=True——价格覆盖不得改写收藏身份。
"""
from __future__ import annotations

import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

from extract_vehicles import rarity_flags  # noqa: E402


def main() -> None:
    assert rarity_flags(True, False) == {"is_premium": True, "is_collector": False}
    assert rarity_flags(True, True) == {"is_premium": False, "is_collector": True}
    # 11.22 Jezevec：0 价覆盖 + collectible tag。
    assert rarity_flags(False, True) == {"is_premium": False, "is_collector": True}
    assert rarity_flags(False, False) == {"is_premium": False, "is_collector": False}
    print("extract rarity tests: PASS")


if __name__ == "__main__":
    main()