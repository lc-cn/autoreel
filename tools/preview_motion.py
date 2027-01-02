"""自影 · 代码动效预览：不配音，按字数估时间，十几秒看到画面和问题。写 motion.js 时反复用它，满意了再正式出片。

    python3 tools/preview_motion.py <script.json> [输出目录]     # 默认输出到 script.json 旁边的 预览/

输出：排版和动效检查的结果，以及每 2 秒一格的 预览.jpg。真实配音的快慢和这里差一两成，动作跟着短语走，会自动对上。
"""
import glob
import json
import os
import re
import shutil
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
CPS = 5.0  # 估算语速：每秒念几个字


def fake_synth(lines, voice, target=None):
    import numpy as np
    import textnorm
    import tts
    sr, t, times, sents = 24000, 0.15, [], []
    for li, ln in enumerate(lines):
        a = t
        for s in re.findall(r"[^。！？!?]+[。！？!?]*", tts.display_text(ln["text"])):
            d = max(0.3, len(textnorm.spoken(s)) / CPS)
            sents.append((li, s, t, t + d))
            t += d + 0.2
        times.append((a, t - 0.2))
        t += 0.25
    fake_synth.last = {"sents": sents}
    tts.synth.last = fake_synth.last
    return np.zeros(int(t * sr), dtype="float32"), sr, times, 1.0


def main():
    if len(sys.argv) < 2:
        raise SystemExit(__doc__)
    src = os.path.abspath(sys.argv[1])
    out = os.path.abspath(sys.argv[2] if len(sys.argv) > 2 else os.path.join(os.path.dirname(src), "预览"))
    shutil.rmtree(os.path.join(out, "proj"), ignore_errors=True)
    os.makedirs(out, exist_ok=True)
    data = json.load(open(src, encoding="utf-8"))
    data.setdefault("follow_cue", False)
    data.setdefault("ask_cue", False)
    json.dump(data, open(os.path.join(out, "script.json"), "w"), ensure_ascii=False)
    mf = os.path.join(os.path.dirname(src), os.path.basename(str(data.get("motion") or "motion.js")))
    old = os.path.join(out, os.path.basename(mf))
    if os.path.exists(old):
        os.remove(old)
    if os.path.exists(mf):
        shutil.copy(mf, out)
    import gen_hf
    import tts
    tts.synth = fake_synth
    os.chdir(out)
    sys.argv = ["gen_hf.py", "script.json", "proj"]
    gen_hf.main()
    html = open("proj/index.html", encoding="utf-8").read()
    open("proj/index.html", "w", encoding="utf-8").write(html.replace("<head>", "<head><script>window.__mpreview = true;</script>", 1))  # 预览时间是估的，文字停留查得更严
    import check_layout
    must, warn = check_layout.check("proj")
    print("\n检查：" + ("没有问题" if not must + warn else ""))
    for x in must:
        print("  ✗ " + x)
    for x in warn:
        print("  · " + x)
    dur = float(re.search(r'data-composition-id="main"[^>]*data-duration="([\d.]+)"', open("proj/index.html", encoding="utf-8").read())[1])
    at = ",".join(f"{t:.1f}" for t in [0.0] + [x * 2.0 for x in range(1, int(dur // 2) + 1)])
    shutil.rmtree("proj/snapshots", ignore_errors=True)
    env = {**os.environ, "HYPERFRAMES_NO_TELEMETRY": "1", "DO_NOT_TRACK": "1"}
    r = subprocess.run([os.path.join(HERE, "node_modules", ".bin", "hyperframes"), "snapshot", "--at", at, "-o", "snapshots", "--no-end"], cwd="proj", env=env, capture_output=True, text=True)
    fs = sorted(glob.glob("proj/snapshots/frame-*.png"))
    if not fs:
        raise SystemExit("截图没成功：\n" + (r.stdout + r.stderr)[-800:])
    from PIL import Image
    W = Image.new("RGB", (8 * 246, ((len(fs) - 1) // 8 + 1) * 433), "white")
    for i, f in enumerate(fs):
        W.paste(Image.open(f).convert("RGB").resize((240, 427)), (i % 8 * 246, i // 8 * 433))
    W.save("预览.jpg", quality=85)
    print(f"预览（每 2 秒一格）：{os.path.join(out, '预览.jpg')}")
    sys.exit(2 if must else 0)


if __name__ == "__main__":
    main()
