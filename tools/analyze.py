"""自影 · 数据分析：把作品数据（history/数据.jsonl，插件每晚采集）和发布记录（history/发布记录.jsonl）对上，
按频道、视频形式、频道 × 形式、钩子类型统计，写出周报，并（加 --apply 时）按数据调整各频道视频形式的轮换比例。

只算数字、标出样本量，不下结论；结论由复盘的 AI 按 .claude/skills/autoreel-review/SKILL.md 写进经验库。

    python3 tools/analyze.py                 # 打印周报（最近 7 天对比之前 7 天，形式对比用最近 28 天）
    python3 tools/analyze.py --write         # 同时写进 history/周报/<日期>.md 和 history/分析.json
    python3 tools/analyze.py --write --apply # 再按数据更新 channel.json 的 format_weights，改动记进 history/改进记录.md

判断规则（写死在这里，复盘时不要临时放宽）：
  - 发布不满 2 天的作品数据还在变，不参与比较
  - 播放不到 MIN_PLAYS 的作品不算跳出率 / 完播率（两三个人看过，比例没有意义），但算进播放量和期数
  - 比例按播放量加权，单条最多按 CAP 次播放算，免得一条爆款代表整组
  - 「可信」要同时满足：两组都至少 MIN_N 期（播放够 MIN_PLAYS 的）、差距至少 GAP 个百分点、
    随机打乱分组时很少出现这么大的差距（P_MAX）、去掉播放最高的一期后最好 / 最差的组不变；否则「待观察」
  - 本周对上周先看「变化是不是真的」一节：p 大于 P_MAX 的涨跌分不清是变化还是波动，不解释原因、不据此改东西
  - 状态 143（发布后被改成仅互关可见）的作品保留，它被限前的数据是真实的；144（不适宜公开）等其他状态剔除
  - 形式权重：按「留存分 = 5秒完播率 − 2秒跳出率」，每种形式都有 MIN_N 期以上才调整；每种形式至少保留 15%
"""
import datetime
import json
import math
import os
import random
import re
import statistics
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.environ.get("AUTOREEL_ROOT") or os.path.dirname(HERE))
H = os.path.join(ROOT, "history")
MIN_N, GAP, SETTLE_DAYS = 3, 5.0, 2
MIN_PLAYS, CAP, P_MAX = 50, 1000, 0.1
OK_STATUS = (None, 102, 143)  # 102 正常公开；143 发布后被改成仅互关可见（之前的数据有效）
MIN_W = 0.15  # 每种形式至少保留的比例
# 题材：按标题 + 钩子 + 话题里的词粗分，从上往下先中先算；只用来看哪类题没人看，不代表平台的分类
TOPICS = [("骗局、违规曝光", r"骗|诈|冒名|挂靠|背贷|到付件|被查|假冒|推广员"),
          ("灾害、天气", r"暴雨|暴雪|雨雪|冻雨|寒潮|降温|地震|台风|火灾|隧道|灾害|停课|停运|预警|℃"),
          ("看病、健康", r"医保|药|癌|肝|肾|病|生殖|心脏|疫苗|细菌"),
          ("钱和政策", r"养老金|存款|存单|公积金|税|油价|金饰|国补|利率|加息|价格|调价|消费|物业费")]
NAMES = {"classic": "经典版", "immersive": "实拍沉浸", "kinetic": "大字快剪", "quiz": "答题挑战", "soft": "柔光卡片", "motion": "代码动效"}
M = [("plays", "播放量（中位数）"), ("bounce2s", "2秒跳出率"), ("completion5s", "5秒完播率"), ("completion", "完播率"), ("avg_watch", "平均播放时长（秒）"), ("like_rate", "点赞率"), ("follow_rate", "关注率"), ("comments", "评论"), ("comment_rate", "评论率"), ("share_rate", "分享率")]

# 与插件 shared.js 的 metricsFromRaw 相同：先确切字段名，比例换成百分数
EXACT = {"plays": ["play_count", "play_cnt", "vv"], "bounce2s": ["bounce_rate_2s", "bounce_2s_rate"], "completion5s": ["completion_rate_5s", "finish_rate_5s"],
         "completion": ["completion_rate", "finish_rate"], "avg_watch": ["average_play_duration", "avg_play_duration"],
         "likes": ["digg_count", "like_count"], "comments": ["comment_count"], "shares": ["share_count"],
         "like_rate": ["like_rate", "digg_rate"], "follow_rate": ["subscribe_rate", "follow_rate"]}


# 抖音一条作品里有两套数字：顶层的 play_count 等来自数据中心，要晚一天左右（12-26 一条快报顶层还是 153，实际已经 764）；
# statistics.* / metrics.* 是作品列表里的实时数。优先用实时的，没有再退回顶层。
LIVE = {"plays": ["metrics.view_count", "statistics.play_count"], "bounce2s": ["metrics.bounce_rate_2s"], "completion5s": ["metrics.completion_rate_5s"],
        "completion": ["metrics.completion_rate"], "avg_watch": ["metrics.avg_view_second"], "likes": ["metrics.like_count", "statistics.digg_count"],
        "comments": ["metrics.comment_count", "statistics.comment_count"], "shares": ["metrics.share_count", "statistics.share_count"],
        "like_rate": ["metrics.like_rate"], "follow_rate": ["metrics.subscribe_rate"]}


def from_raw(raw):
    out = {}
    keys = [k for k in raw if "_per_client." not in k]
    for m, names in EXACT.items():
        k = next((x for x in LIVE.get(m, []) if raw.get(x) is not None), None) or next((x for x in keys if x.split(".")[-1] in names), None)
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


def channel_json(ch):
    try:
        return json.load(open(os.path.join(ROOT, "channels", ch, "channel.json"), encoding="utf-8"))
    except Exception:
        return {}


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
            if isinstance(met.get("shares"), (int, float)):
                met["share_rate"] = met["shares"] / met["plays"] * 1000
        sv = (r.get("raw") or {}).get("status_value")  # 抖音作品状态，见 OK_STATUS；144 = 不适宜公开，不能当作品表现算
        hook = str(h.get("hook") or "")
        text = " ".join(str(x or "") for x in (r.get("title"), hook, h.get("topic")))
        rows.append({"hook": hook, "topic_kind": next((n for n, p in TOPICS if re.search(p, text)), "其他"),
                     "hook_shape": None if not hook else "两段（中间有停顿）" if re.search(r"[，：？。！、|]", hook[:-1]) else "一整句",
                     "news": bool(h.get("channel")) and channel_json(h["channel"]).get("news") is True,
                     "abnormal": sv not in OK_STATUS, "status_value": sv, "hour": hour, "title": r.get("title"), "date": date, "channel": h.get("channel") or name, "name": name,
                     "format": h.get("format") or "classic", "hook_type": h.get("hook_type") or "未标注",
                     "cue": ("有" if h.get("follow_cue") else "没有") if "follow_cue" in h else None,
                     "ask_cue": ("有" if h.get("ask_cue") else "没有") if "ask_cue" in h else None, "ask_ab": ("有" if h.get("ask_options") else "没有") if "ask_options" in h else None, "next": "有" if h.get("next") else "没有", "seconds": h.get("seconds"), "fx": h.get("fx"), "m": met})
    return rows


def seen(rs):
    """播放够 MIN_PLAYS、比例有意义的作品。"""
    return [r for r in rs if (r["m"].get("plays") or 0) >= MIN_PLAYS and isinstance(r["m"].get("bounce2s"), (int, float))]


def agg(rs):
    """播放量取中位数；跳出、完播、时长只算播放够 MIN_PLAYS 的，按播放量加权、单条最多算 CAP；互动率 = 总数 ÷ 总播放。"""
    out = {"n": len(rs), "nv": len(seen(rs)), "rows": rs}
    for k, _ in M:
        cap = k in ("bounce2s", "completion5s", "completion", "avg_watch")
        v = [(r["m"][k], min(CAP, r["m"]["plays"]) if cap else max(1, r["m"].get("plays") or 1)) for r in (seen(rs) if cap else rs) if isinstance(r["m"].get(k), (int, float))]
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


def chance(a, b, f=statistics.mean, n=5000):
    """置换检验：把两组打乱重分，出现至少这么大差距的比例。越小越不像巧合；数据不够返回 None。"""
    if len(a) < 2 or len(b) < 2:
        return None
    rnd, pool, gap = random.Random(1), a + b, abs(f(a) - f(b))
    hit = 0
    for _ in range(n):
        rnd.shuffle(pool)
        hit += abs(f(pool[:len(a)]) - f(pool[len(a):])) >= gap - 1e-9
    return hit / n


def fmt(k, v):
    if v is None:
        return "—"
    if k in ("like_rate", "follow_rate"):
        return f"{v:.2f}%"
    if k == "completion":
        return f"{v:.1f}%"
    if k in ("comment_rate", "share_rate"):
        return f"{v:.1f}‰"
    if k in ("bounce2s", "completion5s", "score"):
        return f"{v:.1f}%" if k != "score" else f"{v:+.1f}"
    if k == "avg_watch":
        return f"{v:.1f}"
    return f"{v:.0f}" if k == "plays" else f"{v:.1f}"


def table(title, groups):
    head = "| " + title + " | 期数（算比例的） | " + " | ".join(n for _, n in M) + " | 留存分 |\n|" + "---|" * (len(M) + 3) + "\n"
    return head + "".join(f"| {g} | {a['n']}（{a['nv']}） | " + " | ".join(fmt(k, a[k]) for k, _ in M) + f" | {fmt('score', a['score'])} |\n" for g, a in groups)


def pt(p):
    return "p<0.01" if p < 0.01 else f"p={p:.3f}" if abs(p - P_MAX) < 0.01 else f"p={p:.2f}"


def extremes(groups):
    ok = [(g, a) for g, a in groups if a["nv"] >= MIN_N]
    if len(ok) < 2:
        return None
    return min(ok, key=lambda x: x[1]["bounce2s"]), max(ok, key=lambda x: x[1]["bounce2s"])


def compare(groups):
    """样本够的组之间比 2 秒跳出率（最低对最高）：返回可信 / 待观察的文字和没过哪一关。"""
    e = extremes(groups)
    if not e:
        return f"数据不够比较（至少要两组各有 {MIN_N} 期播放满 {MIN_PLAYS}）。"
    (bg, ba), (wg, wa) = e
    gap = wa["bounce2s"] - ba["bounce2s"]
    b_, w_ = ([r["m"]["bounce2s"] for r in seen(x["rows"])] for x in (ba, wa))
    p = chance(b_, w_)
    why = []
    if gap < GAP:
        why.append(f"差距不到 {GAP:.0f} 个百分点")
    if p > P_MAX:
        why.append(f"随机分组也常有这么大的差距（{pt(p)}）")
    top = max((r for _, a in groups for r in seen(a["rows"])), key=lambda r: r["m"]["plays"])
    e2 = extremes([(g, agg([r for r in a["rows"] if r is not top])) for g, a in groups])
    if not e2 or e2[0][0] != bg or e2[1][0] != wg:
        why.append(f"去掉播放最高的「{str(top['title']).split('｜')[-1]}」后结论就变了")
    return (f"{'待观察' if why else '**可信**'}：2 秒跳出率最低的是「{bg}」（{ba['bounce2s']:.1f}%，{ba['nv']} 期），"
            f"最高的是「{wg}」（{wa['bounce2s']:.1f}%，{wa['nv']} 期），差 {gap:.1f} 个百分点，{pt(p)}。" + ("没算可信：" + "；".join(why) + "。" if why else ""))


def trend(name, week, prev):
    """本周对上周：播放中位数、开场的变化是真的还是波动。"""
    if len(week) < 2 or len(prev) < 2:
        return f"\n**{name}**：期数不够，不比较。\n"
    pl = lambda rs: [r["m"].get("plays") or 0 for r in rs]
    say = lambda p: "p=—，期数不够" if p is None else f"{pt(p)}，" + ("**像是真的变了**" if p <= P_MAX else "分不清是变化还是波动")
    a, b = pl(week), pl(prev)
    out = [f"\n**{name}**\n\n- 播放中位数 {statistics.median(b):.0f} → {statistics.median(a):.0f}（{say(chance(a, b, statistics.median))}）；总播放 {sum(b)} → {sum(a)}；"
           f"最高的一期占本周总播放 {max(a) / max(1, sum(a)) * 100:.0f}%；播放不到 20 的 {sum(x < 20 for x in b)} → {sum(x < 20 for x in a)} 期\n"]
    for k, lab in (("bounce2s", "2 秒跳出率"), ("completion5s", "5 秒完播率")):
        x, y = ([r["m"][k] for r in seen(rs) if isinstance(r["m"].get(k), (int, float))] for rs in (week, prev))
        if x and y:
            out.append(f"- {lab}（每期同等分量，{len(y)} 期对 {len(x)} 期）{statistics.mean(y):.1f}% → {statistics.mean(x):.1f}%（{say(chance(x, y))}）\n")
    return "".join(out)


def ranks(v):
    o, out, i = sorted(range(len(v)), key=lambda i: v[i]), [0.0] * len(v), 0
    while i < len(o):
        j = i
        while j + 1 < len(o) and v[o[j + 1]] == v[o[i]]:
            j += 1
        for k in range(i, j + 1):
            out[o[k]] = (i + j) / 2
        i = j + 1
    return out


def spearman(a, b):
    """等级相关：-1～1，绝对值 0.3 以下基本没关系。"""
    if len(a) < 10:
        return None
    a, b = ranks(a), ranks(b)
    ma, mb = statistics.mean(a), statistics.mean(b)
    den = math.sqrt(sum((x - ma) ** 2 for x in a) * sum((y - mb) ** 2 for y in b))
    return sum((x - ma) * (y - mb) for x, y in zip(a, b)) / den if den else None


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
            if a["nv"] < MIN_N or a["score"] is None:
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
          f"数据：{len(rows)} 期（只算发布满 {SETTLE_DAYS} 天的；跳出、完播、时长只算播放满 {MIN_PLAYS} 的，按播放量加权、单条最多算 {CAP} 次）。本周 = {d7[5:]} 之后发布的，上周 = {d14[5:]}～{d7[5:]}；形式和钩子对比用最近 28 天。"
          f"「可信」= 两组都至少 {MIN_N} 期、2 秒跳出率差至少 {GAP:.0f} 个百分点、p ≤ {P_MAX}、去掉播放最高的一期后不变。p = 随机打乱也能出现这么大差距的概率。留存分 = 5秒完播率 − 2秒跳出率，越高越好。\n"]
    if bad:
        md.append(f"\n## 状态异常的作品（{len(bad)} 期，已从下面所有统计里剔除）\n\n不是正常公开、也不是「仅互关可见」，一般是不适宜公开或审核没过。\n\n"
                  + "".join(f"- {r['date'][5:]} {r['name']}（状态 {r['status_value']}）· 播放 {fmt('plays', r['m'].get('plays'))}：{str(r['title']).split('｜')[-1]}\n" for r in bad))
    lim = [r for r in rows if r["status_value"] == 143]
    if lim:
        md.append(f"\n另有 {len(lim)} 期后来被改成「仅互关可见」（状态 143，最晚一期 {max(r['date'] for r in lim)[5:]}），用的是被限前的数据，照常参与统计。\n")
    md.append("\n## 变化是不是真的（先看这一节）\n")
    for c in chans:
        md.append(trend(name[c], [r for r in week if r["channel"] == c], [r for r in prev if r["channel"] == c]))
    md.append("\n## 各频道：本周 vs 上周\n")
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
    news = [r for r in recent if r["news"]]
    if news:
        md.append("\n## 题材和播放（最近 28 天，新闻类频道；按关键词粗分）\n\n| 题材 | 期数 | 播放中位数 | 播放不到 150 的 | 和其余题材比 |\n|---|---|---|---|---|\n")
        for k in [n for n, _ in TOPICS] + ["其他"]:
            x = [r["m"].get("plays") or 0 for r in news if r["topic_kind"] == k]
            y = [r["m"].get("plays") or 0 for r in news if r["topic_kind"] != k]
            if x:
                p = chance(x, y, statistics.median)
                md.append(f"| {k} | {len(x)} | {statistics.median(x):.0f} | {sum(v < 150 for v in x)} | " + ("—" if p is None else f"其余中位数 {statistics.median(y):.0f}，{pt(p)}") + " |\n")
        md.append("\n（题材是事后按词分的，p 小也只当线索，写进经验库标【待观察】，下周用新作品验证）\n")
        md.append("\n## 开场留人和播放有没有关系（最近 28 天，播放满 " + str(MIN_PLAYS) + " 的）\n\n| 频道 | 期数 | 2 秒跳出率 | 5 秒完播率 | 评论率 | 分享率 |\n|---|---|---|---|---|---|\n")
        for c in [c for c in chans if any(r["channel"] == c for r in news)]:
            x = seen([r for r in news if r["channel"] == c])
            cells = []
            for k in ("bounce2s", "completion5s", "comment_rate", "share_rate"):
                y = [r for r in x if isinstance(r["m"].get(k), (int, float))]
                v = spearman([r["m"][k] for r in y], [r["m"]["plays"] for r in y])
                cells.append("—" if v is None else f"{v:+.2f}")
            md.append(f"| {name[c]} | {len(x)} | " + " | ".join(cells) + " |\n")
        md.append("\n（等级相关，-1～1；绝对值不到 0.3 说明这项指标解释不了播放高低，别用它解释涨跌）\n")
    md.append("\n## 钩子写法（最近 28 天，各频道分开看）\n")
    for c in chans:
        sg = [(k, agg([r for r in recent if r["channel"] == c and r["hook_shape"] == k])) for k in ("两段（中间有停顿）", "一整句")]
        if all(x[1]["n"] for x in sg):
            md.append(f"\n**{name[c]}**\n\n" + table("写法", sg) + "\n" + compare(sg) + "\n")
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
    md.append("\n## 2 秒跳出率最低 / 最高的 5 期（最近 28 天、播放满 " + str(MIN_PLAYS) + " 的，供复盘找共同点）\n")
    rk = sorted(seen(recent), key=lambda r: r["m"]["bounce2s"])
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
