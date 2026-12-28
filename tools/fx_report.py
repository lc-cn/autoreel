"""自影 · 效果层 A/B 复盘：按字幕风格、转场、关键词标注比较 2 秒跳出率和完播率。

效果层（tools/fx.py）每期抽一种组合，记在 history/发布记录.jsonl 的 fx 里；插件每晚把作品数据采集到 history/数据.jsonl。
这个脚本把两者对上（复用 analyze.py 的读取和口径），按效果分组出对比表，样本不够时明说还差多少。

    python3 tools/fx_report.py                  # 打印报表（默认最近 28 天发布、已满 2 天的作品）
    python3 tools/fx_report.py --days 56        # 放宽时间窗
    python3 tools/fx_report.py --channel kuaibao  # 只看一个频道
    python3 tools/fx_report.py --write          # 同时写进 history/周报/<日期>-效果层.md

口径（和 analyze.py 一致，复盘时不要临时放宽）：
  - 发布不满 2 天的作品数据还在变，不参与比较（列在「等数据」里）
  - 比例和时长按播放量加权（单条最多按 analyze.CAP 次算，免得一条爆款代表整组）；播放量取中位数
  - 「可信」= 两组都至少 MIN_N 期、且 2 秒跳出率差至少 GAP 个百分点；否则「待观察」
  - 效果是各频道各自抽的，频道本身的跳出率高低会混进来，所以另给一列「比频道平均」：
    每期先减去本频道同时间窗内所有作品（含没有效果层的）的平均值，再按效果分组平均，比原始数字更公平
  - 大字快剪（kinetic）没有底部字幕和标注，只参与转场比较
  - 抖音状态 144（没进推荐 / 不适宜公开）的作品数据不代表效果，剔除；143（之后被限互关可见）的保留，它被限前的数据是真实的
  - 按播放加权时一条爆款能单独撑起一组，所以「可信」还要过一道检查：去掉播放最高的那期再比一次，
    最好 / 最差的组不变、差距仍够，才算可信；否则降为「待观察」并写明是哪一期撑起来的
"""
import datetime
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import analyze  # noqa: E402
import fx  # noqa: E402

MIN_N, GAP, SETTLE_DAYS = analyze.MIN_N, analyze.GAP, analyze.SETTLE_DAYS
COLS = [("plays", "播放量（中位数）"), ("bounce2s", "2秒跳出率"), ("completion5s", "5秒完播率"), ("completion", "完播率"), ("avg_watch", "平均播放时长（秒）")]
DIMS = [("caption", "字幕风格", fx.CAPTIONS), ("transition", "转场", fx.TRANSITIONS), ("mark", "关键词标注", fx.MARKS)]


def wavg(pairs):
    pairs = [(x, w) for x, w in pairs if isinstance(x, (int, float))]
    return sum(x * w for x, w in pairs) / sum(w for _, w in pairs) if pairs else None


def weight(r):
    return min(analyze.CAP, max(1, r["m"].get("plays") or 1))


def variant(r, dim):
    f = r.get("fx") or {}
    if dim == "transition":
        t = f.get("transitions") or []
        return t[0] if t else None
    if r["format"] == "kinetic":  # 大字快剪固定 pop / none，不算字幕和标注的样本
        return None
    return f.get(dim)


def baselines(rows):
    """每个频道在时间窗内的平均跳出率 / 完播率（含没有效果层的作品），用来扣掉频道本身的高低。"""
    out = {}
    for ch in {r["channel"] for r in rows}:
        rs = [r for r in rows if r["channel"] == ch]
        out[ch] = {k: wavg([(r["m"].get(k), weight(r)) for r in rs]) for k in ("bounce2s", "completion5s", "completion")}
    return out


def agg(rs, base):
    out = {"n": len(rs)}
    for k, _ in COLS:
        if k == "plays":
            v = [r["m"]["plays"] for r in rs if isinstance(r["m"].get("plays"), (int, float))]
            out[k] = sorted(v)[len(v) // 2] if len(v) % 2 else (sum(sorted(v)[len(v) // 2 - 1:len(v) // 2 + 1]) / 2 if v else None)
        else:
            out[k] = wavg([(r["m"].get(k), weight(r)) for r in rs])
    for k in ("bounce2s", "completion5s"):
        out["d_" + k] = wavg([(r["m"][k] - base[r["channel"]][k], weight(r)) for r in rs
                               if isinstance(r["m"].get(k), (int, float)) and base.get(r["channel"], {}).get(k) is not None])
    return out


def f(k, v):
    if v is None:
        return "—"
    if k.startswith("d_"):
        return f"{v:+.1f}"
    if k in ("bounce2s", "completion5s", "completion"):
        return f"{v:.1f}%"
    return f"{v:.0f}" if k == "plays" else f"{v:.1f}"


def table(title, groups):
    head = (f"| {title} | 期数 | " + " | ".join(n for _, n in COLS) + " | 跳出率比频道平均 | 5秒完播比频道平均 |\n|"
            + "---|" * (len(COLS) + 4) + "\n")
    return head + "".join(f"| {g} | {a['n']} | " + " | ".join(f(k, a[k]) for k, _ in COLS) + f" | {f('d_bounce2s', a['d_bounce2s'])} | {f('d_completion5s', a['d_completion5s'])} |\n"
                          for g, a in groups)


def pick(groups):
    """返回 (最好组, 最差组, 差距, 是否够可信)；不够两组时返回 None。"""
    ok = [(g, a) for g, a in groups if a["d_bounce2s"] is not None and a["n"] > 0]
    if len(ok) < 2:
        return None
    best = min(ok, key=lambda x: x[1]["d_bounce2s"])
    worst = max(ok, key=lambda x: x[1]["d_bounce2s"])
    gap = worst[1]["d_bounce2s"] - best[1]["d_bounce2s"]
    return best, worst, gap, best[1]["n"] >= MIN_N and worst[1]["n"] >= MIN_N and gap >= GAP


def verdict(groups, robust=None):
    """按「比频道平均」的 2 秒跳出率比较（越低越好）；附 5 秒完播率作参考。
    robust = (去掉播放最高一期后的分组, 那一期的标题)：去掉后结论变了就降为待观察。"""
    p = pick(groups)
    if not p:
        return "只有一组有数据，还没法比较。"
    best, worst, gap, sure = p
    note = ""
    if sure and robust:
        q = pick(robust[0])
        if not q or not q[3] or q[0][0] != best[0] or q[1][0] != worst[0]:
            sure = False
            note = (f"去掉播放最高的「{robust[1]}」后"
                    + (f"变成「{q[0][0]}」最低（{f('d_bounce2s', q[0][1]['d_bounce2s'])}）、「{q[1][0]}」最高（{f('d_bounce2s', q[1][1]['d_bounce2s'])}），差 {q[2]:.1f} 个百分点" if q else "没法比较")
                    + "，结论靠这一期撑着，降为待观察。")
    c5 = ""
    if best[1]["d_completion5s"] is not None and worst[1]["d_completion5s"] is not None:
        same = (best[1]["d_completion5s"] >= worst[1]["d_completion5s"])
        c5 = f"5 秒完播率{'同向' if same else '反向'}（{f('d_completion5s', best[1]['d_completion5s'])} vs {f('d_completion5s', worst[1]['d_completion5s'])}）。"
    return (f"{'**可信**' if sure else '待观察'}：扣掉频道差异后，2 秒跳出率最低的是「{best[0]}」（{f('d_bounce2s', best[1]['d_bounce2s'])}，{best[1]['n']} 期），"
            f"最高的是「{worst[0]}」（{f('d_bounce2s', worst[1]['d_bounce2s'])}，{worst[1]['n']} 期），差 {gap:.1f} 个百分点"
            + ("。" if sure else f"（可信需要两组都至少 {MIN_N} 期、差距至少 {GAP:.0f} 个百分点，且去掉播放最高的一期后不变）。") + c5 + note)


def shortage(dim_rows, options):
    """每个选项还差几期才够 MIN_N。"""
    have = {o: len([r for r in dim_rows if r["_v"] == o]) for o in options}
    lack = {o: MIN_N - n for o, n in have.items() if n < MIN_N}
    return have, lack


def main(argv=None):
    a = list(sys.argv[1:] if argv is None else argv)
    opt = lambda k, d=None: a[a.index(k) + 1] if k in a and a.index(k) + 1 < len(a) else d
    days = int(opt("--days", 28))
    only = opt("--channel")
    today = datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=8))).date()
    settled = (today - datetime.timedelta(days=SETTLE_DAYS)).isoformat()
    since = (today - datetime.timedelta(days=days + SETTLE_DAYS)).isoformat()

    records = [h for h in analyze.lines(os.path.join(analyze.H, "发布记录.jsonl")) if h.get("fx") and (not only or h.get("channel") == only)]
    rows = [r for r in analyze.load(today) if since < r["date"] <= settled and (not only or r["channel"] == only) and r.get("status_value") != 144]
    base = baselines(rows)
    fxrows = [r for r in rows if r.get("fx")]
    top = max(fxrows, key=lambda r: r["m"].get("plays") or 0) if fxrows else None
    base_wo = baselines([r for r in rows if r is not top])
    have_data = {analyze.norm(r["title"]) for r in analyze.load(today)}
    waiting = [h for h in records if h.get("date", "") > settled or analyze.norm(h.get("title")) not in have_data]
    name = {r["channel"]: r["name"] for r in analyze.load(today)}

    md = [f"# 自影 · 效果层 A/B 复盘 {today}\n",
          f"范围：{since[5:]} 之后发布、已满 {SETTLE_DAYS} 天的作品" + (f"，只看频道 {only}" if only else "") + "。比例和时长按播放量加权，播放量取中位数。"
          f"「比频道平均」= 先减去本频道同期所有作品的平均值再分组平均，负的跳出率 / 正的完播率是好事。"
          f"「可信」= 两组都至少 {MIN_N} 期且（扣掉频道差异后的）2 秒跳出率差至少 {GAP:.0f} 个百分点。\n",
          f"\n带效果记录的作品共 {len(records)} 期：能比较的 {len(fxrows)} 期，等数据的 {len(waiting)} 期（发布不满 {SETTLE_DAYS} 天或插件还没采到）。\n"]

    enough_any = False
    for dim, label, options in DIMS:
        for r in fxrows:
            r["_v"] = variant(r, dim)
        dr = [r for r in fxrows if r["_v"]]
        have, lack = shortage(dr, options)
        groups = [(fx.NAMES.get(o, o), agg([r for r in dr if r["_v"] == o], base)) for o in options if have[o]]
        wo = [(fx.NAMES.get(o, o), agg(rs, base_wo)) for o in options for rs in [[r for r in dr if r["_v"] == o and r is not top]] if rs]
        md.append(f"\n## {label}\n\n")
        if groups:
            md.append(table(label, groups) + "\n" + verdict(groups, (wo, str(top["title"]).split("｜")[-1]) if top else None) + "\n")
        else:
            md.append("还没有可比较的作品。\n")
        if lack:
            md.append("\n> 数据不足：" + "、".join(f"{fx.NAMES.get(o, o)} 还差 {n} 期" for o, n in lack.items())
                      + f"（每种至少 {MIN_N} 期才下结论；效果是随机抽的，粗估还要再出 {max(lack.values()) * len(options)} 期左右）。\n")
        enough_any = enough_any or sum(1 for o in options if have[o] >= MIN_N) >= 2

    for r in fxrows:
        r.pop("_v", None)
    if fxrows:
        md.append("\n## 逐期明细（供复盘找共同点）\n\n| 日期 | 频道 | 形式 | 字幕 | 转场 | 标注 | 播放 | 2秒跳出率 | 5秒完播率 | 完播率 | 标题 |\n|" + "---|" * 11 + "\n")
        for r in sorted(fxrows, key=lambda r: r["date"]):
            e = r["fx"]
            md.append(f"| {r['date'][5:]} | {r['name']} | {analyze.NAMES.get(r['format'], r['format'])} | {fx.NAMES.get(e.get('caption'), e.get('caption') or '—')} | "
                      f"{fx.NAMES.get((e.get('transitions') or ['—'])[0], (e.get('transitions') or ['—'])[0])} | {fx.NAMES.get(e.get('mark'), e.get('mark') or '—')} | "
                      + " | ".join(f(k, r["m"].get(k)) for k in ("plays", "bounce2s", "completion5s", "completion")) + f" | {str(r['title']).split('｜')[-1]} |\n")
    if waiting:
        md.append("\n## 等数据\n\n" + "".join(f"- {h.get('date', '')[5:]} {name.get(h.get('channel'), h.get('channel'))}：{str(h.get('title')).split('｜')[-1]}"
                                             f"（{fx.NAMES.get(h['fx'].get('caption'), h['fx'].get('caption'))} / {fx.NAMES.get((h['fx'].get('transitions') or ['—'])[0], '—')}）\n" for h in waiting))

    head = ("**结论：数据还不够，下面的数字只作参考，不要据此改设置。**" if not enough_any
            else "**有维度攒够了样本，看各节的「可信 / 待观察」。**")
    md.insert(1, head + "\n\n")
    report = "".join(md)
    print(report)
    if "--write" in a:
        os.makedirs(os.path.join(analyze.H, "周报"), exist_ok=True)
        p = os.path.join(analyze.H, "周报", f"{today}-效果层.md")
        open(p, "w", encoding="utf-8").write(report)
        print(f"已写入 {os.path.relpath(p, analyze.ROOT)}")
    return enough_any


if __name__ == "__main__":
    main()
