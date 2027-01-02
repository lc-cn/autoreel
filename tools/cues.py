"""自影 · 中段关注提示：完播率只有百分之几，结尾的「关注我」几乎没人看到，所以在视频大约 1/3 处（第 2 段开头）
在画面顶部弹出一个小胶囊「＋ 关注 · 后面还有 N 段」，3 秒后收起，不打断口播。

是否加提示由 make.py 按日期和频道做对照实验（一半作品加、一半不加，记进发布记录的 follow_cue），每周复盘比较关注率。

互动问题提前亮出（ask_cue）：平均播放时长只有视频的 1/4 左右，结尾才念的互动问题大多数人没看到，评论自然少。
在第 1 段讲到一半时，在同一个空位弹出「💬 问题 / 评论区打 A 或 B」小卡片，停 4 秒收起；结尾照常再念一遍。
同样按频道 + 日期一半加、一半不加（记进发布记录的 ask_cue），每周复盘比较评论率。

    inject(proj_dir, at, text)   # 在已生成的 index.html 里加上提示（任何视频形式都适用）
    decide(channel, date)        # 这一期加不加（固定可复现）
    decide_ask(channel, date, slot)  # 这一期提前亮出互动问题吗
    ask_slot(times, follow)      # 互动问题卡片放在哪（避开关注提示和结尾）
    inject_ask(proj, at, ask, options, fmt)

稿子写了 ask_at（口播里的一句短语）时，卡片等念到那句再出：问题里的东西观众要先见过（如先讲到金属铲，再问用哪种铲子）。
"""
import hashlib
import html
import os

import layout as LY

HOLD = 3.0
ASK_HOLD = 4.0


def decide(channel, date):
    """对照实验：按频道 + 日期的哈希分成两组，和发布时间轮换（按单双日）、视频形式轮换（按天依次）都错开。"""
    return int(hashlib.md5(f"cue|{channel}|{date}".encode()).hexdigest()[:8], 16) % 2 == 0


def decide_ask(channel, date, slot=""):
    """和 decide() 用不同的盐，两个实验互相错开（四种组合都会出现）；一天发几条的频道按时段分开抽，样本攒得快些。"""
    return int(hashlib.md5(f"ask|{channel}|{date}|{slot}".encode()).hexdigest()[:8], 16) % 2 == 0


def ask_slot(times, follow, said=None):
    """times：配音分段 [(开始, 结束)]，第 0 段是开场钩子、最后一段是结尾。返回卡片出现的秒数，放不下返回 None。
    默认在第 1 段开始后 2 秒（多数观众还在）；和中段关注提示（第 2 段开头起 3 秒）撞上时挪到它后面。
    said：稿子里 ask_at 那句话念到的时间。"""
    if len(times) < 3:
        return None
    end = times[-1][0] - 0.3  # 结尾页本来就有问题，不重复
    if said is not None:  # 稿子写了 ask_at：念到那一句再出，问题里的东西观众已经见过
        return said if said + ASK_HOLD <= end else None
    at = times[1][0] + 2.0
    if follow and len(times) >= 4:
        f0 = max(1.0, times[2][0] - 0.2)
        if at + ASK_HOLD > f0 - 0.3:
            at = f0 + HOLD + 0.5
    return at if at + ASK_HOLD <= end else None


def text_for(n_items, seg_index, numbering):
    left = n_items - seg_index
    if numbering != "none" and left >= 1:
        return f"＋ 关注 · 后面还有 {left} 段"
    return "＋ 关注 · 每天一期不错过"


# 各视频形式里空着的位置（避开抖音顶部导航栏、右侧按钮栏和底部文案区）
POS = {"classic": (80, 420), "immersive": (60, 330), "kinetic": (70, 340), "soft": (520, 186), "quiz": (60, 1220), "motion": (290, 100)}
# 提问卡比关注胶囊大：柔光卡片整条盖住频道名那一行（不压进度条）；答题挑战放在标题和字幕之间，不挡字幕
ASK_POS = {"classic": (80, 396), "soft": (60, 172), "quiz": (60, 1110), "motion": (60, 172)}
# 代码动效：图形从 y 320 画起，所以提示不进画面区。关注胶囊放在 AI 标识右边；提问卡也放那一行；那一行有来源标注时才盖住段落标题（标题先隐去）
MOTION_TITLE = ".ltag, .ltt"


def inject(proj, at, text, fmt="classic"):
    span = (f'<span style="display:inline-block;font-size:36px;font-weight:800;color:#fff;background:#ff2c55;padding:10px 26px;'
            f'border-radius:999px;box-shadow:0 6px 18px rgba(0,0,0,.25);-webkit-text-stroke:.02em #fff">{html.escape(text)}</span>')
    if fmt == "motion" and 'class="clip srcf' in open(os.path.join(proj, "index.html"), encoding="utf-8").read():
        return _put(proj, "fcue", at, HOLD, span, fmt, (60, 190), hide=MOTION_TITLE)  # 那一行右边有来源，改为盖住标题
    _put(proj, "fcue", at, HOLD, span, fmt)


def inject_ask(proj, at, ask, options=(), fmt="classic"):
    """互动问题小卡片：白底深字（和红色关注胶囊区分开），有二选一时第二行写「评论区打 A（…）或 B（…）」。"""
    x, y = ASK_POS.get(fmt) or POS.get(fmt, POS["classic"])
    width = min(850, 1080 - x - 170) if fmt == "soft" else max(380, min(760, 1080 - x - 170))  # 右侧留出抖音的点赞、评论按钮栏
    opts = list(options)[:2] if len(options or []) >= 2 else []
    A, B = '<b style="color:#ff2c55">A</b>', '<b style="color:#ff2c55">B</b>'
    if opts:
        tip = f"评论区打 {A}（{html.escape(opts[0])}）或 {B}（{html.escape(opts[1])}）"
    else:
        tip = "评论区说说你的"
    fs, ts = (LY.fit(["💬 " + ask], width - 54, 34), 26) if fmt == "soft" else (34, 28)  # 柔光卡片那条空位只有两行高：问题缩成一行
    if fmt == "motion" and 'class="clip srcf' not in open(os.path.join(proj, "index.html"), encoding="utf-8").read():
        # AI 标识右边那一行空着：做成扁扁的两行放进去，标题照常露着
        w = 1080 - 290 - 170
        tip2 = f"{A} {html.escape(opts[0])}　{B} {html.escape(opts[1])}　打在评论区" if opts else tip
        span = (f'<span style="display:inline-block;max-width:{w}px;font-size:{LY.fit(["💬 " + ask], w - 50, 32)}px;line-height:1.25;font-weight:800;color:#1d1d1f;background:#fff;'
                f'padding:8px 20px;border-radius:18px;border-left:8px solid #ff2c55;box-shadow:0 4px 12px rgba(0,0,0,.2);white-space:nowrap">💬 {html.escape(ask)}'
                f'<br><span style="font-size:26px;font-weight:700;color:#555">{tip2}</span></span>')
        return _put(proj, "acue", at, ASK_HOLD, span, fmt, (290, 72))
    size = f"display:block;width:{width}px" if fmt == "soft" else f"display:inline-block;max-width:{width}px"
    span = (f'<span style="{size};font-size:{fs}px;line-height:1.3;font-weight:800;color:#1d1d1f;background:rgba(255,255,255,.96);'
            f'padding:14px 22px;border-radius:22px;border-left:10px solid #ff2c55;box-shadow:0 6px 18px rgba(0,0,0,.25)">💬 {html.escape(ask)}'
            f'<br><span style="font-size:{ts}px;font-weight:700;color:#555;white-space:nowrap">{tip}</span></span>')
    _put(proj, "acue", at, ASK_HOLD, span, fmt, (x, y), hide={"soft": "#top", "motion": MOTION_TITLE}.get(fmt, ""))


def _put(proj, cid, at, hold, span, fmt, pos=None, hide=""):
    p = os.path.join(proj, "index.html")
    page = open(p, encoding="utf-8").read()
    if f'id="{cid}"' in page:
        return
    T = lambda x: f"{x:.3f}"
    x, y = pos or POS.get(fmt, POS["classic"])
    el = (f'<div id="{cid}" class="clip" data-start="{T(at)}" data-duration="{T(hold)}" data-track-index="9" '
          f'style="position:absolute;left:{x}px;top:{y}px;z-index:50;font-family:ZenHei,sans-serif">{span}</div>\n')
    js = (f'tl.fromTo("#{cid} > span", {{y: -40, opacity: 0}}, {{y: 0, opacity: 1, duration: 0.3, ease: "back.out(2)"}}, {T(at)});'
          f'tl.fromTo("#{cid} > span", {{scale: 1}}, {{scale: 1.08, duration: 0.25, yoyo: true, repeat: 1, ease: "sine.inOut"}}, {T(at + 0.6)});'
          f'tl.to("#{cid} > span", {{y: -30, opacity: 0, duration: 0.25}}, {T(at + hold - 0.3)});\n      ')
    if hide:  # 卡片盖住的那一行先隐去，收起后再出现
        js += (f'tl.to("{hide}", {{opacity: 0, duration: 0.15}}, {T(at)});'
               f'tl.to("{hide}", {{opacity: 1, duration: 0.2}}, {T(at + hold - 0.2)});\n      ')
    anchor = '<div id="ailabel"'
    if anchor not in page:
        anchor = "    </div>\n    <script>"
    page = page.replace(anchor, el + anchor, 1)
    page = page.replace('window.__timelines["main"] = tl;', js + 'window.__timelines["main"] = tl;', 1)
    open(p, "w", encoding="utf-8").write(page)
