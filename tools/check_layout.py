"""自影 · 渲染前的排版检查：多余的符号、跑出画面或卡片的文字、互相叠住的文字。

    python3 tools/check_layout.py <工程目录>      # make.py 渲染前自动调用
    check(proj, hf) -> (必须改的, 提醒的)

用 HyperFrames 的 inspect 在每条字幕、每个标题出现的中段各量一次（几秒钟），只挑和文字有关、肉眼看得出的问题。
inspect 跑不起来时只提醒，不挡出片。
"""
import html
import json
import os
import re
import subprocess
import sys

import layout as LY

HERE = os.path.dirname(os.path.abspath(__file__))
SLACK = 12  # 超出多少像素才算（字符本身的留白、描边会有几像素误差）


def stray(page):
    """字幕、标题里不该出现的符号：断行用的 |、没配对的 **、没处理的 {}，还有跑到行首的标点。"""
    body = re.sub(r"<(script|style)\b.*?</\1>", "", page, flags=re.S)
    out = []
    for block in re.split(r"</div>|</li>|<div\b[^>]*>|<li\b[^>]*>", body):
        for ln in re.split(r"<br ?/?>", block):
            t = html.unescape(re.sub(r"<[^>]+>", "", ln)).strip()
            if not t:
                continue
            if re.search(r"[|{}]|\*\*", t):
                out.append(f"画面文字里有多余的符号：「{t[:20]}」")
            elif len(t) > 1 and t[0] in LY.CLOSING:
                out.append(f"画面文字以标点开头：「{t[:20]}」")
    return list(dict.fromkeys(out))


def sample_times(page):
    ts, begin = set(), []
    for m in re.finditer(r'class="clip[^"]*"[^>]*data-start="([\d.]+)" data-duration="([\d.]+)"', page):
        s, d = float(m[1]), float(m[2])
        begin.append(s)
        if 0.3 <= d <= 30:
            ts.add(round(s + d * 0.6, 2))
    # 别的文字刚好在入场（从画面外滑进来、放大弹出）的时刻不量，否则会把动画当成出框
    ts = sorted(t for t in ts if not any(0 <= t - s < 0.3 for s in begin))
    keep = []
    for t in ts:  # 挨得太近的只量一次
        if not keep or t - keep[-1] >= 0.2:
            keep.append(t)
    return keep


def motion_cuts(page):
    """代码动效里镜头切换的时刻：切换的 0.7 秒里整个画面在平移，旧镜头的字必然有一半在画面外，不算出框。"""
    m = re.search(r"window\.MOTION = (\{.*?\}); window\.__mtl", page, re.S)
    if not m:
        return []
    info = json.loads(m[1].replace("<\\/", "</"))
    strip = lambda x: re.sub(r"[\s，。、！？；：,.!?;:“”「」《》（）()…—]", "", x)
    chars = [(c, a + (b - a) * i / len(strip(p))) for p, a, b in info["pieces"] for i, c in enumerate(strip(p))]
    text, cuts = "".join(c for c, _ in chars), [0.0]
    for w in re.findall(r"""^\s*M\.scene\(\s*(\d+|"[^"\n]*"|'[^'\n]*')""", page, re.M)[1:]:
        if w.isdigit():
            cuts += info["starts"][int(w) - 1:int(w)]
            continue
        i = -1
        while (i := text.find(strip(w[1:-1]), i + 1)) >= 0:
            if chars[i][1] >= cuts[-1] - 0.3:
                cuts.append(chars[i][1] - 0.25)
                break
    return cuts[1:]


def judge(issues):
    """从 inspect 的结果里挑出文字问题。"""
    must, warn = [], []
    for i in issues:
        t = re.sub(r"\s+", "", str(i.get("text") or ""))
        sel = str(i.get("selector") or "")
        if len(t) < 2 or "ghost" in sel or sel.endswith("em") or re.search(r"em:nth-of-type\(\d+\)$", sel):
            continue  # 装饰用的大序号、关键词弹一下时的放大，不算
        at = f"{float(i.get('time') or 0):.1f} 秒"
        over = max([abs(float(v)) for v in (i.get("overflow") or {}).values()] or [0])
        code = i.get("code")
        if code == "canvas_overflow" and over > SLACK:
            must.append(f"{at}「{t[:20]}」有 {over:.0f} 像素在画面外：把这句写短，或用 | 指定断行")
        elif code == "text_box_overflow" and over > SLACK:
            warn.append(f"{at}「{t[:20]}」超出所在的卡片 {over:.0f} 像素：看检查帧，明显就把这句写短")
        elif code == "content_overlap" and i.get("severity") == "error":
            warn.append(f"{at}「{t[:20]}」和别的文字叠在一起，看检查帧")
    texts = {re.search("「(.*?)」", x)[1] for x in must}
    warn = [x for x in warn if re.search("「(.*?)」", x)[1] not in texts]
    return list(dict.fromkeys(must)), list(dict.fromkeys(warn))


def motion_errors(hf, proj, env):
    r = subprocess.run([hf, "validate", "--no-contrast", "--json"], cwd=proj, env=env, capture_output=True, text=True, timeout=120)
    errs = json.loads(r.stdout[r.stdout.index("{"):]).get("errors") or []
    return list(dict.fromkeys("motion.js：" + str(e.get("text") or e.get("message") or e)[:300] for e in errs))


def check(proj, hf=None):
    page = open(os.path.join(proj, "index.html"), encoding="utf-8").read()
    bad = stray(page)
    hf = hf or os.path.join(HERE, "node_modules", ".bin", "hyperframes")
    cuts = motion_cuts(page)
    ts = [t for t in sample_times(page) if not any(-0.3 <= t - c <= 0.5 for c in cuts)]
    env = {**os.environ, "HYPERFRAMES_NO_TELEMETRY": "1", "DO_NOT_TRACK": "1"}
    try:
        r = subprocess.run([hf, "inspect", "--json", "--max-issues", "400", "--at", ",".join(map(str, ts))],
                           cwd=proj, env=env, capture_output=True, text=True, timeout=180)
        must, warn = judge(json.loads(r.stdout[r.stdout.index("{"):])["issues"])
        if "window.MOTION" in page:  # 代码动效：浏览器里真跑一遍，报错和画面空档都要改
            must = motion_errors(hf, proj, env) + must
    except Exception as e:  # noqa: BLE001
        return [], bad + [f"排版检查没跑成（{type(e).__name__}），请仔细看检查帧里的文字有没有出框、重叠"]
    return must, bad + warn


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit(__doc__)
    must, warn = check(sys.argv[1])
    for x in must:
        print("✗ " + x)
    for x in warn:
        print("· " + x)
    print("排版检查：" + ("没有问题" if not must + warn else f"{len(must)} 处要改，{len(warn)} 处留意"))
    sys.exit(2 if must else 0)
