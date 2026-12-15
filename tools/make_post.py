"""自影 · 一条命令出图文稿：稿子（post-src.json）→ 检查 → 配图（封面、卡片）→ 内容清单 → 推送 → 通知

长文（article）、图文笔记（note）、短文案（text）都用它，视频仍用 make.py。分工和 make.py 一样：
你（AI）按频道 brief.md 写稿子，脚本负责检查、配图、打包和推送。
    python3 tools/make_post.py <频道id> <post-src.json> [--date YYYY-MM-DD] [--slot HHMM] [--order-file 生产单.json]
    python3 tools/make_post.py <频道id> <post-src.json> --date YYYY-MM-DD --push-only [--notify]   # 看过检查图后推送

稿子格式（post-src.json，只有 title 必填，其他按类型要求）：
{
  "kind": "article",                       可省略，默认按频道 channel.json 的 kind
  "title": "…", "shortTitle": "…",         shortTitle：小红书这类标题限 20 字的平台用
  "summary": "…",                          摘要（长文建议写，80–150 字）
  "body": "Markdown 正文",                  长文必填
  "shortBody": "…",                        图文笔记的正文、短文案必填；长文可以写一段用来发微博
  "cover": { "hook": "封面大字，可以用 | 分行", "sub": "封面小字" },   可省略，默认用标题
  "cards": [ { "title": "卡片标题", "text": "卡片正文" } ],         图文笔记必填 3–9 张；长文可选（标题 ≤24 字，正文 ≤120 字）
  "tags": [], "topics": [], "keywords": [], "sources": ["…"]
}

退出码：0 成功；2 需要改稿（原因在输出和 结果.json 里）；1 出错。
工作目录默认 /tmp/autoreel-work/<频道>-<日期>/，检查图在 内容包/ 下（cover-*.jpg、images/*.jpg），推送前逐张看一遍。
"""
import argparse
import datetime
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import manifest  # noqa: E402

# 各类型的长度限制（字数按去掉空白后的字符数）。频道 channel.json 的 "post": {…} 里可以覆盖
LIMITS = {
    "title": 30,          # 多数平台标题上限
    "shortTitle": 20,     # 小红书标题上限
    "summary": [0, 200],
    "body": [1200, 8000],   # 长文正文
    "note_body": [80, 1000],  # 图文笔记正文
    "text_body": [60, 300],   # 短文案
    "cards": [3, 9],
    "card_text": 120,       # 每张卡片正文上限（放得下、看得清）
    "card_title": 24,
}
KIND_NAME = {"article": "长文", "note": "图文", "text": "短文案"}


def beijing_today():
    return datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=8))).strftime("%Y-%m-%d")


def clen(s):
    return len(re.sub(r"\s", "", str(s or "")))


def limits(S):
    lim = dict(LIMITS)
    lim.update((S.get("post") or {}).get("limits") or {})
    return lim


def check(src, S, kind):
    """返回 (problems, warnings)。"""
    P, W = [], []
    lim = limits(S)
    t = str(src.get("title") or "").strip()
    if not t:
        P.append("title 必填")
    elif clen(t) > lim["title"]:
        P.append(f"标题 {clen(t)} 字，超过 {lim['title']} 字")
    st = str(src.get("shortTitle") or "").strip()
    if kind == "note" and not st and clen(t) > lim["shortTitle"]:
        P.append(f"图文笔记的标题要在 {lim['shortTitle']} 字以内：标题 {clen(t)} 字，另写一个 shortTitle")
    if st and clen(st) > lim["shortTitle"]:
        P.append(f"shortTitle {clen(st)} 字，超过 {lim['shortTitle']} 字")
    lo, hi = lim["summary"]
    if src.get("summary") and not lo <= clen(src["summary"]) <= hi:
        P.append(f"摘要 {clen(src['summary'])} 字，要在 {lo}–{hi} 字")
    if kind == "article":
        lo, hi = lim["body"]
        n = clen(src.get("body"))
        if not lo <= n <= hi:
            P.append(f"正文 {n} 字，长文要在 {lo}–{hi} 字")
        if not src.get("summary"):
            W.append("没写摘要：博客类平台会截正文开头当摘要，建议写一段 80–150 字的")
        if not re.search(r"^#{2,3}\s", str(src.get("body") or ""), re.M):
            W.append("正文没有小标题（## 或 ###）：长文分几节读起来更轻松")
    sb_key = {"note": "note_body", "text": "text_body"}.get(kind)
    if sb_key:
        lo, hi = lim[sb_key]
        n = clen(src.get("shortBody"))
        if not lo <= n <= hi:
            P.append(f"shortBody {n} 字，{KIND_NAME[kind]}要在 {lo}–{hi} 字")
    cards = src.get("cards") or []
    if not isinstance(cards, list) or not all(isinstance(c, dict) for c in cards):
        P.append("cards 要是 [{title, text}] 数组")
        cards = []
    if kind == "note":
        lo, hi = lim["cards"]
        if not lo <= len(cards) <= hi:
            P.append(f"图文笔记要 {lo}–{hi} 张卡片，现在 {len(cards)} 张")
    for i, c in enumerate(cards):
        if not str(c.get("title") or "").strip():
            P.append(f"第 {i + 1} 张卡片没有标题")
        elif clen(c.get("title")) > lim["card_title"]:
            P.append(f"第 {i + 1} 张卡片标题 {clen(c.get('title'))} 字，超过 {lim['card_title']} 字")
        if str(c.get("text") or "").count("\n") > 6:
            P.append(f"第 {i + 1} 张卡片正文换行太多（最多 7 行），放不下")
        if clen(c.get("text")) > lim["card_text"]:
            P.append(f"第 {i + 1} 张卡片正文 {clen(c.get('text'))} 字，超过 {lim['card_text']} 字（放不下）")
    if S.get("news") and not [s for s in src.get("sources") or [] if str(s).strip()]:
        P.append("时事类频道要写 sources（具体来源）")
    for k in ("tags", "topics", "keywords", "sources"):
        if not isinstance(src.get(k, []), list):
            P.append(f"{k} 要是数组")
    # 平台规则自检：借用视频稿的检查（标题党、绝对化用语、财经和医疗建议、引流……）
    try:
        import compliance
        paras = [p for p in re.split(r"\n\s*\n", str(src.get("body") or "")) if p.strip()]
        data = {"hook": t, "headline": st, "items": [{"title": c.get("title"), "say": c.get("text")} for c in cards]
                + [{"title": "", "say": p} for p in paras] + [{"title": "", "say": src.get("summary")}, {"title": "", "say": src.get("shortBody")}],
                "hashtags": (src.get("tags") or []) + (src.get("topics") or [])}
        S2 = dict(S, news=False)  # 来源要求上面按整篇查过了，不按视频的「每段写来源」查
        p2, w2 = compliance.check(data, S2)
        rn = lambda x: re.sub(r"第(\d+)段", "某一段", x).replace("hook「", "标题「").replace("headline「", "短标题「")  # noqa: E731
        P += [rn(x) for x in p2]
        W += w2
    except Exception as e:
        W.append(f"平台规则自检没跑成：{e}")
    return P, W


# ───── 配图 ─────

def theme(S):
    from make_cover import STOPS, _hex
    th = S.get("theme") or {}
    stops = S.get("stops") or [(t, tuple(c)) for t, c in th.get("stops") or []] or STOPS
    glows = [_hex(g) for g in (S.get("glows") or th.get("glows") or ["#5b7cff", "#ff5fa2"])[:2]]
    mark = _hex(S.get("mark") or th.get("mark") or "#ff4646")
    return stops, glows, mark


def wrap(d, text, font, max_w):
    """按宽度折行（中文逐字，英文单词不拆）。保留原有换行。"""
    lines = []
    for para in str(text or "").split("\n"):
        cur = ""
        toks = []
        for tok in re.findall(r"[A-Za-z0-9_.\-/:#@+%]+|\s+|.", para):
            if d.textlength(tok, font=font) > max_w:  # 比一行还宽的英文串（长网址）按字符拆
                toks += list(tok)
            else:
                toks.append(tok)
        for tok in toks:
            if d.textlength(cur + tok, font=font) <= max_w or not cur:
                cur += tok
            else:
                lines.append(cur.rstrip())
                cur = tok.lstrip()
        lines.append(cur.rstrip())
    return lines


def render_cover(S, hook, sub, w, h):
    from PIL import ImageDraw
    from make_cover import _background, _f, ai_stamp
    stops, glows, mark = theme(S)
    img = _background(w, h, stops, glows)
    d = ImageDraw.Draw(img, "RGBA")
    pad = int(min(w, h) * 0.08)
    small = _f(int(min(w, h) * 0.04))
    d.rounded_rectangle((pad, pad, pad + 12, pad + small.size + 8), 6, fill=mark)
    d.text((pad + 30, pad), S.get("name") or "", font=small, fill="white")
    lines = [x for x in str(hook).split("|") if x.strip()] if "|" in str(hook) else None
    size = int(min(w, h) * (0.11 if w < h else 0.1))
    from make_cover import _f as F
    while True:
        font = F(size)
        body = lines or wrap(d, hook, font, w - 2 * pad)
        if (len(body) * size * 1.25 <= h * 0.55 and all(d.textlength(x, font=font) <= w - 2 * pad for x in body)) or size <= 40:
            break
        size -= 4
    y = (h - len(body) * size * 1.25) / 2 - h * 0.03
    for ln in body:
        d.text((pad, y), ln, font=font, fill="white", stroke_width=2, stroke_fill=(0, 0, 0, 90))
        y += size * 1.25
    if sub:
        sf = _f(int(size * 0.38))
        for ln in wrap(d, sub, sf, w - 2 * pad)[:2]:
            d.text((pad, y + size * 0.2), ln, font=sf, fill=(255, 216, 74))
            y += sf.size * 1.4
    return ai_stamp(img)


def render_card(S, card, i, n, w=1080, h=1440):
    from PIL import ImageDraw
    from make_cover import _background, _f, ai_stamp
    stops, glows, mark = theme(S)
    img = _background(w, h, stops, glows)
    d = ImageDraw.Draw(img, "RGBA")
    pad = int(w * 0.08)
    small = _f(34)
    d.text((pad, pad), S.get("name") or "", font=small, fill=(255, 255, 255, 220))
    pg = f"{i}/{n}"
    d.text((w - pad - d.textlength(pg, font=small), pad), pg, font=small, fill=(255, 255, 255, 200))
    # 卡片：半透明白底圆角块，按内容高度上下居中；字少就用大字
    inner = w - 2 * pad - 40
    tsize = 72
    while tsize > 44 and len(wrap(d, card.get("title"), _f(tsize), inner - 30)) > 2:
        tsize -= 4
    tlines = wrap(d, card.get("title"), _f(tsize), inner - 30)
    max_h = h * 0.74 - 120 - len(tlines) * tsize * 1.3 - 40
    bsize = 60
    while bsize > 24 and len(wrap(d, card.get("text"), _f(bsize), inner)) * bsize * 1.6 > max_h:
        bsize -= 2
    blines = wrap(d, card.get("text"), _f(bsize), inner) if str(card.get("text") or "").strip() else []
    content = len(tlines) * tsize * 1.3 + (40 + len(blines) * bsize * 1.6 if blines else 0)
    box = min(max(content + 120, h * 0.42), h * 0.8)
    top = int(h * 0.53 - box / 2)
    d.rounded_rectangle((pad - 20, top, w - pad + 20, top + box), 36, fill=(255, 255, 255, 236))
    y = top + (box - content) / 2
    d.rounded_rectangle((pad + 20, y + 10, pad + 32, y + tsize), 6, fill=mark)
    for ln in tlines:
        d.text((pad + 50, y), ln, font=_f(tsize), fill=(24, 26, 40))
        y += tsize * 1.3
    y += 40
    for ln in blines:
        d.text((pad + 20, y), ln, font=_f(bsize), fill=(52, 56, 72))
        y += bsize * 1.6
    return ai_stamp(img)


def build_package(S, cfg, src, kind, D, slot, order_id, pkg, plan=None):
    """在 pkg 目录里生成封面、卡片和 post.json。返回清单。"""
    shutil.rmtree(pkg, ignore_errors=True)
    os.makedirs(pkg)
    cv = src.get("cover") or {}
    hook = cv.get("hook") or src.get("shortTitle") or src.get("title")
    sub = cv.get("sub") or (S.get("slogan") or "")
    covers = {}
    for ratio, (w, h), name in (("3:4", (1080, 1440), "cover-3x4.jpg"), ("16:9", (1600, 900), "cover-16x9.jpg")):
        render_cover(S, hook, sub, w, h).save(os.path.join(pkg, name), quality=90)
        covers[ratio] = name
    cards = src.get("cards") or []
    images = []
    if cards:
        os.makedirs(os.path.join(pkg, "images"))
    for i, c in enumerate(cards, 1):
        name = f"images/{i:02d}.jpg"
        render_card(S, c, i, len(cards)).save(os.path.join(pkg, name), quality=90)
        images.append(name)
    if kind == "note":  # 小红书这类平台第一张图就是封面
        images = [covers["3:4"]] + images
    body = src.get("body")
    decl = (cfg.get("publish") or {}).get("declaration", "内容由AI生成")
    if body and decl not in body:  # 长文末尾写上 AI 声明（《人工智能生成合成内容标识办法》）
        body = body.rstrip() + f"\n\n> {decl}\n"
    values = {
        "title": src.get("title"), "shortTitle": src.get("shortTitle"), "summary": src.get("summary"),
        "body": body, "shortBody": src.get("shortBody"),
        "cover": covers["16:9"] if kind == "article" else covers["3:4"], "covers": covers,
        "images": images, "tags": src.get("tags") or [], "topics": src.get("topics") or [], "keywords": src.get("keywords") or [],
    }
    doc = manifest.new_doc(kind, S, D, slot, values, cfg, sources=src.get("sources") or [], order_id=order_id)
    if isinstance(plan, list):  # 生产单指定了排期
        doc["publish"]["plan"], doc["publish"]["plan_source"] = plan, "order"
    manifest.write(doc, pkg)
    return doc


# ───── 推送 ─────

def git(*args, input_=None, cwd=None):
    r = subprocess.run(["git", *args], cwd=cwd or ROOT, input=input_, capture_output=True, text=True)
    if r.returncode != 0:
        raise RuntimeError(f"git {' '.join(args[:2])} 失败：{r.stderr.strip()[-500:]}")
    return r.stdout.strip()


def tree_of(path):
    """把目录（含子目录）写成 git tree，返回 sha。"""
    lines = []
    for n in sorted(os.listdir(path)):
        p = os.path.join(path, n)
        if os.path.isdir(p):
            if any(os.scandir(p)):  # 空目录 git 里放不了，跳过
                lines.append(f"040000 tree {tree_of(p)}\t{n}")
        elif os.path.isfile(p):
            lines.append(f"100644 blob {git('hash-object', '-w', p)}\t{n}")
    return git("mktree", input_="\n".join(lines) + "\n")


def push_package(branch, pkg):
    """推到 clip- 分支（不切换分支、不动工作区）。远端已有就跳过、不覆盖，返回 None。"""
    r = subprocess.run(["git", "ls-remote", "--exit-code", "--heads", "origin", branch], cwd=ROOT, capture_output=True, text=True)
    if r.returncode == 0:
        return None
    if r.returncode != 2:  # 2 = 远端没有这个分支；其他是网络或权限问题
        raise RuntimeError(f"查不了远端分支：{r.stderr.strip()[-300:]}")
    commit = git("-c", "user.name=autoreel-bot", "-c", "user.email=autoreel-bot@users.noreply.github.com", "commit-tree", tree_of(pkg), "-m", branch)
    git("push", "origin", f"{commit}:refs/heads/{branch}")
    return f"已推送 {branch}"


def main():
    ap = argparse.ArgumentParser(description="自影 · 一条命令出图文稿")
    ap.add_argument("channel")
    ap.add_argument("src")
    ap.add_argument("--date", help="发布日 YYYY-MM-DD（北京时间），默认今天")
    ap.add_argument("--slot", help="一天多条时这一条的时分 HHMM，分支 clip-<日期>-<频道>-<HHMM>")
    ap.add_argument("--order", help="生产单 id，写进 post.json 的 order_id")
    ap.add_argument("--order-file", help="生产单 JSON（autoreel.order/1）：取它的 id 和指定排期 publish.plan")
    ap.add_argument("--work", help="工作目录")
    ap.add_argument("--push", action="store_true", help="检查通过就直接推送（不看检查图，不建议）")
    ap.add_argument("--push-only", action="store_true", help="不重新生成，把上一次通过检查的内容包推送出去")
    ap.add_argument("--notify", action="store_true")
    a = ap.parse_args()
    if a.slot and not re.match(r"^\d{4}$", a.slot):
        raise SystemExit("--slot 要是 HHMM")
    S = json.load(open(os.path.join(ROOT, "channels", a.channel, "channel.json"), encoding="utf-8"))
    cfg = json.load(open(os.path.join(ROOT, "autoreel.config.json"), encoding="utf-8"))
    src = json.load(open(a.src, encoding="utf-8"))
    kind = src.get("kind") or manifest.kind_of(S)
    if kind not in KIND_NAME:
        raise SystemExit(f"make_post.py 只做长文、图文、短文案（kind = article / note / text），{kind} 用 make.py")
    order = json.load(open(a.order_file, encoding="utf-8")) if a.order_file else {}
    if order and order.get("action", "produce") != "produce":
        raise SystemExit(f"make_post.py 还不支持 action = {order.get('action')}：照实回报失败，不要手动改分支")
    order_id = a.order or order.get("id")
    D = a.date or beijing_today()
    W = a.work or os.path.join(tempfile.gettempdir(), "autoreel-work", f"{a.channel}-{D}" + (f"-{a.slot}" if a.slot else ""))
    os.makedirs(W, exist_ok=True)
    pkg = os.path.join(W, "内容包")
    res = {"channel": a.channel, "date": D, "kind": kind, "problems": [], "warnings": []}

    def finish(code):
        json.dump(res, open(os.path.join(W, "结果.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
        if code == 2 and a.notify and a.push_only:  # 只在推送这一步失败时通知（写稿阶段退回改稿是正常流程）
            import notify
            for n, r in notify.send("failed", f"{S.get('name', a.channel)} {D} 没推送出去", "；".join(res["problems"])[:500],
                                    channel=a.channel, branch=manifest.branch_name(a.channel, D, a.slot), order=order_id or ""):
                print(f"通知 {n}：{r}")
        sys.exit(code)

    if not a.push_only:
        P, Wn = check(src, S, kind)
        res["problems"], res["warnings"] = P, Wn
        for x in Wn:
            print("· " + x)
        if P:
            for x in P:
                print("✗ " + x)
            print(f"需要改稿：改好 {a.src} 再运行")
            finish(2)
        json.dump(src, open(os.path.join(W, "post-src.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
        doc = build_package(S, cfg, src, kind, D, a.slot, order_id, pkg, (order.get("publish") or {}).get("plan"))
        res["ok"] = True
        shown = [os.path.join(pkg, p) for p in manifest.files_of(doc)]
        print(f"✓ {KIND_NAME[kind]}「{doc['values']['title']}」内容包在 {pkg}")
        print("推送前逐张看一遍检查图：\n  " + "\n  ".join(shown))
        if not a.push:
            finish(0)
    else:
        try:
            if not json.load(open(os.path.join(W, "结果.json"), encoding="utf-8")).get("ok"):
                raise ValueError
            doc = json.load(open(os.path.join(pkg, "post.json"), encoding="utf-8"))
        except Exception:
            res["problems"].append(f"{W} 里没有通过检查的内容包：先不带 --push-only 运行一次")
            print("✗ " + res["problems"][-1])
            finish(2)
        errs = manifest.validate(doc, pkg)
        if errs:
            res["problems"] += errs
            print("✗ " + "；".join(errs))
            finish(2)
        res["ok"] = True
    branch = doc["id"]
    res["branch"] = branch
    try:
        res["pushed"] = push_package(branch, pkg)
    except Exception as e:  # 网络、权限、git 出错：照实记下，按失败退出（带 --notify 会发失败通知）
        res["problems"].append(f"推送失败：{e}")
        print("✗ " + res["problems"][-1])
        a.push_only = True  # --push 直接推送失败也通知
        finish(2)
    if not res["pushed"]:
        res["skipped"] = f"远端已有 {branch}，跳过（不覆盖，里面可能有发布结果 status.json）"
        print(res["skipped"])
        finish(0)
    print(res["pushed"])
    try:  # 记进发布记录（默认分支 history/发布记录.jsonl），以后选题先查它，避免重复
        import history
        history.add_post(doc)
        res["history"] = history.commit_push()
    except Exception as e:  # 记录失败不影响已经推送的内容
        res["history"] = f"发布记录没写上：{e}"
    print(res["history"])
    if a.notify:
        import notify
        msg = f"{doc['values']['title']}\n{KIND_NAME[kind]}，已推送 {branch}"
        for n, r in notify.send("made", f"{S.get('name', a.channel)} {D} 已出稿", msg, channel=a.channel, video_title=doc["values"]["title"], branch=branch,
                                order=doc.get("order_id") or ""):
            print(f"通知 {n}：{r}")
    finish(0)


if __name__ == "__main__":
    main()
