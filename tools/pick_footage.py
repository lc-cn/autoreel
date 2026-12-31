"""自影 · 实拍先看图再挑：每组搜索词拼一张候选图，看过再决定用哪一段；都不合适就不用实拍。

素材库只按标签匹配，第一条常常对不上（「person yawning」第一条是狮子），所以出片前先看图：

    python3 tools/pick_footage.py <频道id> <script.json> --work $W
        # 生成 $W/候选/*.jpg，每张是一组搜索词的最多 12 段候选，左上角是编号；画面已按竖屏裁好，看到什么成片就是什么
    python3 tools/pick_footage.py <频道id> <script.json> --work $W --set "hook=3 1.1=5 1.2=none 2.1=2"
        # 把选择写回 script.json。none = 都不合适：去掉这组搜索词，一段里全去掉就改成文字画面

编号「段.组」：1.2 是第 1 段的第 2 组搜索词；hook 是开场垫底。改了搜索词要重新跑第一条再挑。
"""
import argparse
import hashlib
import io
import json
import os
import sys
import time
from concurrent.futures import ThreadPoolExecutor

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import footage  # noqa: E402
import formats as FM  # noqa: E402
import scenes as SC  # noqa: E402

CW, CH, COLS = 216, 384, 6  # 每个候选画面的大小（9:16）、每行几个
FONT = "/usr/share/fonts/truetype/wqy/wqy-zenhei.ttc"


def slots(data, fmt):
    """这份稿子要实拍的地方：[(编号, 搜索词, 对应的口播)]。讲到伤亡、事故这类内容的段落不配实拍，直接不列。"""
    if fmt == "kinetic":
        return [], []
    ctx = SC.Ctx("/tmp/autoreel-pick", ROOT, "")
    ctx.screen(data)
    items = data.get("items") or []
    out, skipped = [], []
    hq = SC.hook_query(data, [q for it in items for q in FM._queries(it)]) if fmt in ("classic", "immersive") else None
    if isinstance(hq, str):
        (skipped if "h" in ctx.risky else out).append(("hook", hq, data.get("hook") or ""))
    for i, it in enumerate(items):
        for k, q in enumerate(q for q in FM._queries(it) if isinstance(q, str)):
            (skipped if str(i) in ctx.risky or footage.sensitive(q) else out).append((f"{i + 1}.{k + 1}", q, it.get("say") or ""))
    return out, skipped


def sheet(cands, path):
    from PIL import Image, ImageDraw, ImageFont, ImageOps

    errs = []

    def thumb(c):
        err = None
        for wait in (0, 1, 3):  # 素材站偶尔限流：等一下再试
            time.sleep(wait)
            try:
                im = Image.open(io.BytesIO(footage._get(c["thumb"], timeout=20))).convert("RGB")
                return ImageOps.fit(im, (CW, CH), Image.LANCZOS)
            except Exception as e:  # noqa: BLE001
                err = e
        errs.append(f"{type(err).__name__}: {err}")
        return None

    with ThreadPoolExecutor(6) as ex:
        ims = list(ex.map(thumb, cands))
    rows = (len(cands) + COLS - 1) // COLS
    W = Image.new("RGB", (min(COLS, len(cands)) * (CW + 6) + 6, rows * (CH + 6) + 6), "white")
    d = ImageDraw.Draw(W)
    big, small = ImageFont.truetype(FONT, 40), ImageFont.truetype(FONT, 20)
    for n, im in enumerate(ims):
        x, y = 6 + n % COLS * (CW + 6), 6 + n // COLS * (CH + 6)
        if im:
            W.paste(im, (x, y))
        else:
            d.text((x + 40, y + 180), "图没取到", font=small, fill="black")
        d.rectangle((x, y, x + 58, y + 50), fill=(20, 20, 20))
        d.text((x + 8, y + 2), str(n + 1), font=big, fill=(255, 216, 74))
        d.text((x + 66, y + 6), f"{cands[n]['dur']} 秒", font=small, fill="white", stroke_width=2, stroke_fill="black")
    W.save(path, quality=88)
    return errs


def make(data, fmt, out_dir):
    want, skipped = slots(data, fmt)
    for sid, q, _ in skipped:
        print(f"{sid}「{q}」：这一段讲的内容不配实拍，会用文字画面，不用挑")
    if not want:
        print("这一期没有要挑的实拍。" + ("大字快剪不用实拍。" if fmt == "kinetic" else ""))
        return
    if not (os.environ.get("PEXELS_API_KEY") or os.environ.get("PIXABAY_API_KEY")):
        print("没有 PEXELS_API_KEY / PIXABAY_API_KEY，实拍会自动改成文字画面，不用挑。")
        return
    os.makedirs(out_dir, exist_ok=True)
    qs = list(dict.fromkeys(q for _, q, _ in want))
    with ThreadPoolExecutor(4) as ex:
        found = dict(zip(qs, ex.map(footage.candidates, qs)))
    json.dump({"at": time.time(), "found": found}, open(os.path.join(out_dir, "候选.json"), "w"), ensure_ascii=False, indent=1)
    files = {}
    for q in qs:
        if found[q]:
            files[q] = os.path.join(out_dir, hashlib.md5(q.encode()).hexdigest()[:8] + ".jpg")
            errs = sheet(found[q], files[q])
            if errs:
                print(f"⚠ 「{q}」有 {len(errs)}/{len(found[q])} 张图没取到（{errs[0][:160]}）。再跑一次本命令；还不行就用 curl 下载 候选.json 里的 thumb 看图，编号就是列表顺序，别因此整段改成文字画面")
    print("逐张看候选图，对照口播挑编号（画面里看得见的东西要和口播说的是一回事；都不合适就写 none）：")
    for sid, q, say in want:
        print(f"\n{sid}「{q}」 {files.get(q) or '没搜到，写 none 或换搜索词'}\n   口播：{say[:80]}")
    print("\n挑好后：--set \"" + " ".join(f"{sid}=编号" for sid, _, _ in want) + "\"")


def apply(data, fmt, spec, out_dir):
    """把选择写进 data（原地改）。返回说明文字列表。"""
    f = os.path.join(out_dir, "候选.json")
    if not os.path.exists(f):
        raise SystemExit("还没有候选图：先不带 --set 运行一次")
    found = json.load(open(f, encoding="utf-8"))["found"]
    want, _ = slots(data, fmt)
    byid = {sid: q for sid, q, _ in want}
    choice = {}
    for part in spec.replace("，", " ").replace(",", " ").split():
        sid, _, v = part.partition("=")
        if sid not in byid:
            raise SystemExit(f"没有「{sid}」这个位置，可选：{'、'.join(byid)}")
        n = len(found.get(byid[sid]) or [])
        if v != "none" and not (v.isdigit() and 1 <= int(v) <= n):
            raise SystemExit(f"{sid} 写的是「{v}」，要写 1–{n} 的编号或 none")
        choice[sid] = v
    miss = [s for s in byid if s not in choice]
    if miss:
        raise SystemExit(f"还有没挑的：{'、'.join(miss)}（不合适就写 none）")
    used, picks, notes = {}, {}, []
    for sid, v in choice.items():
        if v == "none":
            continue
        c = found[byid[sid]][int(v) - 1]
        if c["url"] in used:
            raise SystemExit(f"{sid} 和 {used[c['url']]} 选了同一段素材，一期里不能重复，换一个")
        used[c["url"]] = sid
        picks["hook" if sid == "hook" else byid[sid]] = {**{k: c.get(k, "") for k in ("src", "url", "source", "author", "desc", "dur")}, "query": byid[sid]}
    if choice.get("hook") == "none":
        data["hook_bg"] = "none"
        notes.append("开场不垫实拍")
    elif "hook" in choice:
        data["hook_bg"] = byid["hook"]  # 写明，免得正文去掉搜索词后借到别的
    for i, it in enumerate(data["items"]):
        drop = {byid[s] for s, v in choice.items() if v == "none" and s.split(".")[0] == str(i + 1)}
        if not drop:
            continue
        sh = it.get("shot") or {}
        if sh.get("queries"):
            sh["queries"] = [q for q in sh["queries"] if q not in drop]
            if not sh["queries"]:
                del sh["queries"]
        for o in (sh, it):
            for k in ("query", "bg"):
                if o.get(k) in drop:
                    del o[k]
        if sh.get("type") == "footage" and not FM._queries(it):
            it["shot"] = {"type": "text"}
            notes.append(f"第 {i + 1} 段没有合适的实拍，改成文字画面；能换成 chart / timeline / quote / map 更好")
    data["picks"] = picks
    return notes + [f"挑好 {len(picks)} 段实拍"]


def main():
    ap = argparse.ArgumentParser(description="自影 · 实拍先看图再挑")
    ap.add_argument("channel")
    ap.add_argument("script")
    ap.add_argument("--work", help="工作目录，默认 script.json 所在的文件夹")
    ap.add_argument("--set", dest="spec", help='挑选结果，例如 "hook=3 1.1=5 1.2=none"')
    a = ap.parse_args()
    data = json.load(open(a.script, encoding="utf-8"))
    S = json.load(open(os.path.join(ROOT, "channels", a.channel, "channel.json"), encoding="utf-8"))
    fmt = FM.pick(data, S)
    out_dir = os.path.join(a.work or os.path.dirname(os.path.abspath(a.script)), "候选")
    if a.spec is None:
        make(data, fmt, out_dir)
        return
    for n in apply(data, fmt, a.spec, out_dir):
        print(n)
    json.dump(data, open(a.script, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print(f"已写回 {a.script}")


if __name__ == "__main__":
    main()
