"""自影 · 视频形式轮换：按日期给每个频道排好这一期用哪种形式，方便按「赛道 × 形式」比较数据。

channel.json 里写 "formats": ["classic", "immersive", "kinetic", "quiz"]（可选形式，见 tools/formats.py）。
同一个频道按天依次轮换；不同频道按频道 id 错开，同一天各频道尽量用不同形式（避免当天热点或流量波动混进对比）。
速递频道（schedule.mode 为 live，一天多条）按条轮换：按发布记录里这个频道已经发过几条，下一条换下一种形式，同一天的几条形式各不相同。
稿子里自己写了 "format" 的，以稿子为准（例如补做、重做某一期）。

    python3 tools/rotation.py <频道id> [YYYY-MM-DD]   # 打印这一期该用的形式和写法要点；隔天发的频道遇到不发的日子退出码 3

隔天发：channel.json 的 schedule.days 写 "odd"（单日发）或 "even"（双日发），单双按北京日期距 1970-01-01 的天数算（和插件的测试发布时间同一套）。
两个频道一个 odd 一个 even，就能在同一个账号上每天轮流发一条。
"""
import datetime
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)

NAMES = {"classic": "经典版", "immersive": "实拍沉浸", "kinetic": "大字快剪", "quiz": "答题挑战", "soft": "柔光卡片", "motion": "代码动效"}
HINTS = {
    "classic": "按 brief 正常写，shot 类型要有变化。",
    "immersive": "每一段都要给 footage 的 queries（2–3 组英文关键词，写画面里看得见的东西），brief 要求卡通的频道改给 toon 镜头（全屏卡通）；有数字对比的段落可以用 chart（浮在实拍上，queries 照写）；地图、时间线不会显示。",
    "kinetic": "口播会逐个短语变成满屏大字：多用短句，逗号之间不超过 8 个字；每段 1–2 个 **关键词**；不需要实拍和图表（这种形式不显示卡通镜头）。",
    "soft": "柔光卡片：浅色卡片风格。每段给 shot：有数字对比用 chart（会画成浅彩柱状图），来龙去脉、链条用 timeline，能拍的给 footage 的 queries、讲情节的给 toon（都放在圆角卡片里），都没有时卡片里显示这一段的第一个 **关键词**，所以每段都要标 **关键词**；再按口播先后写 points（每 2–3 秒一条要点，念到哪条出哪条）；标题（title）用 | 分两行，每行不超过 8 个字。",
    "motion": "代码动效（试验）：先照 docs/代码动效.md 写好 $W/motion.js 再出片，每一段画出口播讲的动作和变化，不是把字放大；shot 不用写。改两次还过不了检查，就把 format 改成 soft 出片。",
    "quiz": "必须写 \"quiz\": {\"question\": 题目（不超过 16 字）, \"options\": [3 个选项，每个不超过 6 字，只有 1 个对，另外 2 个要像真的], \"answer\": 正确选项的序号（从 0 开始）}；"
            "第 1 段 say 以「答案是A，……」开头先揭晓再讲为什么；hook 可以直接写题目；ask 写「你答对了吗？」配 [\"答对了\",\"答错了\"]。",
}


def formats_of(S):
    fs = [f for f in (S.get("formats") or []) if f in NAMES]
    return fs or [S.get("format") if S.get("format") in NAMES else "classic"]


MIN_WEIGHT = 0.15  # 按数据调整比例时，每种形式至少保留的份额（继续测，避免过早下结论）


def weights_of(S):
    """channel.json 的 format_weights（每周复盘按数据写入）；没有就平均。"""
    fs = formats_of(S)
    w = S.get("format_weights") or {}
    raw = [max(float(w.get(f, 0) or 0), 0.0) for f in fs] if w else [1.0] * len(fs)
    if sum(raw) <= 0:
        raw = [1.0] * len(fs)
    tot = sum(raw)
    p = [max(x / tot, MIN_WEIGHT) for x in raw]
    tot = sum(p)
    return fs, [x / tot for x in p]


def _ord(date):
    if isinstance(date, str):
        date = datetime.date.fromisoformat(date)
    return (date - datetime.date(1970, 1, 1)).days  # 和插件一致：北京日期距 1970-01-01 的天数


def runs_on(S, date):
    """隔天发的频道（schedule.days 为 odd / even，按上面的天数单双）这一天发不发；没写就天天发。"""
    d = (S.get("schedule") or {}).get("days")
    if d not in ("odd", "even"):
        return True
    return _ord(date) % 2 == (1 if d == "odd" else 0)


def next_run(S, date):
    """这个频道在 date 之后下一次发布的日期（隔天发的频道跳过不发的日子）。"""
    if isinstance(date, str):
        date = datetime.date.fromisoformat(date)
    nd = date + datetime.timedelta(days=1)
    while not runs_on(S, nd):
        nd += datetime.timedelta(days=1)
    return nd


def is_live(S):
    return (S.get("schedule") or {}).get("mode") == "live"


def item_index(S):
    """速递频道：发布记录里这个频道已经有几条（= 下一条是第几条，从 0 开始）。"""
    import history
    ch = S.get("id", "")
    return sum(1 for r in history.load() if r.get("channel") == ch)


def format_for(S, date, n=None):
    """date：datetime.date 或 YYYY-MM-DD；n：速递频道的条目序号（不给就从发布记录算）。
    没有权重时依次轮换（普通频道按天，速递频道按条；不同频道错开）；有权重时按权重均匀铺开，结果固定可复现。"""
    if isinstance(date, str):
        date = datetime.date.fromisoformat(date)
    fs = formats_of(S)
    live = is_live(S)
    if live and n is None:
        n = item_index(S)
    step = n if live else date.toordinal()
    if not S.get("format_weights"):
        off = sum(str(S.get("id", "")).encode()) % len(fs)
        return fs[(step + off) % len(fs)]
    import hashlib
    fs, p = weights_of(S)
    # 每期独立随机抽会扎堆：快报实拍沉浸设的是 15%，2026-12-20～12-26 却抽到 14 条里的 5 条，周与周没法比。
    # 改成按黄金分割步进：任意连续十来期里，各形式的占比都贴近设定的权重。
    off = int(hashlib.md5(str(S.get("id", "")).encode()).hexdigest()[:8], 16) / 0xFFFFFFFF
    u = (off + step * 0.6180339887498949) % 1.0
    acc = 0.0
    for f, x in zip(fs, p):
        acc += x
        if u < acc:
            return f
    return fs[-1]


def main():
    if len(sys.argv) < 2:
        raise SystemExit(__doc__)
    ch = sys.argv[1]
    date = sys.argv[2] if len(sys.argv) > 2 else datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=8))).date().isoformat()
    S = json.load(open(os.path.join(ROOT, "channels", ch, "channel.json"), encoding="utf-8"))
    S.setdefault("id", ch)
    if not runs_on(S, date):
        print(f"{ch} {date}：这个频道隔天发（schedule.days = {S['schedule']['days']}），这一天不发，不用做。下一期是 {next_run(S, date)}。")
        raise SystemExit(3)
    f = format_for(S, date)
    if is_live(S):
        print(f"（速递频道按条轮换：这是第 {item_index(S) + 1} 条）")
    print(f"{ch} {date}：{f}（{NAMES[f]}）。在 script.json 里写 \"format\": \"{f}\"。")
    print("写法要点：" + HINTS[f])
    fs, p = weights_of(S)
    print("本频道轮换的形式：" + "、".join(f"{x}（{NAMES[x]}）{round(w * 100)}%" for x, w in zip(fs, p)) + ("（按数据调整过）" if S.get("format_weights") else "（平均轮换）"))


if __name__ == "__main__":
    main()
