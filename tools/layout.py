"""自影 · 文字排版：断行、按宽度定字号。画面（gen_hf / formats）和封面（make_cover）共用。

规则：一行放不下就先断行（标点后面 → 关键词边上 → 词语之间），断完还放不下就缩小字号，不让文字跑出画面。
标点不放在行首，关键词（**…**）尽量不拆开。
"""
import html
import re

CLOSING = "」』）)》〉】，。、！？；：,.!?;:%％"


def plain(t):
    return t.replace("**", "")


def em(t):
    """一行字有多宽，单位是字号：汉字和全角标点算 1，数字、字母按 0.62，空格 0.35。"""
    return sum(1.0 if ord(c) > 0x2E7F or c in "…—“”‘’·" else 0.35 if c == " " else 0.62 for c in plain(t))


def fit(lines, width, size, share=0.97):
    """按最长的一行定字号：放得下就用 size，放不下就缩小。"""
    return int(min(size, width * share / max(1.0, max((em(x) for x in lines), default=1.0))))


def split_marks(t):
    """按 | 断行；断点落在 **关键词** 中间时，两边都补上标记。"""
    out, on = [], False
    for x in t.split("|"):
        x = ("**" if on else "") + x
        if x.count("**") % 2:
            x, on = x + "**", True
        else:
            on = False
        if plain(x).strip():
            out.append(x.replace("****", ""))
    return out or [t.replace("|", "")]


def split_title(t, n=8):
    """标题超过 n 字时折成两行，断点靠近中间，优先断在词语之间，且不切断数字、英文，标点不放行首。"""
    if "|" in t:
        return [x for x in t.split("|") if x][:2]
    if len(t) <= n:
        return [t]
    mid = len(t) / 2
    ok = [k for k in range(2, len(t) - 1) if t[k] not in CLOSING and not (re.match(r"[0-9A-Za-z.%]", t[k - 1]) and re.match(r"[0-9A-Za-z.%]", t[k]))]
    try:
        import rjieba
        acc, bounds = 0, set()
        for w in rjieba.cut(t):
            acc += len(w)
            bounds.add(acc)
        ok = [k for k in ok if k in bounds and abs(k - mid) <= len(t) / 4 + 1] or ok
    except ImportError:
        pass
    k = min(ok, key=lambda k: abs(k - mid)) if ok else int(mid)
    return [t[:k], t[k:]]


def hook_lines(t, n=10):
    """钩子句断行：用 | 指定；否则不超过 n 字一行，优先在中间附近的逗号、顿号后面断，重点（**…**）不拆开。"""
    if "|" in t:
        return split_marks(t)[:3]
    plain = re.sub(r"\*\*", "", t)
    if len(plain) <= n:
        return [t]
    # 在原文（含 ** 标记）里找断点：标点后面，且不在 ** 里面
    cands, inside, cnt = [], False, 0
    k = 0
    while k < len(t):
        if t.startswith("**", k):
            inside = not inside; k += 2; continue
        cnt += 1
        if t[k] in "，、：；？！。,;?!" and not inside:
            cands.append((k + 1, cnt))
        k += 1
    mid = len(plain) / 2
    good = [c for c in cands if abs(c[1] - mid) <= max(3, len(plain) / 4) and c[1] <= n + 2 and len(plain) - c[1] <= n + 2]
    if good:
        pos = min(good, key=lambda c: abs(c[1] - mid))[0]
        return [t[:pos], t[pos:]]
    if "**" in t:
        return [t]
    import rjieba
    bounds, acc = [], 0
    for w in rjieba.cut(plain):
        acc += len(w)
        bounds.append(acc)
    closing = "」』）)》〉】，。、！？；：,.!?;:"
    ok = [b for b in bounds[:-1] if b <= n + 1 and len(plain) - b <= n + 1 and plain[b] not in closing and plain[b - 1] not in "「『（(《〈【"]
    ok = ok or [b for b in bounds[:-1] if plain[b] not in closing and plain[b - 1] not in "「『（(《〈【"] or bounds[:-1] or [int(mid)]
    k = min(ok, key=lambda b: abs(b - mid))
    return [plain[:k], plain[k:]]


def split_even(t, k):
    """没有标点、没有标记的长句平均断成 k 行，断在词语之间，不切断数字和英文。"""
    import rjieba
    acc, bounds = 0, []
    for w in rjieba.cut(t):
        acc += len(w)
        if acc < len(t) and t[acc] not in CLOSING and t[acc - 1] not in "「『（(《〈【" and not re.match(r"[0-9A-Za-z.%]{2}|[零一二三四五六七八九十百千万亿两][零一二三四五六七八九十百千万亿两元块个年月日岁倍次条家]", t[acc - 1:acc + 1]):
            bounds.append(acc)
    cuts = []
    for j in range(1, k):
        left = [b for b in bounds if b > (cuts[-1] if cuts else 0)]
        if left:
            cuts.append(min(left, key=lambda b: abs(b - len(t) * j / k)))
    return [t[a:b] for a, b in zip([0] + cuts, cuts + [len(t)])]


def split_lines(t, n=10, most=3, slack=1):
    """断成最多 most 行，每行尽量不超过 n 字（多 slack 个字以内不再拆）。用 | 指定过断行的照用，太长的行才继续拆。"""
    if em(t) > 2 * (n + slack) and most >= 3 and "**" not in t and not re.search(r"[|，、：；？！。,;?!]", t[:-1]):
        return split_even(t, 3)
    ls = split_marks(t)[:most] if "|" in t else [t]
    while len(ls) < most:
        j = max(range(len(ls)), key=lambda i: em(ls[i]))
        if em(ls[j]) <= n + slack:
            break
        parts = hook_lines(ls[j], n)[:2]
        if len(parts) < 2 and "**" in ls[j]:  # 带关键词又没有标点：在关键词前后断开（关键词本身不拆），后面跟着的标点留在上一行
            s = ls[j]
            marks = [m.start() for m in re.finditer(r"\*\*", s)]
            cuts = []
            for c in marks[::2] + [m + 2 for m in marks[1::2]]:
                while 0 < c < len(s) and s[c] in CLOSING:
                    c += 1
                if plain(s[:c]) and plain(s[c:]):
                    cuts.append(c)
            if cuts:
                c = min(cuts, key=lambda c: abs(len(plain(s[:c])) - len(plain(s)) / 2))
                parts = [s[:c], s[c:]]
        if len(parts) < 2:
            break
        ls[j:j + 1] = [x for x in parts if plain(x)]
    return ls


def fit_lines(t, n, width, size, most=3, height=None, leading=1.3):
    """断行 + 定字号，返回 (各行, 字号)。给了 height 时，多行加起来也不超过这个高度。"""
    ls = split_lines(t, n, most)
    fs = fit(ls, width, size)
    return ls, int(min(fs, height / leading / len(ls))) if height else fs


def mark_html(lines):
    """各行转成 HTML：**…** 变成 <em>，行之间用 <br />。"""
    return "<br />".join(re.sub(r"[*][*](.+?)[*][*]", r"<em>\1</em>", html.escape(x)) for x in lines)


def follow_text(slogan):
    """「关注我 · 每天……」：口号自己说了频率（每天、每晚、每周……）就不再加「每天」。"""
    return slogan if re.match(r"每|天天", slogan) else "每天" + slogan
