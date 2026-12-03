"""自影 · 中段关注提示：完播率只有百分之几，结尾的「关注我」几乎没人看到，所以在视频大约 1/3 处（第 2 段开头）
在画面顶部弹出一个小胶囊「＋ 关注 · 后面还有 N 段」，3 秒后收起，不打断口播。

是否加提示由 make.py 按日期和频道做对照实验（一半作品加、一半不加，记进发布记录的 follow_cue），每周复盘比较关注率。

    inject(proj_dir, at, text)   # 在已生成的 index.html 里加上提示（任何视频形式都适用）
    decide(channel, date)        # 这一期加不加（固定可复现）
"""
import hashlib
import html
import os

HOLD = 3.0


def decide(channel, date):
    """对照实验：按频道 + 日期的哈希分成两组，和发布时间轮换（按单双日）、视频形式轮换（按天依次）都错开。"""
    return int(hashlib.md5(f"cue|{channel}|{date}".encode()).hexdigest()[:8], 16) % 2 == 0


def text_for(n_items, seg_index, numbering):
    left = n_items - seg_index
    if numbering != "none" and left >= 1:
        return f"＋ 关注 · 后面还有 {left} 段"
    return "＋ 关注 · 每天一期不错过"


# 各视频形式里空着的位置（避开抖音顶部导航栏、右侧按钮栏和底部文案区）
POS = {"classic": (80, 420), "immersive": (60, 330), "kinetic": (70, 340), "soft": (520, 186), "quiz": (60, 1220)}


def inject(proj, at, text, fmt="classic"):
    p = os.path.join(proj, "index.html")
    page = open(p, encoding="utf-8").read()
    if 'id="fcue"' in page:
        return
    T = lambda x: f"{x:.3f}"
    x, y = POS.get(fmt, POS["classic"])
    el = (f'<div id="fcue" class="clip" data-start="{T(at)}" data-duration="{T(HOLD)}" data-track-index="9" '
          f'style="position:absolute;left:{x}px;top:{y}px;z-index:50;font-family:ZenHei,sans-serif">'
          f'<span style="display:inline-block;font-size:36px;font-weight:800;color:#fff;background:#ff2c55;padding:10px 26px;'
          f'border-radius:999px;box-shadow:0 6px 18px rgba(0,0,0,.25);-webkit-text-stroke:.02em #fff">{html.escape(text)}</span></div>\n')
    js = (f'tl.fromTo("#fcue span", {{y: -40, opacity: 0}}, {{y: 0, opacity: 1, duration: 0.3, ease: "back.out(2)"}}, {T(at)});'
          f'tl.fromTo("#fcue span", {{scale: 1}}, {{scale: 1.08, duration: 0.25, yoyo: true, repeat: 1, ease: "sine.inOut"}}, {T(at + 0.6)});'
          f'tl.to("#fcue span", {{y: -30, opacity: 0, duration: 0.25}}, {T(at + HOLD - 0.3)});\n      ')
    anchor = '<div id="ailabel"'
    if anchor not in page:
        anchor = "    </div>\n    <script>"
    page = page.replace(anchor, el + anchor, 1)
    page = page.replace('window.__timelines["main"] = tl;', js + 'window.__timelines["main"] = tl;', 1)
    open(p, "w", encoding="utf-8").write(page)
