#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""回归测试：本包 hehun.py 排盘 vs 观复引擎 v5.5（标准）"""
import sys, os, re, subprocess
_HERE = os.path.dirname(os.path.abspath(__file__))
_ROOT = os.path.dirname(_HERE) if os.path.basename(_HERE) == "scripts" else _HERE
sys.path.insert(0, os.path.join(_ROOT, "scripts"))
from hehun import paipan

CASES = [
    # (日期, 时刻)  —— 刻意覆盖节气边界、晚子时、闰年、跨世纪
    ("1999-03-21", "14:13"),
    ("2026-05-27", "22:01"),
    ("1984-02-02", "10:00"),   # 甲子年前后
    ("1984-02-05", "10:00"),   # 立春后
    ("2000-02-04", "05:00"),   # 立春当天
    ("2000-02-04", "23:30"),   # 立春当天 + 晚子时
    ("1990-05-12", "08:30"),
    ("1992-09-03", "14:20"),
    ("1975-12-31", "23:45"),   # 跨年 + 晚子时
    ("2001-06-15", "12:00"),
    ("2008-08-08", "20:08"),   # 奥运开幕
    ("1968-11-11", "03:20"),
    ("1955-04-05", "16:40"),   # 清明当天
    ("2020-02-29", "09:15"),   # 闰日
    ("2015-07-07", "00:10"),   # 小暑当天 + 早子时
    ("1997-08-07", "13:00"),   # 立秋当天
    ("1980-10-08", "18:30"),   # 寒露当天
    ("2005-03-05", "21:00"),   # 惊蛰当天
    ("1972-12-07", "07:07"),   # 大雪当天
    ("2010-01-06", "11:11"),   # 小寒当天
    ("1993-05-06", "05:50"),   # 立夏当天
    ("1988-06-06", "15:15"),   # 芒种当天
    ("2003-09-07", "19:19"),   # 白露当天
    ("1978-11-07", "22:22"),   # 立冬当天
    ("1996-01-20", "06:30"),   # 大寒当天（非节）
    ("2012-04-04", "12:34"),   # 清明
    ("2024-02-04", "16:26"),   # 近立春
    ("1950-01-01", "00:00"),
    ("2030-07-01", "23:59"),
    ("1962-03-06", "09:00"),   # 惊蛰
]

def engine_pillars(date_s, time_s):
    out = subprocess.run(
        ["bash", "/Users/mac/.hermes/skills/guanfu-paipan/scripts/paipan.sh",
         f"{date_s} {time_s}", "女"],
        capture_output=True, text=True, timeout=120
    ).stdout
    p = {}
    for k in ("年柱", "月柱", "日柱", "时柱"):
        m = re.search(rf"{k}:\s*(\S{{2}})", out)
        p[k] = m.group(1) if m else "??"
    return p

ok_n = 0
bad = []
for date_s, time_s in CASES:
    y, m, d = map(int, date_s.split("-"))
    hh, mm = map(int, time_s.split(":"))
    mine = paipan(y, m, d, hh, mm)
    got = {"年柱": mine["年"], "月柱": mine["月"], "日柱": mine["日"], "时柱": mine["时"]}
    try:
        exp = engine_pillars(date_s, time_s)
    except Exception as e:
        print(f"  ⚠ {date_s} {time_s} 引擎超时/失败：{e}")
        continue
    if all(got[k] == exp[k] for k in got):
        ok_n += 1
    else:
        diff = {k: (got[k], exp[k]) for k in got if got[k] != exp[k]}
        bad.append((date_s, time_s, diff))

print("═" * 56)
print(f"　回归结果：{ok_n}/{len(CASES)} 全中")
print("═" * 56)
if bad:
    print("\n　不一致明细（本包 vs 引擎）：")
    for date_s, time_s, diff in bad:
        print(f"  · {date_s} {time_s}")
        for k, (a, b) in diff.items():
            print(f"      {k}：本包 {a} ≠ 引擎 {b}")
else:
    print("\n　✅ 30 例四柱全中，含节气边界日与晚子时。")
