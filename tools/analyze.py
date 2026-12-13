"""自影 · 数据分析：把作品数据（history/数据.jsonl，插件每晚采集）和发布记录（history/发布记录.jsonl）对上，
按频道、视频形式、频道 × 形式、钩子类型统计，写出周报，并（加 --apply 时）按数据调整各频道视频形式的轮换比例。

只算数字、标出样本量，不下结论；结论由复盘的 AI 按 .claude/skills/autoreel-review/SKILL.md 写进经验库。

    python3 tools/analyze.py                 # 打印周报（最近 7 天对比之前 7 天，形式对比用最近 28 天）
    python3 tools/analyze.py --write         # 同时写进 history/周报/<日期>.md 和 history/分析.json
    python3 tools/analyze.py --write --apply # 再按数据更新 channel.json 的 format_weights，改动记进 history/改进记录.md

判断规则（写死在这里，复盘时不要临时放宽）：
  - 发布不满 2 天的作品数据还在变，不参与比较
  - 两组都至少 MIN_N 期、且差距至少 GAP 个百分点，才算「可信」；否则「待观察」
  - 形式权重：按「留存分 = 5秒完播率 − 2秒跳出率」，每种形式都有 MIN_N 期以上才调整；每种形式至少保留 15%
"""
import datetime
import json
import math
import os
import re
import statistics
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.environ.get("AUTOREEL_ROOT") or os.path.dirname(HERE))
H = os.path.join(ROOT, "history")
MIN_N, GAP, SETTLE_DAYS = 3, 5.0, 2
MIN_W = 0.15  # 每种形式至少保留的比例
NAMES = {"classic": "经典版", "immersive": "实拍沉浸", "kinetic": "大字快剪", "quiz": "答题挑战", "soft": "柔光卡片"}
M = [("plays", "播放量（中位数）"), ("bounce2s", "2秒跳出率"), ("completion5s", "5秒完播率"), ("completion", "完播率"), ("avg_watch", "平均播放时长（秒）"), ("like_rate", "点赞率"), ("follow_rate", "关注率"), ("comments", "评论"), ("comment_rate", "评论率")]

# 与插件 shared.js 的 metricsFromRaw 相同：先确切字段名，比例换成百分数
EXACT = {"plays": ["play_count", "play_cnt", "vv"], "bounce2s": ["bounce_rate_2s", "bounce_2s_rate"], "completion5s": ["completion_rate_5s", "finish_rate_5s"],
         "completion": ["completion_rate", "finish_rate"], "avg_watch": ["average_play_duration", "avg_play_duration"],
         "likes": ["digg_count", "like_count"], "comments": ["comment_count"], "shares": ["share_count"],
         "like_rate": ["like_rate", "digg_rate"], "follow_rate": ["subscribe_rate", "follow_rate"]}


def from_raw(raw):
    out = {}
    keys = [k for k in raw if "_per_client." not in k]
    for m, names in EXACT.items():
        k = next((x for x in keys if x.split(".")[-1] in names), None)
        if k is not None:
            out[m] = raw[k]
    for m in ("bounce2s", "completion5s", "completion", "like_rate", "follow_rate"):
        if isinstance(out.get(m), (int, float)) and out[m] <= 1:
            out[m] = round(out[m] * 100, 2)
    return out


def norm(t):
    return re.sub(r"\s+", "", str(t or ""))


def lines(path):
    if not os.path.exists(path):
        return []
    out = []
    for l in open(path, encoding="utf-8"):
        try:
            out.append(json.loads(l))
        except ValueError:
            pass
    return out


def load(today):
    hist = {norm(h.get("title")): h for h in lines(os.path.join(H, "发布记录.jsonl"))}
    rows = []
    for r in lines(os.path.join(H, "数据.jsonl")):
        h = hist.get(norm(r.get("title")), {})
        date = h.get("date")
        if not date:
            m = re.search(r"(\d{1,2})月(\d{1,2})日", str(r.get("title")))
            if not m:
                continue
            date = f"{today.year}-{int(m[1]):02d}-{int(m[2]):02d}"
        met = dict(r.get("metrics") or {})
        if r.get("raw"):
            met.update(from_raw(r["raw"]))
        name = None
        if h.get("channel"):
            try:
                name = json.load(open(os.path.join(ROOT, "channels", h["channel"], "channel.json"), encoding="utf-8")).get("name")
            except Exception:
                pass
        name = name or (re.match(r"^(.+?)(?:\s*第\d+期|\d{1,2}月\d{1,2}日)", str(r.get("title"))) or [None, h.get("channel", "其他")])[1]
        hour = None  # 实际发布时间：抖音数据里的 create_time（时间戳）或 published（「2026-11-22 09:08」）
        ct = (r.get("raw") or {}).get("create_time")
        if isinstance(ct, (int, float)) and ct > 1e9:
            hour = datetime.datetime.fromtimestamp(ct, datetime.timezone(datetime.timedelta(hours=8))).hour
        else:
            pm = re.search(r"\s(\d{1,2}):\d{2}", str(r.get("published") or ""))
            hour = int(pm[1]) if pm else None
        if hour is None and h.get("channel"):  # 数据里没有发布时间：按频道设置推算（插件严格按它发布：双日用 publish，单日用 publish_alt）
            try:
                sc = json.load(open(os.path.join(ROOT, "channels", h["channel"], "channel.json"), encoding="utf-8")).get("schedule") or {}
                d0 = datetime.date.fromisoformat(date)
                alt = sc.get("publish_alt") if d0 >= datetime.date(2026, 11, 28) else None  # 测试发布时间从 11-28 开始
                at = alt if alt and (d0 - datetime.date(1970, 1, 1)).days % 2 == 1 else sc.get("publish")
                hour = int(at.split(":")[0]) if at else None
            except Exception:
                pass
        if met.get("plays") and isinstance(met.get("comments"), (int, float)):  # 每千次播放的评论数（按播放加权后 = 总评论 ÷ 总播放）
            met["comment_rate"] = met["comments"] / met["plays"] * 1000
        sv = (r.get("raw") or {}).get("status_value")  # 抖音作品状态：102 = 正常公开；其他值（如 144）= 没进推荐/审核或限流，播放全是 0，不能当作品表现算
        rows.append({"abnormal": sv is not None and sv != 102, "status_value": sv, "hour": hour, "title": r.get("title"), "date": date, "channel": h.get("channel") or name, "name": name,
                     "format": h.get("format") or "classic", "hook_type": h.get("hook_type") or "未标注",
                     "cue": ("有" if h.get("follow_cue") else "没有") if "follow_cue" in h else None,
                     "ask_cue": ("有" if h.get("ask_cue") else "没有") if "ask_cue" in h else None, "ask_ab": ("有" if h.get("ask_options") else "没有") if "ask_options" in h else None, "next": "有" if h.get("next") else "没有", "seconds": h.get("seconds"), "fx": h.get("fx"), "m": met})
    return rows


def agg(rs):
    """播放量取中位数；比例和时长按播放量加权（播放只有几个的那期不会把平均值带偏）。"""
    out = {"n": len(rs)}
    for k, _ in M:
        v = [(r["m"][k], max(1, r["m"].get("plays") or 1)) for r in rs if isinstance(r["m"].get(k), (int, float))]
        if not v:
            out[k] = None
        elif k == "plays":
            out[k] = statistics.median(x for x, _ in v)
        elif k == "comments":
            out[k] = statistics.mean(x for x, _ in v)
        else:
            out[k] = sum(x * w for x, w in v) / sum(w for _, w in v)
    out["score"] = out["completion5s"] - out["bounce2s"] if out["completion5s"] is not None and out["bounce2s"] is not None else None
    return out


def fmt(k, v):
    if v is None:
        return "—"
    if k in ("like_rate", "follow_rate"):
        return f"{v:.2f}%"
    if k == "completion":
        return f"{v:.1f}%"
    if k == "comment_rate":
        return f"{v:.1f}‰"
    if k in ("bounce2s", "completion5s", "score"):
        return f"{v:.1f}%" if k != "score" else f"{v:+.1f}"
    if k == "avg_watch":
        return f"{v:.1f}"
    return f"{v:.0f}" if k == "plays" else f"{v:.1f}"


def table(title, groups):
    head = "| " + title + " | 期数 | " + " | ".join(n for _, n in M) + " | 留存分 |\n|" + "---|" * (len(M) + 3) + "\n"
    return head + "".join(f"| {g} | {a['n']} | " + " | ".join(fmt(k, a[k]) for k, _ in M) + f" | {fmt('score', a['score'])} |\n" for g, a in groups)


def compare(groups):
    """组内两两比较 2 秒跳出率：返回可信 / 待观察的文字。"""
    ok = [(g, a) for g, a in groups if a["bounce2s"] is not None]
    if len(ok) < 2:
        return "数据不够比较。"
    best = min(ok, key=lambda x: x[1]["bounce2s"])
    worst = max(ok, key=lambda x: x[1]["bounce2s"])
    gap = worst[1]["bounce2s"] - best[1]["bounce2s"]
    sure = best[1]["n"] >= MIN_N and worst[1]["n"] >= MIN_N and gap >= GAP
    return (f"{'**可信**' if sure else '待观察'}：2 秒跳出率最低的是「{best[0]}」（{best[1]['bounce2s']:.1f}%，{best[1]['n']} 期），"
            f"最高的是「{worst[0]}」（{worst[1]['bounce2s']:.1f}%，{worst[1]['n']} 期），差 {gap:.1f} 个百分点"
            + ("。" if sure else f"（可信需要两组都至少 {MIN_N} 期、差距至少 {GAP:.0f} 个百分点）。"))


def floor_weights(raw, lo=MIN_W):
    """归一化，并保证每种形式至少 lo（低于下限的固定为 lo，其余按原比例分剩下的）。"""
    fixed = {}
    while True:
        free = {f: v for f, v in raw.items() if f not in fixed}
        left = 1 - lo * len(fixed)
        tot = sum(free.values())
        w = {f: left * v / tot for f, v in free.items()}
        low = [f for f, v in w.items() if v < lo]
        if not low:
            return {**{f: lo for f in fixed}, **w}
        fixed.update({f: lo for f in low})


def weights(rows, ch_ids):
    """按留存分给每个频道的形式算新权重；数据不够的频道不改。"""
    out = {}
    for ch in ch_ids:
        p = os.path.join(ROOT, "channels", ch, "channel.json")
        if not os.path.exists(p):
            continue
        S = json.load(open(p, encoding="utf-8"))
        fs = S.get("formats") or []
        if len(fs) < 2:
            continue
        sc = {}
        for f in fs:
            a = agg([r for r in rows if r["channel"] == ch and r["format"] == f])
            if a["n"] < MIN_N or a["score"] is None:
                sc = None
                break
            sc[f] = a["score"]
        if not sc:
            continue
        top = max(sc.values())
        raw = {f: math.exp((v - top) / 8.0) for f, v in sc.items()}  # 留存分差 8 分，权重约差 2.7 倍
        out[ch] = {f: round(v, 3) for f, v in floor_weights(raw).items()}
    return out


def main():
    a = sys.argv[1:]
    today = datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=8))).date()
    settled = (today - datetime.timedelta(days=SETTLE_DAYS)).isoformat()
    allrows = [r for r in load(today) if r["date"] <= settled]
    bad = [r for r in allrows if r["abnormal"]]
    rows = [r for r in allrows if not r["abnormal"]]
    d7, d14, d28 = [(today - datetime.timedelta(days=n + SETTLE_DAYS)).isoformat() for n in (7, 14, 28)]
    week = [r for r in rows if r["date"] > d7]
    prev = [r for r in rows if d14 < r["date"] <= d7]
    recent = [r for r in rows if r["date"] > d28]
    chans = sorted({r["channel"] for r in rows}, key=lambda c: -len([r for r in rows if r["channel"] == c]))
    name = {r["channel"]: r["name"] for r in rows}
    md = [f"# 自影 · 数据周报 {today}\n",
          f"数据：{len(rows)} 期（只算发布满 {SETTLE_DAYS} 天的；比例和时长按播放量加权）。本周 = {d7[5:]} 之后发布的，上周 = {d14[5:]}～{d7[5:]}；形式和钩子对比用最近 28 天。"
          f"「可信」= 两组都至少 {MIN_N} 期且 2 秒跳出率差至少 {GAP:.0f} 个百分点。留存分 = 5秒完播率 − 2秒跳出率，越高越好。\n"]
    if bad:
        md.append(f"\n## 状态异常的作品（{len(bad)} 期，已从下面所有统计里剔除）\n\n抖音返回的作品状态不是「正常公开」（status_value ≠ 102），一般是审核没过、被限流或仅自己可见。请在抖音创作者中心「作品管理」里看这几条的状态和原因。\n\n"
                  + "".join(f"- {r['date'][5:]} {r['name']}（状态 {r['status_value']}）· 播放 {fmt('plays', r['m'].get('plays'))}：{str(r['title']).split('｜')[-1]}\n" for r in bad) + "\n")
    md.append("## 各频道：本周 vs 上周\n")
    g = []
    for c in chans:
        g.append((f"{name[c]} 本周", agg([r for r in week if r["channel"] == c])))
        g.append((f"{name[c]} 上周", agg([r for r in prev if r["channel"] == c])))
    md.append(table("频道", [x for x in g if x[1]["n"]]))
    md.append("\n## 视频形式（最近 28 天）\n")
    fg = [(NAMES.get(f, f), agg([r for r in recent if r["format"] == f])) for f in sorted({r["format"] for r in recent})]
    md.append(table("形式", fg) + "\n" + compare(fg) + "\n")
    md.append("\n## 各频道 × 形式（最近 28 天）\n")
    for c in chans:
        cg = [(NAMES.get(f, f), agg([r for r in recent if r["channel"] == c and r["format"] == f])) for f in sorted({r["format"] for r in recent if r["channel"] == c})]
        if cg:
            md.append(f"\n**{name[c]}**\n\n" + table("形式", cg) + "\n" + compare(cg) + "\n")
    md.append("\n## 关注引导（最近 28 天，看关注率）\n")
    cg2 = [(f"中段关注提示：{k}", agg([r for r in recent if r["cue"] == k])) for k in ("有", "没有")]
    md.append(table("中段提示", [x for x in cg2 if x[1]["n"]]) + "\n")
    ng = [(f"结尾「明天讲」预告：{k}", agg([r for r in recent if r["next"] == k and r["cue"] is not None])) for k in ("有", "没有")]
    md.append(table("下期预告", [x for x in ng if x[1]["n"]]) + "\n（只算 12-04 以后的作品；关注率差异小于 0.2 个百分点多半是偶然）\n")
    md.append("\n## 互动问题（最近 28 天，看评论率 = 每千次播放的评论数）\n")
    ag = [(f"中段提前亮出互动问题：{k}", agg([r for r in recent if r["ask_cue"] == k])) for k in ("有", "没有")]
    bg = [(f"A / B 二选一选项：{k}", agg([r for r in recent if r["ask_ab"] == k])) for k in ("有", "没有")]
    if any(x[1]["n"] for x in ag + bg):
        md.append(table("互动问题", [x for x in ag + bg if x[1]["n"]]) + "\n（12-14 起才记录；两组都至少 3 期再看。评论率被一两条爆款带动时，去掉它再比一次）\n")
    else:
        md.append("还没有记录（12-14 起的作品才有）。\n")
    md.append("\n## 钩子类型（最近 28 天）\n")
    hg = [(h, agg([r for r in recent if r["hook_type"] == h])) for h in sorted({r["hook_type"] for r in recent})]
    md.append(table("钩子类型", hg) + "\n" + compare([x for x in hg if x[0] != "未标注"]) + "\n")
    md.append("\n## 发布时段（最近 28 天，各频道分开看；频道配了「测试发布时间」才有对比）\n")
    slot = lambda h: "—" if h is None else ("早上（6–10 点）" if h < 10 else "中午（10–14 点）" if h < 14 else "下午（14–18 点）" if h < 18 else "晚上（18 点后）")
    for c in chans:
        sg = [(s_, agg([r for r in recent if r["channel"] == c and slot(r["hour"]) == s_])) for s_ in sorted({slot(r["hour"]) for r in recent if r["channel"] == c and r["hour"] is not None})]
        if len(sg) > 1:
            md.append(f"\n**{name[c]}**\n\n" + table("时段", sg) + "\n" + compare(sg) + "\n")
    md.append("\n## 2 秒跳出率最低 / 最高的 5 期（最近 28 天，供复盘找共同点）\n")
    rk = sorted([r for r in recent if isinstance(r["m"].get("bounce2s"), (int, float))], key=lambda r: r["m"]["bounce2s"])
    for lab, part in (("最低", rk[:5]), ("最高", rk[-5:][::-1])):
        md.append(f"\n{lab}：\n" + "".join(f"- {r['date'][5:]} {r['name']}（{NAMES.get(r['format'], r['format'])}，钩子：{r['hook_type']}）{r['m']['bounce2s']:.1f}% · 播放 {fmt('plays', r['m'].get('plays'))}：{str(r['title']).split('｜')[-1]}\n" for r in part))
    new_w = weights(recent, chans)
    md.append("\n## 视频形式轮换比例\n\n" + ("".join(f"- {name.get(c, c)}：" + "、".join(f"{NAMES.get(f, f)} {round(w * 100)}%" for f, w in ws.items()) + "（按留存分，每种至少保留 15%）\n" for c, ws in new_w.items())
                                          or f"每个频道的每种形式都要攒够 {MIN_N} 期（发布满 {SETTLE_DAYS} 天）才调整，现在还在平均轮换。\n"))
    report = "".join(md)
    print(report)
    if "--write" in a:
        os.makedirs(os.path.join(H, "周报"), exist_ok=True)
        open(os.path.join(H, "周报", f"{today}.md"), "w", encoding="utf-8").write(report)
        json.dump({"date": str(today), "rows": len(rows), "weights": new_w}, open(os.path.join(H, "分析.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    if "--apply" in a and new_w:
        log = []
        for c, ws in new_w.items():
            p = os.path.join(ROOT, "channels", c, "channel.json")
            S = json.load(open(p, encoding="utf-8"))
            if S.get("format_weights") != ws:
                log.append(f"- {name.get(c, c)}：{S.get('format_weights') or '平均'} → {ws}")
                S["format_weights"] = ws
                json.dump(S, open(p, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
                open(p, "a").write("\n")
        if log:
            with open(os.path.join(H, "改进记录.md"), "a", encoding="utf-8") as f:
                f.write(f"\n## {today} 自动调整视频形式比例（按留存分，见 history/周报/{today}.md）\n" + "\n".join(log) + "\n")
            print("\n已更新形式比例：\n" + "\n".join(log))


if __name__ == "__main__":
    main()
