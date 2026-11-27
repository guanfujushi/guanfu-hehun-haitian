#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
八字合婚姻缘 · 排盘与合参引擎
纯 Python 标准库实现，零第三方依赖。

设计原则：
  1. 历法、干支、节气全部由脚本确定性计算，不依赖任何模型的"心算"。
  2. 输出只给"合在哪／磨在哪／怎么处"三段白话，不给方法论、不给断言。
  3. 不联网、不写文件、不收集任何信息。

用法：
  python3 hehun.py 1990-05-12 08:30 男 1992-09-03 14:20 女
"""
import sys, math, json
from datetime import datetime, timedelta

# ─────────────────────────── 基础常量 ───────────────────────────
TIANGAN = "甲乙丙丁戊己庚辛壬癸"
DIZHI   = "子丑寅卯辰巳午未申酉戌亥"

GAN_WX  = {"甲":"木","乙":"木","丙":"火","丁":"火","戊":"土",
           "己":"土","庚":"金","辛":"金","壬":"水","癸":"水"}
ZHI_WX  = {"子":"水","丑":"土","寅":"木","卯":"木","辰":"土","巳":"火",
           "午":"火","未":"土","申":"金","酉":"金","戌":"土","亥":"水"}

WX_SHENG = {"木":"火","火":"土","土":"金","金":"水","水":"木"}   # 我生
WX_KE    = {"木":"土","土":"水","水":"火","火":"金","金":"木"}   # 我克

# 天干五合
GAN_HE = {frozenset(("甲","己")):"土", frozenset(("乙","庚")):"金",
          frozenset(("丙","辛")):"水", frozenset(("丁","壬")):"木",
          frozenset(("戊","癸")):"火"}
# 天干相冲（四冲）
GAN_CHONG = [frozenset(p) for p in (("甲","庚"),("乙","辛"),("丙","壬"),("丁","癸"))]

# 地支六合
ZHI_HE = {frozenset(("子","丑")):"土", frozenset(("寅","亥")):"木",
          frozenset(("卯","戌")):"火", frozenset(("辰","酉")):"金",
          frozenset(("巳","申")):"水", frozenset(("午","未")):"土"}
# 地支六冲
ZHI_CHONG = [frozenset(p) for p in (("子","午"),("丑","未"),("寅","申"),
                                    ("卯","酉"),("辰","戌"),("巳","亥"))]
# 地支六害
ZHI_HAI = [frozenset(p) for p in (("子","未"),("丑","午"),("寅","巳"),
                                  ("卯","辰"),("申","亥"),("酉","戌"))]
# 三合局
SANHE = [("申","子","辰","水"),("亥","卯","未","木"),
         ("寅","午","戌","火"),("巳","酉","丑","金")]
# 三刑
SANXING = [("寅","巳","申"),("丑","戌","未")]
ZIXING  = {"辰","午","酉","亥"}          # 自刑

# ─────────────────────────── 天文：太阳视黄经 ───────────────────────────
def julian_day(y, m, d, hour=12.0):
    """公历 → 儒略日（hour 为当地真太阳时近似，取 0-24）"""
    if m <= 2:
        y -= 1
        m += 12
    a = y // 100
    b = 2 - a + a // 4
    return int(365.25 * (y + 4716)) + int(30.6001 * (m + 1)) + d + b - 1524.5 + hour / 24.0

def sun_longitude(jd):
    """太阳视黄经（度，0-360）。Meeus 简化式，精度约 0.01°。"""
    t = (jd - 2451545.0) / 36525.0
    l0 = 280.46646 + 36000.76983 * t + 0.0003032 * t * t
    m  = 357.52911 + 35999.05029 * t - 0.0001537 * t * t
    c  = ((1.914602 - 0.004817 * t - 0.000014 * t * t) * math.sin(math.radians(m))
          + (0.019993 - 0.000101 * t) * math.sin(math.radians(2 * m))
          + 0.000289 * math.sin(math.radians(3 * m)))
    true_long = l0 + c
    omega = 125.04 - 1934.136 * t
    return (true_long - 0.00569 - 0.00478 * math.sin(math.radians(omega))) % 360.0

def find_solar_term(year, target_lon):
    """求某年太阳视黄经达到 target_lon（度）的儒略日时刻。

    初值：以该年春分（3/20，黄经 0°）为锚，按黄经差折算天数。
      · target ≥ 270°（立春 315°、雨水 330°、惊蛰 345°）落在**年初**，需从春分往前推；
      · target < 270° 落在春分之后，往后推。
    """
    base = julian_day(year, 3, 20, 12.0)
    offset = ((target_lon - 360.0) if target_lon >= 270 else target_lon) / 0.98565
    est = base + offset
    for _ in range(12):
        lon = sun_longitude(est)
        diff = ((lon - target_lon) + 180.0) % 360.0 - 180.0
        if abs(diff) < 1e-6:
            break
        est -= diff / 0.98565
    return est

# ─────────────────────────── 节气与月令 ───────────────────────────
# (节气黄经, 月支)  —— 以「节」为界（非中气）
JIE_TABLE = [(315,"寅"),(345,"卯"),(15,"辰"),(45,"巳"),(75,"午"),(105,"未"),
             (135,"申"),(165,"酉"),(195,"戌"),(225,"亥"),(255,"子"),(285,"丑")]

def month_branch(jd):
    """按太阳黄经判月令（精确到度，等价于按节气分界）。"""
    lon = sun_longitude(jd)
    # 从立春 315° 起每 30° 一个月令
    idx = int(((lon - 315.0) % 360.0) // 30.0)
    return "寅卯辰巳午未申酉戌亥子丑"[idx], idx

def nearest_jie_gap(jd_ut):
    """返回出生时刻距最近一个「节」（月柱分界）的天数差绝对值。

    用于边界提醒：纯天文算法有约 ±6 分钟的固有精度，
    落在节气交接附近的出生时刻，年月柱需以权威万年历复核。
    """
    lon = sun_longitude(jd_ut)
    # 最近的下一个 15° 整数倍（节气点）与上一个
    lower = math.floor(lon / 15.0) * 15.0
    upper = lower + 15.0
    best = 1e9
    for target in (lower % 360.0, upper % 360.0):
        try:
            # 在该年前后找该节气，取最接近者
            est = jd_ut
            for _ in range(8):
                l2 = sun_longitude(est)
                d = ((l2 - target) + 180.0) % 360.0 - 180.0
                if abs(d) < 1e-6:
                    break
                est -= d / 0.98565
            best = min(best, abs(est - jd_ut))
        except Exception:
            pass
    return best

# ─────────────────────────── 排盘 ───────────────────────────
def paipan(y, m, d, hh, mm):
    """四柱排盘。返回年/月/日/时 干支字典。

    时区：出生时刻按东八区（UTC+8）理解；天文计算统一换算为 UT 再比对节气。
    """
    hour_f = hh + mm / 60.0
    jd_ut = julian_day(y, m, d, hour_f) - 8.0 / 24.0   # 北京时 → UT

    # ── 日柱：以 1999-03-21 = 壬申(index 8) 校准，公式 (JDN + 49) % 60
    #    晚子时（23:00 后）日柱进次日（当地日期为准，不做时区换算）
    jd_for_day = julian_day(y, m, d, 0.0)
    if hh >= 23:
        jd_for_day += 1
    jdn = int(jd_for_day + 0.5)
    day_idx = (jdn + 49) % 60
    day_gan, day_zhi = TIANGAN[day_idx % 10], DIZHI[day_idx % 12]

    # ── 年柱：以立春（黄经 315°，UT）为界
    lichun_jd = find_solar_term(y, 315.0)
    if jd_ut < lichun_jd:
        year_for_pillar = y - 1
    else:
        year_for_pillar = y
    year_idx = (year_for_pillar - 1984) % 60
    year_gan, year_zhi = TIANGAN[year_idx % 10], DIZHI[year_idx % 12]

    # ── 月柱：月支由节气定；月干由年干五虎遁
    mb, midx = month_branch(jd_ut)
    # 五虎遁：甲己丙寅、乙庚戊寅、丙辛庚寅、丁壬壬寅、戊癸甲寅
    yg_idx = TIANGAN.index(year_gan)
    start_gan = {0:2, 5:2, 1:4, 6:4, 2:6, 7:6, 3:8, 8:8, 4:0, 9:0}[yg_idx]  # 寅月的天干序号
    month_gan = TIANGAN[(start_gan + midx) % 10]

    # ── 时柱：五鼠遁（甲己甲子、乙庚丙子、丙辛戊子、丁壬庚子、戊癸壬子）
    dg_idx = TIANGAN.index(day_gan)
    zhi_hour = int(((hour_f + 1) % 24) // 2)          # 23-1 子时、1-3 丑时…
    hour_zhi = DIZHI[zhi_hour]
    start_gan_h = {0:0, 5:0, 1:2, 6:2, 2:4, 7:4, 3:6, 8:6, 4:8, 9:8}[dg_idx]
    hour_gan = TIANGAN[(start_gan_h + zhi_hour) % 10]

    return {
        "年": year_gan + year_zhi, "月": month_gan + mb,
        "日": day_gan + day_zhi,   "时": hour_gan + hour_zhi,
        "_meta": {"day_idx": day_idx, "solar_lon": round(sun_longitude(jd_ut), 4),
                  "month_branch": mb, "lichun_gap_days": round(jd_ut - lichun_jd, 4),
                  "jie_gap_days": round(nearest_jie_gap(jd_ut), 5)}
    }

# ─────────────────────────── 关系判定 ───────────────────────────
def shishen(day_gan, other_gan):
    """以日干为我，判 other_gan 的十神。"""
    me, it = GAN_WX[day_gan], GAN_WX[other_gan]
    same_polarity = (TIANGAN.index(day_gan) % 2) == (TIANGAN.index(other_gan) % 2)
    if me == it:                       return "比肩" if same_polarity else "劫财"
    if WX_SHENG[me] == it:             return "食神" if same_polarity else "伤官"
    if WX_KE[me] == it:                return "偏财" if same_polarity else "正财"
    if WX_KE[it] == me:                return "七杀" if same_polarity else "正官"
    if WX_SHENG[it] == me:             return "偏印" if same_polarity else "正印"
    return "?"

def analyze_gan_pair(g1, g2):
    key = frozenset((g1, g2))
    if key in GAN_HE:   return ("合", f"{g1}{g2}相合，合化{ GAN_HE[key] }")
    if key in GAN_CHONG:return ("冲", f"{g1}{g2}相冲")
    return ("平", "")

def analyze_zhi_pair(z1, z2):
    key = frozenset((z1, z2))
    if z1 == z2 and z1 in ZIXING:   return ("自刑", f"{z1}{z1}自刑")
    if key in ZHI_HE:               return ("合", f"{z1}{z2}六合，合化{ ZHI_HE[key] }")
    if key in ZHI_CHONG:            return ("冲", f"{z1}{z2}相冲")
    if key in ZHI_HAI:              return ("害", f"{z1}{z2}相害")
    for a, b, c in SANXING:
        if z1 in (a, b, c) and z2 in (a, b, c) and z1 != z2:
            return ("刑", f"{z1}{z2}相刑")
    return ("平", "")

# ─────────────────────────── 合参 ───────────────────────────
def hehun(p1, p2):
    """两盘合参：逐层比对，收集「合点」与「磨点」。"""
    gans1 = [p1["年"][0], p1["月"][0], p1["日"][0], p1["时"][0]]
    gans2 = [p2["年"][0], p2["月"][0], p2["日"][0], p2["时"][0]]
    zhis1 = [p1["年"][1], p1["月"][1], p1["日"][1], p1["时"][1]]
    zhis2 = [p2["年"][1], p2["月"][1], p2["日"][1], p2["时"][1]]
    names = ["年", "月", "日", "时"]

    he_points, mo_points = [], []

    # ① 天干层
    for i, g1 in enumerate(gans1):
        for j, g2 in enumerate(gans2):
            kind, desc = analyze_gan_pair(g1, g2)
            if kind == "合":
                he_points.append({"层": "天干", "位": f"{names[i]}×{names[j]}", "象": desc,
                                  "weight": 3 if (i == 2 or j == 2) else 2})
            elif kind == "冲":
                mo_points.append({"层": "天干", "位": f"{names[i]}×{names[j]}", "象": desc,
                                  "weight": 2})

    # ② 地支层
    for i, z1 in enumerate(zhis1):
        for j, z2 in enumerate(zhis2):
            kind, desc = analyze_zhi_pair(z1, z2)
            if kind == "合":
                he_points.append({"层": "地支", "位": f"{names[i]}×{names[j]}", "象": desc,
                                  "weight": 3 if (i == 2 or j == 2) else 2})
            elif kind in ("冲", "刑", "害", "自刑"):
                w = {"冲": 3, "刑": 2, "害": 2, "自刑": 1}[kind]
                if i == 2 or j == 2:
                    w += 1
                mo_points.append({"层": "地支", "位": f"{names[i]}×{names[j]}", "象": desc,
                                  "weight": w})

    # ③ 日干对日干（对方在我眼里的角色）
    role_1to2 = shishen(p1["日"][0], p2["日"][0])
    role_2to1 = shishen(p2["日"][0], p1["日"][0])

    # ④ 夫妻宫（日支）互看
    fuqi_1 = analyze_zhi_pair(p1["日"][1], p2["日"][1])

    # ⑤ 五行互补：一方缺的五行，另一方的天干地支有没有
    def wuxing_count(p):
        c = {}
        for g in (p["年"][0], p["月"][0], p["日"][0], p["时"][0]):
            c[GAN_WX[g]] = c.get(GAN_WX[g], 0) + 1
        for z in (p["年"][1], p["月"][1], p["日"][1], p["时"][1]):
            c[ZHI_WX[z]] = c.get(ZHI_WX[z], 0) + 1
        return c

    c1, c2 = wuxing_count(p1), wuxing_count(p2)
    lack1 = [w for w in "木火土金水" if c1.get(w, 0) == 0]
    lack2 = [w for w in "木火土金水" if c2.get(w, 0) == 0]
    fill_1by2 = [w for w in lack1 if c2.get(w, 0) > 0]
    fill_2by1 = [w for w in lack2 if c1.get(w, 0) > 0]

    return {
        "合点": he_points, "磨点": mo_points,
        "角色": {"你对TA": role_1to2, "TA对你": role_2to1},
        "夫妻宫": fuqi_1,
        "五行": {"你缺": lack1, "TA缺": lack2,
                 "TA补上你的": fill_1by2, "你补上TA的": fill_2by1},
    }

# ─────────────────────────── 白话输出 ───────────────────────────
ROLE_PLAIN = {
    "比肩": "像同门师兄弟，肩膀一样高，好相处但也容易互不相让",
    "劫财": "像抢同一个碗的伙伴，亲近是真亲近，抢起来也是真抢",
    "食神": "能让你放松的人——待在一起就想说闲话、想吃点好的",
    "伤官": "有点难驯，你既被吸引又忍不住想挑刺",
    "偏财": "有本事、有资源，能带你看世界",
    "正财": "靠得住，是能一起过日子的人",
    "七杀": "有压迫感又让你服气——紧张，但放不下",
    "正官": "讲规矩，能给你名分和秩序",
    "偏印": "有点看不透，像隔着一层雾，但总在你想不到的地方懂你",
    "正印": "像家里人，会照顾你、护着你，相处起来踏实",
}

def render(p1, p2, s):
    out = []
    n_he = sum(x["weight"] for x in s["合点"])
    n_mo = sum(x["weight"] for x in s["磨点"])

    out.append("━━━ 一 · 合在哪 ━━━")
    if s["合点"]:
        top = sorted(s["合点"], key=lambda x: -x["weight"])[:4]
        for x in top:
            out.append(f"· {x['位']}　{x['象']}")
        out.append("")
        out.append("这说明：你们之间有几处是天生对得上的——"
                   "这些地方不用磨合，一开口就懂。日子过得顺，靠的就是这几处。")
    else:
        out.append("· 明面上没有明显的相合之处。")
        out.append("这不等于不好，只是说你们的默契不是天生的，是一点点攒出来的。")

    # 五行互补
    wx = s["五行"]
    if wx["TA补上你的"] or wx["你补上TA的"]:
        out.append("")
        parts = []
        if wx["TA补上你的"]:
            parts.append("TA那里有" + "、".join(wx["TA补上你的"]) + "，正好是你盘里没有的")
        if wx["你补上TA的"]:
            parts.append("你那里有" + "、".join(wx["你补上TA的"]) + "，正好是TA缺的")
        out.append("· 五行上：" + "；".join(parts) + "。")
        out.append("  这种互补比相合更长久——不是像，是刚好能填上。")

    out.append("")
    out.append("━━━ 二 · 磨在哪 ━━━")
    if s["磨点"]:
        top = sorted(s["磨点"], key=lambda x: -x["weight"])[:4]
        for x in top:
            out.append(f"· {x['位']}　{x['象']}")
        out.append("")
        out.append("这些不是判决书，是提醒：")
        out.append("· 出现在日柱的（日×日、月×日），是过日子里最常碰的那根刺；")
        out.append("· 出现在年月柱的，多半跟各自的家庭、长辈、老习惯有关系，不是你们两个人的事；")
        out.append("· 冲是正面顶上，刑是暗里较劲，害是话到嘴边变了味。三种，应对方法不一样。")
    else:
        out.append("· 明面上没有明显的冲、刑、害。")
        out.append("这不代表没矛盾，是说你们的矛盾不在盘上写着，全在日常里。")

    out.append("")
    out.append("━━━ 三 · 怎么处 ━━━")
    r = s["角色"]
    out.append(f"· TA在你眼里：{ROLE_PLAIN.get(r['你对TA'], r['你对TA'])}。")
    out.append(f"· 你在TA眼里：{ROLE_PLAIN.get(r['TA对你'], r['TA对你'])}。")
    fq = s["夫妻宫"]
    if fq[0] == "合":
        out.append(f"· 两个人的夫妻宫（日支）{fq[1]}——这一处是根，吵架归吵架，地基还在。")
    elif fq[0] in ("冲", "刑", "害"):
        out.append(f"· 两个人的夫妻宫（日支）{fq[1]}——这一处要格外上心。"
                   "夫妻宫一动，多半是「住在哪里、跟谁住、怎么过日子」这类事上起分歧，"
                   "不是不爱，是节奏对不上。提前把这件事说开，比事后补容易。")
    else:
        out.append("· 两个人的夫妻宫（日支）没有明显冲合——日子平，但也要人主动去加温。")

    out.append("")
    out.append("━━━━━━━━━━━━━━━━━━━━━━━━")
    out.append("一句话总结：")
    if n_he > n_mo * 1.5:
        out.append("合的力量大过磨的——这种人在一起，多半是越过越顺，"
                   "难的是开头那几年彼此不信。")
    elif n_mo > n_he * 1.5:
        out.append("磨的地方多过合的——不是不能在一起，是必须提前把话说透，"
                   "靠忍是不行的，靠讲道理才行。")
    else:
        out.append("合与磨差不多——这是大多数真实婚姻的样子："
                   "有几处天生就懂，也有几处要吵很多年才懂。")
    out.append("")
    out.append("※ 本结果为民俗文化参考，不构成婚恋或任何决策依据。"
               "两个人的日子怎么过，最终由你们自己决定。")
    return "\n".join(out)

# ─────────────────────────── 入口 ───────────────────────────
def parse_args(argv):
    if len(argv) < 7:
        print(__doc__)
        sys.exit(1)
    def tok(s):
        d = datetime.strptime(s.strip(), "%Y-%m-%d")
        return d.year, d.month, d.day
    y1, m1, d1 = tok(argv[1]); hh1, mm1 = map(int, argv[2].split(":"))
    g1 = argv[3].strip()
    y2, m2, d2 = tok(argv[4]); hh2, mm2 = map(int, argv[5].split(":"))
    g2 = argv[6].strip()
    return (y1,m1,d1,hh1,mm1,g1), (y2,m2,d2,hh2,mm2,g2)

def main():
    a, b = parse_args(sys.argv)
    p1 = paipan(*a[:5]); p2 = paipan(*b[:5])
    s = hehun(p1, p2)

    print("═" * 46)
    print(f"　甲方（{a[5]}）　{p1['年']}　{p1['月']}　{p1['日']}　{p1['时']}")
    print(f"　乙方（{b[5]}）　{p2['年']}　{p2['月']}　{p2['日']}　{p2['时']}")
    print("═" * 46)

    # 节气边界提醒（宁可提示核对，不悄悄错判）
    warns = []
    for label, p in (("甲方", p1), ("乙方", p2)):
        gap_min = p["_meta"]["jie_gap_days"] * 24 * 60
        if gap_min < 30:
            warns.append(f"· {label}出生时刻距最近节气仅 {gap_min:.0f} 分钟")
    if warns:
        print()
        print("⚠ 出生时刻贴近节气交接（本算法精度约 ±6 分钟）：")
        for w in warns:
            print("  " + w)
        print("  年柱、月柱请以权威万年历复核一次；日柱与时柱不受影响。")

    print()
    print(render(p1, p2, s))

if __name__ == "__main__":
    main()
