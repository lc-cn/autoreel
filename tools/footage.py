"""自影 · 实拍素材：按关键词从 Pexels / Pixabay 取免版权视频，整理成 1080×1920 竖屏片段。

密钥从环境变量读取（不要写进仓库）：PIXABAY_API_KEY（推荐，免费申请）；PEXELS_API_KEY（Pexels 已停止发放新密钥，有旧密钥的可以继续用），有一个即可。
两家素材都可免费商用、无需署名（以各自许可为准）；我们仍在发布文案末尾注明「画面素材：Pexels / Pixabay」。

用法（被 gen_hf.py 调用）：
    fetch(query, seconds, out_path, cache_dir) -> {"path", "source", "author", "url"} 或 None（找不到 / 没有密钥）
    fetch(..., pick=看图挑好的那一段)          # 见 pick_footage.py；没挑过就取搜索结果靠前、够长的
"""
import hashlib
import json
import os
import re
import subprocess
import sys
import urllib.parse
import urllib.request

UA = {"User-Agent": "ziying-autoreel/1.0"}

# 平台会把这些画面判为「不适宜展示的内容·画面」，还会连带限流整个账号（2026-12 一期讲病死猪的稿子用了实拍画面后，
# 账号大部分作品被限为仅互关可见）。搜索词、素材标签或素材页面地址里出现这些词就不用这段素材，宁可退回文字画面。
# 按整词匹配，结尾带 \w* 的是词根（injur\w* 同时挡住 injured / injury）。
_SENSITIVE = [
    # 病死、受伤的动物，屠宰
    r"dead", r"death", r"dying", r"die[sd]?", r"sick\w*", r"ill", r"disease[sd]?", r"infect\w*", r"epidemic",
    r"plague", r"swine fever", r"bird flu", r"carcass\w*", r"roadkill", r"rott(?:ing|en)", r"decay\w*",
    r"slaughter\w*", r"butcher\w*", r"abattoir", r"kill\w*", r"hunt(?:ing|er|ers)?", r"poach\w*", r"cull\w*",
    r"euthan\w*", r"injur\w*", r"wound\w*", r"hurt", r"limp\w*", r"starv\w*", r"abuse[ds]?", r"cruel\w*",
    r"veterinar\w*", r"vet clinic",
    # 事故、灾害现场
    r"accidents?", r"car crash\w*", r"plane crash\w*", r"crash site", r"wreck\w*", r"collisions?", r"derail\w*",
    r"disasters?", r"earthquakes?", r"tsunamis?", r"landslides?", r"mudslides?", r"flood(?:ed|ing|s)?", r"wildfires?",
    r"house fire", r"burning (?:house|building|car)s?", r"explosions?", r"rubble", r"collaps\w*", r"ruins?", r"debris",
    r"aftermath", r"storm damage", r"tornado\w*", r"hurricanes?", r"rescu\w*", r"evacuat\w*", r"victims?",
    r"wars?", r"bomb\w*", r"guns?", r"weapons?", r"riots?", r"police tape", r"crime scene",
    # 血腥、尸体
    r"blood\w*", r"gore", r"corpses?", r"body bags?", r"cadavers?", r"skulls?", r"skeletons?", r"funerals?",
    r"coffins?", r"caskets?", r"graves?", r"graveyard", r"cemeter\w*", r"morgue", r"mourn\w*", r"vomit\w*", r"suicide",
    # 医疗创伤
    r"surgery", r"surgical", r"surgeons?", r"operating (?:room|theater|table)", r"emergency room", r"icu",
    r"ambulances?", r"patients?", r"hospital bed", r"injections?", r"syringes?", r"bandage\w*", r"scars?",
    r"stitches", r"fractur\w*", r"burn victim",
]
_SENSITIVE_RE = re.compile(r"\b(?:" + "|".join(_SENSITIVE) + r")\b", re.I)
_SENSITIVE_ZH = re.compile(r"病死|死猪|死亡|尸|血|受伤|伤口|事故|灾|地震|洪水|火灾|爆炸|屠宰|宰杀|手术|急救|救护|葬|墓")


def sensitive(text):
    """命中的敏感词，没有就返回 None。text 可以是搜索词、素材标签或素材页面地址。"""
    if not text:
        return None
    t = re.sub(r"[-_/,]+", " ", str(text))  # 页面地址里的 a-dead-fish-123 也要认出来
    m = _SENSITIVE_RE.search(t) or _SENSITIVE_ZH.search(t)
    return m.group(0) if m else None


def _get(url, headers=None, timeout=30):
    req = urllib.request.Request(url, headers={**UA, **(headers or {})})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read()


def _pexels(query, seconds):
    key = os.environ.get("PEXELS_API_KEY")
    if not key:
        return []
    q = urllib.parse.urlencode({"query": query, "orientation": "portrait", "size": "medium", "per_page": 15})
    data = json.loads(_get(f"https://api.pexels.com/videos/search?{q}", {"Authorization": key}))
    out = []
    for v in data.get("videos", []):
        files = [f for f in v.get("video_files", []) if f.get("height", 0) >= 1280 and f.get("width", 0) < f.get("height", 0)]
        files.sort(key=lambda f: abs(f.get("height", 0) - 1920))
        if files:
            out.append({"src": files[0]["link"], "dur": v.get("duration", 0), "source": "Pexels",
                        "author": (v.get("user") or {}).get("name", ""), "url": v.get("url", ""),
                        "desc": " ".join(str(t) for t in (v.get("tags") or [])), "thumb": v.get("image", "")})
    return out


def _pixabay(query, seconds):
    key = os.environ.get("PIXABAY_API_KEY")
    if not key:
        return []
    q = urllib.parse.urlencode({"key": key, "q": query, "per_page": 20, "safesearch": "true"})
    data = json.loads(_get(f"https://pixabay.com/api/videos/?{q}"))
    out = []
    for v in data.get("hits", []):
        vids = v.get("videos", {})
        f = next((vids[k] for k in ("large", "medium") if vids.get(k, {}).get("url") and vids[k].get("height", 0) >= 1080), None)
        if f:
            out.append({"src": f["url"], "dur": v.get("duration", 0), "source": "Pixabay", "author": v.get("user", ""),
                        "url": v.get("pageURL", ""), "desc": v.get("tags", ""), "portrait": f.get("height", 0) > f.get("width", 0),
                        "thumb": next((vids[k]["thumbnail"] for k in ("tiny", "small", "medium", "large") if vids.get(k, {}).get("thumbnail")), "")})
    out.sort(key=lambda x: not x.get("portrait"))  # 竖屏优先
    return out


def candidates(query, limit=12):
    """给人（或 AI）看图挑选用：两家素材库里和 query 相关的片段，去掉敏感画面和不到 3 秒的，按相关度排。"""
    if not query or sensitive(query):
        return []
    out = []
    for finder in (_pexels, _pixabay):
        try:
            out += finder(query, 3)
        except Exception as e:
            print(f"素材：{finder.__name__[1:]} 搜索「{query}」失败：{e}", file=sys.stderr)
    return [c for c in out if c["dur"] >= 3 and c.get("thumb") and not (sensitive(c.get("url")) or sensitive(c.get("desc")))][:limit]


def _normalize(src, seconds, out):
    """裁成 1080×1920、截取需要的长度、去掉原声；素材比镜头短就放慢补足（最多放慢到 0.6 倍）。"""
    dur = float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", src],
                               capture_output=True, text=True).stdout.strip() or 0)
    slow = 1.0 if dur >= seconds or dur <= 0 else max(0.6, dur / seconds)
    vf = f"setpts=PTS/{slow:.3f}," if slow < 1 else ""
    vf += "scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920,fps=30"
    subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-i", src, "-t", f"{seconds:.2f}", "-an", "-vf", vf,
                    "-c:v", "libx264", "-preset", "veryfast", "-crf", "24", "-pix_fmt", "yuv420p", "-g", "15", out], check=True)
    return out


def fetch(query, seconds, out_path, cache_dir, exclude=(), pick=None):
    """exclude：这一期已经用过的素材页面地址，同一段素材不在一期里出现两次。
    搜索词或素材本身涉及敏感画面（见 _SENSITIVE）时不取，返回 None，调用方会退回文字画面。"""
    if not query:
        return None
    hit = sensitive(query)
    if hit:
        print(f"素材：「{query}」含敏感词「{hit}」，不搜实拍", file=sys.stderr)
        return None
    fake = os.environ.get("AUTOREEL_FAKE_FOOTAGE")  # 仅用于测试：用本地视频代替网络素材
    if fake:
        _normalize(fake, seconds, out_path)
        return {"source": "本地测试素材", "author": "", "url": "", "path": out_path}
    os.makedirs(cache_dir, exist_ok=True)
    pick = pick if pick and pick.get("src") and not (sensitive(pick.get("url")) or sensitive(pick.get("desc"))) else None
    tag = hashlib.md5((f"{pick['url']}|{seconds:.1f}" if pick else f"{query}|{seconds:.1f}").encode()).hexdigest()[:12]
    cached = os.path.join(cache_dir, f"{tag}.mp4")
    meta_f = cached + ".json"
    if os.path.exists(cached) and os.path.exists(meta_f):
        info = json.load(open(meta_f))
        if info.get("url") not in exclude and not (sensitive(info.get("url")) or sensitive(info.get("desc"))):
            _copy(cached, out_path)
            return {**info, "path": out_path, "picked": bool(pick)}
    finders = ([lambda q, s: [pick]] if pick else []) + [_pexels, _pixabay]
    for finder in finders:
        try:
            cands = finder(query, seconds)
        except Exception as e:
            print(f"素材：{finder.__name__[1:]} 搜索「{query}」失败：{e}", file=sys.stderr)
            continue
        cands.sort(key=lambda c: c["dur"] < seconds)  # 够长的优先
        cands = [c for c in cands if c.get("url") not in exclude]
        bad = [c for c in cands if sensitive(c.get("url")) or sensitive(c.get("desc"))]
        if bad:
            why = sensitive(bad[0].get("url")) or sensitive(bad[0].get("desc"))
            print(f"素材：「{query}」跳过 {len(bad)} 段敏感画面（{why}）", file=sys.stderr)
            cands = [c for c in cands if c not in bad]
        for c in cands[:3]:
            raw = cached + ".raw"
            try:
                open(raw, "wb").write(_get(c["src"], timeout=120))
                _normalize(raw, seconds, cached)
                info = {k: c.get(k, "") for k in ("source", "author", "url", "desc")}
                json.dump(info, open(meta_f, "w"), ensure_ascii=False)
                _copy(cached, out_path)
                print(f"素材：「{query}」← {c['source']} · {c['author']}", file=sys.stderr)
                return {**info, "path": out_path, "picked": c is pick}
            except Exception as e:
                print(f"素材：下载或处理失败（{e}），换下一个", file=sys.stderr)
            finally:
                if os.path.exists(raw):
                    os.remove(raw)
    return None


def _copy(a, b):
    os.makedirs(os.path.dirname(b), exist_ok=True)
    with open(a, "rb") as f, open(b, "wb") as g:
        g.write(f.read())


def available():
    return bool(os.environ.get("PEXELS_API_KEY") or os.environ.get("PIXABAY_API_KEY") or os.environ.get("AUTOREEL_FAKE_FOOTAGE"))
