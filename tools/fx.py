"""自影 · 效果层：让每一期在同一种视频形式里也有变化（参考 HyperFrames 组件库的字幕风格、手绘标注、转场、数字滚轮，改写成中文竖屏版）。

在任何视频形式生成好的 index.html 上加三样东西，每期按「频道 + 日期 + 话题」固定抽取（可复现，重做结果一样）：
  1. 字幕风格：pop（原样）/ wipe（从左往右擦出）/ highlight（关键词色块扫出）/ slam（关键词砸进来）/ bounce（逐字跳出）
  2. 关键词手绘标注：每段第一个 **关键词** 画上 圈 / 波浪下划线 / 方框 / 不画
     数字滚轮（关键词是数字时从 0 数到目标值）默认关：新闻里的税率、金额滚动时会闪过错误数字；channel.json 写 "fx": {"wheel": true} 才开
  3. 转场：开场进第 1 段、最后一段进结尾这两处盖一层转场（幕布 / 竖条 / 斜切），一期只用一种，颜色取频道自己的底色和标记色

channel.json 写 "fx": false（或环境变量 AUTOREEL_FX=0）可以关掉；写 "fx": {"caption": "wipe", "mark": "circle", "transitions": ["bands"]} 可以固定某一项。
抽到的组合记在发布信息.json 的 fx 里（每周复盘可以按它比较数据）。

    apply(proj, S, data, times, fmt) -> dict   # 由 gen_hf.py 在 build 之后调用
"""
import hashlib
import html
import os
import random
import re

CAPTIONS = ["pop", "wipe", "highlight", "slam", "bounce"]
MARKS = ["circle", "underline", "box", "none"]
TRANSITIONS = ["panel", "bands", "slash"]
NAMES = {"pop": "弹出", "wipe": "擦出", "highlight": "色块", "slam": "砸入", "bounce": "逐字跳",
         "circle": "手绘圈", "underline": "波浪线", "box": "手绘框", "none": "不标注",
         "panel": "幕布", "bands": "竖条", "slash": "斜切"}
# 浅色的柔光卡片：色块会和浅底糊在一起，不用
SKIP = {"soft": {"highlight"}}

T = lambda x: f"{x:.3f}"


def plan(S, data, fmt):
    cfg = S.get("fx")
    cfg = dict(cfg) if isinstance(cfg, dict) else {}
    env = os.environ.get("AUTOREEL_FX", "")
    if env.startswith("{"):  # 试效果用：AUTOREEL_FX='{"caption": "slam", "mark": "circle"}'
        import json
        cfg.update(json.loads(env))
    seed = int(hashlib.md5(f"fx|{S.get('id', '')}|{data.get('date', '')}|{data.get('topic', '')}|{data.get('hook', '')}".encode()).hexdigest()[:8], 16)
    rnd = random.Random(seed)
    caps = [c for c in CAPTIONS if c not in SKIP.get(fmt, set())]
    tr = cfg.get("transitions")
    tr = [tr] if isinstance(tr, str) else list(tr or [])
    tr = [x for x in tr if x in TRANSITIONS] or list(TRANSITIONS)  # 写错的名字忽略
    tr = [rnd.choice(tr)]  # 一期只用一种转场（审片意见：一期换四种花样显得乱）
    cap = cfg.get("caption") if cfg.get("caption") in caps else rnd.choice(caps)
    mark = cfg.get("mark") if cfg.get("mark") in MARKS else rnd.choice(MARKS)
    if cap == "highlight" and mark in ("circle", "box"):  # 色块 + 圈是双重强调，太重
        mark = "underline"
    if fmt == "kinetic":  # 大字快剪没有底部字幕（满屏大字有自己的动画），只加转场
        cap, mark = "pop", "none"
    return {"caption": cap, "mark": mark, "transitions": tr, "seed": seed, "wheel": bool(cfg.get("wheel"))}


def _tones(S, fmt):
    """转场颜色：取自画面本身（频道底色 + 标记色），不用外来的饱和色。"""
    if fmt == "soft":
        return "#EFEAE5", "#E0602F"
    hexes = lambda v: re.findall(r"#[0-9a-fA-F]{6}", str(v or ""))
    dark = next((c for c in hexes(S.get("base")) + hexes(S.get("flow")) if not _light(c)), "#15142a")
    acc = (hexes(S.get("mark")) or ["#ff4646"])[0]
    return dark, acc


def _palette(S, fmt="classic"):
    if fmt == "soft":  # 柔光卡片：用它自己的浅彩色（见 formats.SOFT），不用频道的深色光晕
        return ["#FDE3D7", "#DCF2E6", "#FCF1D2", "#FBE1EC"]
    g = [c for c in (S.get("glows") or []) if isinstance(c, str) and re.fullmatch(r"#[0-9a-fA-F]{6}", c)]
    return (g + ["#ffd84a", "#5ee0ff", "#ff4f7a", "#8b7bff"])[:4]


def _light(c):
    r, g, b = (int(c[i:i + 2], 16) for i in (1, 3, 5))
    return 0.299 * r + 0.587 * g + 0.114 * b > 150


# ---------- 手绘标注（参考 hw-underline / hw-callout-circle：带一点抖动的手绘路径，描边画出来） ----------

def _mark_svg(kind, nchar, rnd):
    w = max(100, int(100 * nchar * 0.95))  # 视图宽度按字数估，竖向 100，避免拉伸后线条粗细不均
    j = lambda r=4: rnd.uniform(-r, r)
    if kind == "circle":
        cx, cy, rx, ry = w / 2, 50, w * 0.62 + 14, 66  # 横向留足，不压首尾两个字
        pts = []
        for k in range(15):  # 一圈多一点，起点和终点错开，像手画的
            a = -2.2 + k * (2 * 3.1416 * 1.08) / 14
            pts.append((cx + (rx + j(5)) * __import__("math").cos(a), cy + (ry + j(4)) * __import__("math").sin(a)))
        d = f"M {pts[0][0]:.1f} {pts[0][1]:.1f} " + " ".join(f"L {x:.1f} {y:.1f}" for x, y in pts[1:])
        box = (-0.14 * w - 18, -24, 1.28 * w + 36, 148)
    elif kind == "box":
        p = [(-10 + j(), -8 + j()), (w + 10 + j(), -12 + j()), (w + 12 + j(), 108 + j()), (-12 + j(), 110 + j()), (-6 + j(), -14 + j())]
        d = f"M {p[0][0]:.1f} {p[0][1]:.1f} " + " ".join(f"L {x:.1f} {y:.1f}" for x, y in p[1:])
        box = (-18, -20, w + 36, 140)
    else:  # underline：波浪线
        segs = max(3, round(w / 70))
        d = f"M 0 {112 + j(3):.1f}"
        for i in range(1, segs + 1):
            x = w / segs * i
            d += f" Q {x - w / segs / 2 + j(6):.1f} {112 + (-1 if i % 2 else 1) * (9 + j(3)):.1f} {x:.1f} {112 + j(3):.1f}"
        box = (-6, 80, w + 12, 50)
    vb = f"{box[0]:.0f} {box[1]:.0f} {box[2]:.0f} {box[3]:.0f}"
    left, top = box[0] / w * 100, box[1]
    return (f'<svg class="fxm" viewBox="{vb}" preserveAspectRatio="none" style="position:absolute;left:{left:.1f}%;top:{top}%;'
            f'width:{box[2] / w * 100:.1f}%;height:{box[3]}%;overflow:visible;pointer-events:none">'
            f'<path pathLength="1" d="{d}" fill="none" stroke="#ff3d5a" stroke-width="7" stroke-linecap="round" stroke-linejoin="round" '
            f'stroke-dasharray="1" stroke-dashoffset="1"/></svg>')


# ---------- 数字滚轮（参考 number-wheel：每一位一列数字条，滚到目标位） ----------

def _wheel(num_html, k):
    out, js, col = [], [], 0
    for ch in num_html:
        if not ch.isdigit():
            out.append(ch); continue
        d = int(ch)
        stops = d  # 从 0 往上数到目标位，不转圈、不经过比目标大的数
        strip = "".join(f"<i>{i % 10}</i>" for i in range(stops + 1))
        out.append(f'<fx-w class="nw"><fx-s class="nws" id="nw{k}_{col}">{strip}</fx-s></fx-w>')  # 自定义标签：不吃字幕 span 的样式和动画
        js.append((f"#nw{k}_{col}", -100 * stops / (stops + 1), col))
        col += 1
    return "".join(out), js


NUM_EM = re.compile(r"^([0-9][0-9.,]*)(.*)$")


def apply(proj, S, data, times, fmt):
    if S.get("fx") is False or os.environ.get("AUTOREEL_FX") == "0":
        return {}
    p = os.path.join(proj, "index.html")
    page = open(p, encoding="utf-8").read()
    if 'id="fxstyle"' in page:
        return {}
    P = plan(S, data, fmt)
    rnd = random.Random(P["seed"] + 1)
    pal = _palette(S, fmt)
    n = len(data.get("items") or [])
    seg_starts = [times[i][0] for i in range(1, 1 + n)] if len(times) >= n + 2 else []
    seg_of = lambda t: sum(1 for s in seg_starts if t >= s - 0.25)  # 0 = 开场，1..n = 第几段

    css, js, els = [], [], []
    css.append("#ailabel{z-index:60}.cap em{position:relative}"
               ".nw{display:inline-block;height:1.2em;line-height:1.2em;overflow:hidden;vertical-align:bottom}"
               ".nws{display:block}.nws i{display:block;font-style:normal;height:1.2em;text-align:center}")

    # ---- 字幕 ----
    caps = list(re.finditer(r'<div class="clip cap" id="cap(\d+)" data-start="([\d.]+)" data-duration="([\d.]+)"[^>]*><span([^>]*)>(.*?)</span></div>', page))
    marked, wheels = set(), 0
    for m in caps:
        k, s, dur, sattr, inner = m.group(1), float(m.group(2)), float(m.group(3)), m.group(4), m.group(5)
        new = inner
        seg = seg_of(s)
        ems = [e for e in re.finditer(r"<em>([^<]*)</em>", inner)]  # 嵌套的（<em>9970<em>亿</em></em>）不处理
        nums = [e for e in ems if (lambda nm: nm and sum(c.isdigit() for c in nm.group(1)) <= 6)(NUM_EM.match(html.unescape(e.group(1))))]
        if nums and P["wheel"]:  # 数字关键词：滚轮（默认关；新闻类的税率、金额不滚，避免画面上闪过错误数字）
            em = nums[0]
            nm = NUM_EM.match(html.unescape(em.group(1)))
            wh, wj = _wheel(html.escape(nm.group(1)), k)
            new = new.replace(em.group(0), f"<em>{wh}{html.escape(nm.group(2))}</em>", 1)
            for sel, yp, col in wj:
                js.append(f'tl.fromTo("{sel}", {{yPercent: 0}}, {{yPercent: {yp:.3f}, duration: 0.35, ease: "power2.out"}}, {T(s + 0.02)});')
            wheels += 1
        plain_ems = [e for e in ems if not (P["wheel"] and e in nums[:1])]
        if plain_ems and P["mark"] != "none" and seg >= 1 and seg not in marked and dur >= 0.6:  # 每段第一个关键词画标注
            em = plain_ems[0]
            txt = em.group(1)
            new = new.replace(em.group(0), f"<em>{txt}{_mark_svg(P['mark'], len(html.unescape(txt)), rnd)}</em>", 1)
            js.append(f'tl.fromTo("#cap{k} .fxm path", {{strokeDashoffset: 1}}, {{strokeDashoffset: 0, duration: 0.45, ease: "power2.inOut"}}, {T(s + 0.15)});')
            marked.add(seg)
        c = P["caption"]
        if c == "wipe":
            js.append(f'tl.fromTo("#cap{k} > span", {{clipPath: "inset(-30% 110% -30% -10%)"}}, {{clipPath: "inset(-30% -10% -30% -10%)", duration: 0.32, ease: "power2.out"}}, {T(s)});')
            js.append(f'tl.set("#cap{k} > span", {{clipPath: "none"}}, {T(s + 0.34)});')
        elif c == "highlight" and "<em>" in new:
            js.append(f'tl.fromTo("#cap{k} em", {{backgroundSize: "0% 100%", color: "#ffd84a"}}, {{backgroundSize: "100% 100%", color: "#14141f", duration: 0.14, ease: "power2.out"}}, {T(s + 0.02)});')
        elif c == "slam" and "<em>" in new:
            page = re.sub(r'tl\.fromTo\("#cap' + k + r' em", \{scale: [\d.]+\}, \{scale: 1,[^;]*;', "", page)
            js.append(f'tl.fromTo("#cap{k} em", {{scale: 1.3, rotation: -4, opacity: 0}}, {{scale: 1, rotation: 0, opacity: 1, duration: 0.22, ease: "power2.out"}}, {T(s + 0.04)});')
        elif c == "bounce":  # 逐字：把非标签的文字拆成一个个字
            parts = re.split(r"(<[^>]+>)", new)
            out, wheel = [], 0
            for part in parts:
                if part.startswith("<"):
                    wheel += 1 if part.startswith('<fx-w') else (-1 if part == "</fx-w>" else 0)
                    out.append(part); continue
                txt_ = html.unescape(part)
                if wheel or re.search("[\U0001F000-\U0001FFFF\u200d\ufe0f\u2600-\u27bf]", txt_):  # 数字滚轮里的、带表情符号的不拆
                    out.append(part); continue
                out.append("".join(f'<b class="ch">{html.escape(ch)}</b>' if ch.strip() else ch for ch in txt_))
            new = "".join(out)
            js.append(f'tl.fromTo("#cap{k} .ch", {{y: 30, opacity: 0}}, {{y: 0, opacity: 1, duration: 0.16, ease: "back.out(3)", stagger: {min(0.035, max(0.012, (dur * 0.4) / max(1, len(re.sub("<[^>]+>", "", inner))))):.3f}}}, {T(s)});')
        if new != inner:
            page = page.replace(m.group(0), m.group(0).replace(f"<span{sattr}>{inner}</span>", f"<span{sattr}>{new}</span>"), 1)
    if P["caption"] == "slam":
        css.append(".cap em{display:inline-block}")  # 柔光卡片的关键词是行内元素，不设的话缩放旋转不起作用
    if P["caption"] == "highlight":
        hc = pal[0] if _light(pal[0]) else "#ffd84a"
        css.append(f".cap em{{background:linear-gradient({hc},{hc}) no-repeat 0 50%/100% 100%;color:#14141f;-webkit-text-stroke:0!important;"
                   "text-shadow:none!important;border-radius:10px;padding:0 .14em;margin:0 .06em}")
    if P["caption"] == "bounce":
        css.append(".cap .ch{display:inline-block;font-weight:inherit}")

    # ---- 转场：只在「开场 → 第 1 段」和「最后一段 → 结尾」两处，段与段之间用各形式自己的入场动画 ----
    dark, acc = _tones(S, fmt)
    bounds = []
    if n >= 1 and len(times) >= 2 and fmt != "quiz":  # 答题挑战第 1 段开头是揭晓答案，不能盖住
        bounds.append(times[1][0] - 0.2)
    if len(times) >= n + 2:
        bounds.append(times[-1][0] - 0.15)
    kind = P["transitions"][0]
    for j, b in enumerate(bounds):
        a = b - 0.22
        if a <= 0.3:
            continue
        tid = f"fxt{j}"
        wrap = lambda inner: (f'<div id="{tid}" class="clip" data-start="{T(a)}" data-duration="0.500" data-track-index="10" '
                              f'style="position:absolute;inset:0;z-index:55;overflow:hidden;pointer-events:none">{inner}</div>')
        if kind == "panel":  # 幕布：深色整块从下往上盖住，带一条标记色的边，再往上退出
            els.append(wrap(f'<div class="fxp" style="position:absolute;left:0;top:0;width:1080px;height:1920px;background:{dark};border-top:14px solid {acc}"></div>'))
            js.append(f'tl.fromTo("#{tid} .fxp", {{yPercent: 101}}, {{yPercent: 0, duration: 0.2, ease: "power3.in"}}, {T(a)});')
            js.append(f'tl.to("#{tid} .fxp", {{yPercent: -101, duration: 0.22, ease: "power3.out"}}, {T(b + 0.02)});')
        elif kind == "bands":  # 竖条：6 条深色竖条依次升起，第一条是标记色
            inner = "".join(f'<div style="position:absolute;top:0;bottom:0;left:{i * 180}px;width:182px;background:{acc if i == 0 else dark}"></div>' for i in range(6))
            els.append(wrap(f'<div class="fxin">{inner}</div>'))
            js.append(f'tl.fromTo("#{tid} .fxin > div", {{yPercent: 101}}, {{yPercent: 0, duration: 0.16, ease: "power3.in", stagger: 0.008}}, {T(a)});')
            js.append(f'tl.to("#{tid} .fxin > div", {{yPercent: -101, duration: 0.2, ease: "power3.out", stagger: 0.008}}, {T(b + 0.02)});')
        else:  # slash：深色斜切带一条标记色细线扫过
            inner = (f'<div class="fxs" style="position:absolute;left:-60%;top:-20%;width:220%;height:140%;'
                     f'background:linear-gradient(90deg,{dark} 0 47%,{acc} 47% 49%,{dark} 49% 100%)"></div>')
            els.append(wrap(inner))
            js.append(f'tl.fromTo("#{tid} .fxs", {{xPercent: -100, skewX: -14}}, {{xPercent: 100, skewX: -14, duration: 0.48, ease: "power2.inOut"}}, {T(a)});')

    page = page.replace("</style>", "\n" + "\n".join(css) + "\n    </style>", 1).replace("<style>", '<style id="fxstyle">', 1)
    anchor = '<div id="ailabel"'
    if anchor not in page:
        anchor = "    </div>\n    <script>"
    page = page.replace(anchor, "".join(els) + "\n      " + anchor, 1)
    page = page.replace('window.__timelines["main"] = tl;', "\n      ".join(js) + '\n      window.__timelines["main"] = tl;', 1)
    used = [kind] if bounds else []
    res = {"caption": P["caption"], "mark": P["mark"], "transitions": used, "wheels": wheels,
            "desc": f"字幕{NAMES[P['caption']]} · {NAMES[P['mark']]} · 转场" + "/".join(NAMES[x] for x in used) + (f" · 数字滚轮{wheels}处" if wheels else "") + ("" if used else "无")}
    tmp = p + ".fx.tmp"
    open(tmp, "w", encoding="utf-8").write(page)
    os.replace(tmp, p)  # 先写临时文件再替换：中途出错不会留下改了一半的工程
    return res
