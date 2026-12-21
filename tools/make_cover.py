"""封面：竖封面 3:4（1080×1440）和横封面 4:3（1440×1080），配色与视频一致。
版式：list 分段列表 / hook 大字钩子（按日期轮换）；卡通期用 scene：故事画面铺满 + 大字钩子。
用法（单独测试）：python3 make_cover.py today.json 输出目录
"""
import base64
import io
import json
import re
import sys

from PIL import Image, ImageDraw, ImageFilter, ImageFont

try:
    import budget
except ImportError:
    import os
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import budget

FONT = "/usr/share/fonts/truetype/wqy/wqy-zenhei.ttc"
STOPS = [(0.0, (32, 29, 26)), (0.45, (50, 40, 34)), (0.75, (74, 38, 30)), (1.0, (30, 27, 25))]  # 默认：报刊墨红（快报）
GLOWS = ["#9e3b2a", "#b8893f"]
MARK = "#e5432f"


def _f(size):
    return ImageFont.truetype(FONT, size)


def _lerp(stops, t):
    for (t0, c0), (t1, c1) in zip(stops, stops[1:]):
        if t <= t1:
            k = (t - t0) / (t1 - t0)
            return tuple(int(a + (b - a) * k) for a, b in zip(c0, c1))
    return stops[-1][1]


def _background(w, h, stops=STOPS, glows=((158, 59, 42), (184, 137, 63))):
    # 斜向渐变 + 淡淡的柔光 + 底部压暗 + 细颗粒，与视频背景同色系。
    # 压暗用频道自己最深的颜色（不再统一压一层藏青色），不画网格线：网格 + 大光晕是一眼「AI 模板」的来源。
    small = Image.new("RGB", (64, 64))
    px = small.load()
    for y in range(64):
        for x in range(64):
            px[x, y] = _lerp(stops, (x + y) / 126)
    img = small.resize((w, h), Image.BICUBIC)
    glow = Image.new("RGB", (w // 4, h // 4), (0, 0, 0))
    d = ImageDraw.Draw(glow)
    q = lambda *v: tuple(int(a / 4) for a in v)
    d.ellipse(q(-w * 0.25, -h * 0.1, w * 0.5, h * 0.45), fill=tuple(glows[0]))
    d.ellipse(q(w * 0.6, h * 0.6, w * 1.3, h * 1.2), fill=tuple(glows[1]))
    glow = glow.filter(ImageFilter.GaussianBlur(min(w, h) // 24)).resize((w, h), Image.BICUBIC)
    img = Image.blend(img, glow, 0.22)
    dark = min((tuple(c) for _, c in stops), key=sum)
    shade = Image.new("RGB", (w, h), tuple(int(v * 0.4) for v in dark))
    mask = Image.linear_gradient("L").resize((w, h)).point(lambda v: int(20 + v * 0.4))  # 上浅下深，底部压暗保证白字清晰
    img = Image.composite(shade, img, mask)
    grain = Image.effect_noise((w // 2, h // 2), 18).resize((w, h), Image.NEAREST)  # 细颗粒，去掉数码渐变的塑料感
    return Image.blend(img, Image.merge("RGB", (grain,) * 3), 0.05)


def follow_text(S):
    sl = S.get("slogan", "")
    return sl if sl.startswith("每天") else "每天" + sl


def _fit(d, text, size, max_w, min_size=28):
    while size > min_size and d.textlength(text, font=_f(size)) > max_w:
        size -= 2
    return _f(size)


def _hex(c):
    return tuple(int(c[i:i + 2], 16) for i in (1, 3, 5))


def render(data, w, h, color_of, S=None):
    S = S or {"name": "热点快报", "slogan": "一分钟看懂天下事", "stops": STOPS, "mark": MARK}
    img = _background(w, h, S["stops"], [_hex(g) for g in S.get("glows", GLOWS)[:2]])
    d = ImageDraw.Draw(img, "RGBA")
    pad = int(w * 0.075)
    m = re.search(r"(\d+)月(\d+)日", data.get("date", ""))
    md = f"{int(m.group(1))}月{int(m.group(2))}日" if m else data.get("date", "")
    items = data["items"]
    landscape = w > h
    # 标题区：红色竖条 + 「热点快报」 + 日期
    top = int(h * (0.08 if landscape else 0.07))
    big = int(h * (0.12 if landscape else 0.085))
    d.rounded_rectangle((pad, top + 6, pad + 14, top + big + 6), 7, fill=_hex(S["mark"]))
    name = S["name"]
    big = min(big, int((w - 2 * pad - 40) / (len(name) + 2.6)))  # 栏目名较长时缩小
    d.text((pad + 40, top), name, font=_f(big), fill="white", stroke_width=2, stroke_fill="white")
    tw = d.textlength(name, font=_f(big))
    date_f = _f(int(big * 0.42))
    d.text((pad + 70 + tw, top + big * 0.45), md, font=date_f, fill=(255, 216, 74))
    # 今日N条
    y = top + big + int(h * 0.04)
    hook = S.get("hook", "count")
    if hook == "topic":
        sub = f"{data.get('topic', '')} · 分 {len(items)} 点讲清楚"
    elif hook == "date":
        sub = f"这一天的 {len(items)} 件大事 · {S['slogan']}"
    else:
        sub = f"今日 {len(items)} {S.get('hook_unit', '条')} · {S['slogan']}"
    hook_txt = re.sub(r"\{([^{}|]+)\|[^{}]*\}", r"\1", str(data.get("hook") or "")).strip()
    amode = budget.agenda_mode(S, bool(hook_txt))  # 和开场画面一样：full 列标题、tags 只列标签、none 都不列
    badge = budget.topic_badge(data, S)
    bf = _f(int(big * 0.42))
    badge_h = int(bf.size * 1.5) + int(h * 0.025) if badge else 0
    if hook_txt:
        lines = [x for x in hook_txt.split("|") if x] if "|" in hook_txt else _split_hook(hook_txt)
        plain = [re.sub(r"\*\*", "", x) for x in lines]
        cap = 1.05 if amode == "full" else 1.25  # 下面不列标题时钩子句可以更大
        hf = _f(max(int(big * 0.55), min(int(big * cap), int((w - 2 * pad) / max(len(x) for x in plain)))))
        text_h = len(lines) * int(hf.size * 1.22) + int(h * 0.03)
    else:
        sf_ = _f(int(big * 0.36))
        text_h = int(big * 0.36) + int(h * 0.04)
    tf = _f(int(big * 0.36))
    tag_rows, x = [[]], pad
    for i, tag in enumerate(budget.categories(items) if amode == "tags" else []):
        tw = d.textlength(tag or "", font=tf)
        if not tag:
            continue
        if x + tw + 40 > w - pad and tag_rows[-1]:
            tag_rows.append([])
            x = pad
        tag_rows[-1].append((i, tag, x, tw))
        x += tw + 56
    tags_h = int(tf.size * 1.8) * len(tag_rows) if tag_rows[0] else 0
    if amode != "full":  # 下面不列标题：主题标签、钩子句、分段标签这一块在剩余空间里居中（略偏上）
        y += max(0, int((h * 0.9 - y - badge_h - text_h - tags_h) * 0.4))
    if badge:  # 有钩子句时主题（成语、书名……）做成小标签放在钩子句上方
        bw = d.textlength(badge, font=bf)
        d.rounded_rectangle((pad, y, pad + bw + 40, y + int(bf.size * 1.5)), 14, fill=_hex(S.get("mark", "#ffd84a")))
        d.text((pad + 20, y + int(bf.size * 0.22)), badge, font=bf, fill=(20, 20, 40))
        y += badge_h
    if hook_txt:  # 有钩子句：封面上方放大字钩子（重点词黄色），在主页格子里一眼看出讲什么
        for ln in lines:
            x, on = pad, False
            for part in re.split(r"(\*\*)", ln):
                if part == "**":
                    on = not on
                    continue
                d.text((x, y), part, font=hf, fill=(255, 216, 74) if on else "white", stroke_width=3, stroke_fill=(0, 0, 0, 160))
                x += d.textlength(part, font=hf)
            y += int(hf.size * 1.22)
        y += int(h * 0.03)
    else:
        d.text((pad, y), sub, font=sf_, fill=(238, 241, 255))
        y += text_h
    for row in tag_rows if tags_h else []:  # 只列各段的标签（不剧透标题）
        for i, tag, x, tw in row:
            d.rounded_rectangle((x, y, x + tw + 36, y + int(tf.size * 1.45)), int(tf.size * 0.7), fill=_hex(color_of(tag, i)))
            d.text((x + 18, y + int(tf.size * 0.2)), tag, font=tf, fill=(20, 20, 40))
        y += int(tf.size * 1.8)
    rows = [] if amode != "full" else items[:3] if hook_txt else items[:6]
    numbered = budget.numbering(S) != "none"  # 不要序号的频道（讲故事类），封面上也只画圆点
    # 条目列表：序号圆 + 分类色 + 标题
    avail = h - y - int(h * 0.07)
    row_h = min(int(avail / max(len(rows), 1)), int(h * (0.13 if landscape else 0.125)))
    y += max(0, (avail - row_h * len(rows)) // 2)  # 列表在剩余空间里垂直居中
    fs = int(row_h * 0.42)
    for i, it in enumerate(rows):
        c = _hex(color_of(it.get("tag", ""), i))
        cy = y + i * row_h + row_h // 2
        r = int(row_h * 0.3)
        d.rounded_rectangle((pad - 12, cy - row_h * 0.42, w - pad + 12, cy + row_h * 0.42), 18, fill=(255, 255, 255, 30))
        d.ellipse((pad + 8, cy - r, pad + 8 + 2 * r, cy + r), fill=c)
        if numbered:
            n = str(i + 1)
            nf = _f(int(r * 1.2))
            d.text((pad + 8 + r - d.textlength(n, font=nf) / 2, cy - r * 0.68), n, font=nf, fill=(20, 20, 40))
        x = pad + 8 + 2 * r + 24
        tag = it.get("tag", "")
        if tag:
            tf = _f(int(fs * 0.7))
            tl = d.textlength(tag, font=tf)
            d.rounded_rectangle((x, cy - fs * 0.5, x + tl + 24, cy + fs * 0.5), 10, fill=c + (230,))
            d.text((x + 12, cy - fs * 0.42), tag, font=tf, fill=(20, 20, 40))
            x += tl + 44
        title = it["title"].replace("|", "")
        f = _fit(d, title, fs, w - pad - x)
        d.text((x, cy - f.size * 0.55), title, font=f, fill="white")
    foot = f"关注我 · {follow_text(S)}"
    ff = _f(int(h * 0.026))
    d.text(((w - d.textlength(foot, font=ff)) / 2, h - int(h * 0.055)), foot, font=ff, fill=(238, 241, 255, 200))
    return img


def _split_hook(t, n=10):
    """钩子句分两行：优先在靠近中间的逗号后断开。"""
    plain = re.sub(r"\*\*", "", t)
    if len(plain) <= n:
        return [t]
    best, cnt, inside = None, 0, False
    k = 0
    while k < len(t):
        if t.startswith("**", k):
            inside = not inside; k += 2; continue
        cnt += 1
        if t[k] in "，、：；,;" and not inside and (best is None or abs(cnt - len(plain) / 2) < abs(best[1] - len(plain) / 2)):
            best = (k + 1, cnt)
        k += 1
    return [t[:best[0]], t[best[0]:]] if best else [t]


def b64jpeg(img):
    buf = io.BytesIO()
    img.save(buf, "JPEG", quality=90)
    return base64.b64encode(buf.getvalue()).decode()


def _hook_lines(data, n=9):
    t = re.sub(r"\{([^{}|]+)\|[^{}]*\}", r"\1", str(data.get("hook") or data.get("headline") or data.get("topic") or "")).strip()
    return [x for x in t.split("|") if x] if "|" in t else _split_hook(t, n)


def _draw_hook(d, lines, x0, y, max_w, size, center=False, shadow=True):
    """大字钩子：**…** 黄色，其余白色，粗描边。返回写完后的 y。"""
    plain = [re.sub(r"\*\*", "", x) for x in lines]
    f = _f(max(40, min(size, int(max_w / max(1, max(len(x) for x in plain))))))
    for ln, pl in zip(lines, plain):
        x, on = (x0 + (max_w - d.textlength(pl, font=f)) / 2) if center else x0, False
        for part in re.split(r"(\*\*)", ln):
            if part == "**":
                on = not on
                continue
            d.text((x, y), part, font=f, fill=(255, 216, 74) if on else "white", stroke_width=max(4, f.size // 14), stroke_fill=(20, 12, 8))
            x += d.textlength(part, font=f)
        y += int(f.size * 1.2)
    return y


def render_scene_img(w, h, still):
    """从 1080×1920 的卡通画面里裁出人物所在的中下部，缩放到 w×h。"""
    sw, sh = still.size
    k = max(w / sw, h / (sh * 0.62))
    img = still.resize((int(sw * k), int(sh * k)), Image.LANCZOS)
    cy = int(img.height * 0.6)
    top = max(0, min(img.height - h, cy - int(h * 0.55)))
    left = (img.width - w) // 2
    return img.crop((left, top, left + w, top + h)).convert("RGB")


def render_scene(data, w, h, still, S):
    """卡通期封面：故事画面铺满，下方压暗放大字钩子，左上角频道名。横版：左边画面，右边大字。"""
    if w > h:
        left = render_scene_img(w * 56 // 100, h, still)
        img = _background(w, h, S["stops"], [_hex(g) for g in S.get("glows", GLOWS)[:2]])
        img.paste(left, (0, 0))
        d = ImageDraw.Draw(img, "RGBA")
        x0, pad = left.width + int(w * 0.04), int(w * 0.04)
        nf = _f(int(h * 0.05))
        d.rounded_rectangle((x0, pad, x0 + d.textlength(S["name"], font=nf) + 48, pad + nf.size + 30), 20, fill=_hex(S.get("mark", MARK)) + (235,))
        d.text((x0 + 24, pad + 12), S["name"], font=nf, fill=(20, 12, 8))
        lines = _hook_lines(data, 6)
        fs = int(h * 0.12)
        _draw_hook(d, lines, x0, (h - int(fs * 1.2) * len(lines)) // 2, w - x0 - pad, fs)
        return img
    img = render_scene_img(w, h, still)
    shade = Image.new("RGB", (w, h), (12, 8, 6))
    mask = Image.linear_gradient("L").resize((w, h)).point(lambda v: int(max(0, v - 110) * 1.6))
    img = Image.composite(shade, img, mask)
    d = ImageDraw.Draw(img, "RGBA")
    pad = int(w * 0.06)
    nf = _f(int(min(w, h) * 0.05))
    name = S["name"]
    tw = d.textlength(name, font=nf)
    d.rounded_rectangle((pad, pad, pad + tw + 48, pad + nf.size + 30), 20, fill=_hex(S.get("mark", MARK)) + (235,))
    d.text((pad + 24, pad + 12), name, font=nf, fill=(20, 12, 8))
    lines = _hook_lines(data, 9 if w < h else 12)
    fs = int(min(w, h) * (0.11 if w < h else 0.1))
    y = h - int(h * 0.06) - int(fs * 1.2) * len(lines)
    _draw_hook(d, lines, pad, y, w - 2 * pad, fs)
    return img


def render_hook(data, w, h, color_of, S):
    """大字封面：渐变底上只放钩子句，字号尽量大，下方一排分段标签。"""
    img = _background(w, h, S["stops"], [_hex(g) for g in S.get("glows", GLOWS)[:2]])
    d = ImageDraw.Draw(img, "RGBA")
    pad = int(w * 0.08)
    nf = _f(int(min(w, h) * 0.045))
    d.text((pad, pad), S["name"], font=nf, fill=(255, 255, 255, 220))
    d.rounded_rectangle((pad, pad + nf.size + 18, pad + 90, pad + nf.size + 30), 6, fill=_hex(S.get("mark", MARK)))
    lines = _hook_lines(data, 6 if w < h else 9)
    fs = int(min(w, h) * 0.16)
    block = int(fs * 1.2) * len(lines)
    _draw_hook(d, lines, pad, (h - block) // 2 - int(h * 0.03), w - 2 * pad, fs)
    x, y = pad, h - pad - int(min(w, h) * 0.06)
    tf = _f(int(min(w, h) * 0.034))
    for i, it in enumerate(data["items"][:4]):
        t = it.get("title", "").replace("|", "")[:8]
        tl = d.textlength(t, font=tf)
        if x + tl + 40 > w - pad:
            break
        d.rounded_rectangle((x, y, x + tl + 36, y + tf.size + 24), 999, fill=_hex(color_of(it.get("tag", ""), i)) + (235,))
        d.text((x + 18, y + 10), t, font=tf, fill=(20, 20, 40))
        x += tl + 52
    return img


STYLES = ("list", "hook")


def pick_style(data, S, has_still):
    """封面版式：有卡通画面用 scene；否则按频道 + 日期在 list / hook 之间轮换，同一期两种比例用同一种。"""
    if has_still:
        return "scene"
    import hashlib
    h = int(hashlib.md5(f"{S.get('id', '')}|{data.get('date', '')}|{data.get('topic', '')}".encode()).hexdigest(), 16)
    return STYLES[h % len(STYLES)]


def covers(data, color_of, S=None, still=None):
    """返回 {"portrait": base64, "landscape": base64, "style": 版式}（JPEG）。still：卡通期的一帧画面（PIL Image）。"""
    S = S or {"name": "热点快报", "slogan": "一分钟看懂天下事", "stops": STOPS, "mark": MARK}
    style = pick_style(data, S, still is not None)
    fn = {"scene": lambda w, h: render_scene(data, w, h, still, S), "hook": lambda w, h: render_hook(data, w, h, color_of, S),
          "list": lambda w, h: render(data, w, h, color_of, S)}[style]
    return {"portrait": b64jpeg(ai_stamp(fn(1080, 1440))), "landscape": b64jpeg(ai_stamp(fn(1440, 1080))), "style": style}


def ai_stamp(img, text="AI生成"):
    """封面右下角的小标识：封面也是生成的图片，按《人工智能生成合成内容标识办法》要显式标出。"""
    img = img.convert("RGB")
    d = ImageDraw.Draw(img, "RGBA")
    f = _f(max(22, img.width // 40))
    l, t, r, b = d.textbbox((0, 0), text, font=f)
    pad = f.size // 2
    x1, y1 = img.width - f.size, img.height - f.size
    x0, y0 = x1 - (r - l) - 2 * pad, y1 - (b - t) - pad * 3 // 2
    d.rounded_rectangle((x0, y0, x1, y1), radius=pad, fill=(0, 0, 0, 120))
    d.text((x0 + pad - l, y0 + pad * 3 // 4 - t), text, font=f, fill=(255, 255, 255, 235))
    return img


if __name__ == "__main__":
    import os
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    from gen_hf import color, series
    data = json.load(open(sys.argv[1]))
    out = sys.argv[2]
    os.makedirs(out, exist_ok=True)
    render(data, 1080, 1440, color, series(data)).save(f"{out}/cover_portrait.jpg", quality=90)
    render(data, 1440, 1080, color, series(data)).save(f"{out}/cover_landscape.jpg", quality=90)
    print("ok")
