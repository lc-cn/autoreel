"""自影 · 成片自审：把整条片子拼成带时间的缩略图，再量主画面有多少时间停着不动。

    python3 tools/review_video.py <out.mp4> <输出目录>     # make.py 渲染后自动调用
    review(video, out_dir) -> {"sheets": [图片], "still_share": 停着的比例, "still_longest": 最长几秒, "still": [(开始, 结束)]}

缩略图每 2 秒一格，拿它从头到尾过一遍节奏：有没有空画面、连着几格一样、画面和字幕说的不是一回事。
"""
import glob
import os
import re
import subprocess
import sys

STEP, COLS, ROWS = 2.0, 8, 3
MAIN = "crop=iw*0.80:ih*0.56:iw*0.04:ih*0.17"  # 主画面：去掉顶栏、右侧按钮栏和字幕


def still(video, at_least=3.0):
    r = subprocess.run(["ffmpeg", "-hide_banner", "-i", video, "-an", "-vf", f"fps=10,{MAIN},scale=270:-2,freezedetect=n=0.002:d={at_least}", "-f", "null", "-"],
                       capture_output=True, text=True)
    t = r.stderr
    m = re.search(r"Duration: (\d+):(\d+):([\d.]+)", t)
    dur = int(m[1]) * 3600 + int(m[2]) * 60 + float(m[3]) if m else 0
    a = [float(x) for x in re.findall(r"freeze_start: ([\d.]+)", t)]
    b = [float(x) for x in re.findall(r"freeze_end: ([\d.]+)", t)]
    return dur, [(x, b[i] if i < len(b) else dur) for i, x in enumerate(a)]


def sheets(video, out_dir):
    from PIL import Image, ImageDraw, ImageFont
    os.makedirs(out_dir, exist_ok=True)
    for f in glob.glob(os.path.join(out_dir, "_s*.jpg")) + glob.glob(os.path.join(out_dir, "审片-*.jpg")):
        os.remove(f)
    subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-i", video, "-vf", f"select='isnan(prev_selected_t)+gte(t-prev_selected_t,{STEP - 0.01})',scale=240:-2", "-vsync", "vfr", "-q:v", "2", os.path.join(out_dir, "_s%03d.jpg")], check=True)
    fs = sorted(glob.glob(os.path.join(out_dir, "_s*.jpg")))
    font = ImageFont.truetype("/usr/share/fonts/truetype/wqy/wqy-zenhei.ttc", 26)
    out = []
    for p in range(0, len(fs), COLS * ROWS):
        part = [Image.open(f).convert("RGB") for f in fs[p:p + COLS * ROWS]]
        w, h = part[0].size
        W = Image.new("RGB", (COLS * (w + 6), ((len(part) - 1) // COLS + 1) * (h + 38)), "white")
        d = ImageDraw.Draw(W)
        for i, im in enumerate(part):
            x, y = i % COLS * (w + 6), i // COLS * (h + 38)
            W.paste(im, (x, y + 32))
            d.text((x + 4, y + 2), f"{(p + i) * STEP:.0f} 秒", font=font, fill="black")
        f = os.path.join(out_dir, f"审片-{len(out) + 1}.jpg")
        W.save(f, quality=85)
        out.append(f)
    for f in fs:
        os.remove(f)
    return out


def review(video, out_dir):
    dur, st = still(video)
    return {"sheets": sheets(video, out_dir), "still": [(round(a, 1), round(b, 1)) for a, b in st],
            "still_share": round(sum(b - a for a, b in st) / dur, 2) if dur else 0, "still_longest": round(max([b - a for a, b in st] or [0]), 1)}


if __name__ == "__main__":
    if len(sys.argv) != 3:
        raise SystemExit(__doc__)
    r = review(sys.argv[1], sys.argv[2])
    print(f"主画面停住 3 秒以上的时间占 {r['still_share']:.0%}，最长 {r['still_longest']} 秒：{r['still']}")
    print("\n".join(r["sheets"]))
