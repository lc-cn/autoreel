"""自影 · 内容清单 post.json（格式说明见 docs/内容包.md，JSON Schema 见 docs/post.schema.json）

每期 clip- 分支根目录放一个 post.json，写明这一期是什么类型、有哪些素材、建议怎么发。
素材字段名直接用 PostDeck 稿件的字段名（title、summary、body、shortBody、cover、images、video、tags、topics、keywords），
发布端读进去就是一份稿件。文字直接写在清单里，图片和视频写分支里的相对路径。

用法：
    python3 tools/manifest.py check post.json        # 校验一份清单，有问题退出码 2
在代码里：
    import manifest
    files = manifest.video_package(S, CONFIG, D, slot, meta, caption, out_dir)   # 视频期：写 post.json 和封面图片
    problems = manifest.validate(doc)
只用标准库，不依赖第三方包。
"""
import base64
import datetime
import json
import os
import re
import sys

SCHEMA = "autoreel.post/1"
KINDS = ("video", "article", "note", "text")
PUBLISHERS = ("autoreel-ext", "postdeck")
TEXT_FIELDS = ("title", "shortTitle", "summary", "body", "shortBody")
FILE_FIELDS = ("cover", "video")
LIST_FIELDS = ("tags", "topics", "keywords")
BJ = datetime.timezone(datetime.timedelta(hours=8))
TAG_RE = re.compile(r"^clip-(\d{4}-\d{2}-\d{2})-([a-z0-9_]+?)(?:-(\d{2})(\d{2}))?$")


def branch_name(channel, date, slot=None):
    """clip-<日期>-<频道>[-<时分>]，和 push_clip.sh 一致。"""
    return f"clip-{date}-{channel}" + (f"-{slot}" if slot else "")


def kind_of(S):
    """频道产什么：channel.json 的 kind，没写就是视频。"""
    k = (S or {}).get("kind") or "video"
    return k if k in KINDS else "video"


def publisher_of(S, kind=None):
    """这个频道归谁发：channel.json 的 publisher；没写时视频归旧扩展（现状），其他类型归 PostDeck（旧扩展发不了）。"""
    p = (S or {}).get("publisher")
    if p in PUBLISHERS:
        return p
    return "autoreel-ext" if (kind or kind_of(S)) == "video" else "postdeck"


def publish_time(S, date):
    """频道设置里的发布时间（北京时间 HH:MM）。和插件一致：填了 publish_alt 就按天轮换，单日用 publish_alt。"""
    sc = (S or {}).get("schedule") or {}
    at = sc.get("publish") or "00:00"
    if sc.get("publish_alt"):
        ordinal = (datetime.date.fromisoformat(date) - datetime.date(1970, 1, 1)).days
        if ordinal % 2 == 1:
            at = sc["publish_alt"]
    return at


# 自影插件认识的平台（extension/shared.js 的 ORDER）
EXT_PLATFORMS = ("douyin", "channels", "kuaishou")


def suggest_plan(S, config, date, slot=None, kind="video"):
    """按频道设置给一份建议排期：发往哪些账号、最早什么时候发。最终排期由上游（zhin 插件）定，这里只是建议。
    发往哪些账号和插件一致：publish_to 是列表就用它（视频频道空列表 = 插件哪也不发）；没写就是登记的全部账号（只算插件认识的平台）；
    一个账号都没登记时插件按平台发，target 写平台 id。
    非视频频道没写 publish_to 时不给目标（插件那些账号是视频平台的），由上游或 PostDeck 决定发到哪。"""
    S = S or {}
    sc = S.get("schedule") or {}
    accounts = [a.get("id") for a in (config or {}).get("accounts") or []
                if isinstance(a, dict) and a.get("id") and a.get("platform") in EXT_PLATFORMS]
    if isinstance(S.get("publish_to"), list):
        targets = [t for t in S["publish_to"] if isinstance(t, str) and t]
    elif kind != "video":
        targets = []
    else:
        targets = accounts or list(EXT_PLATFORMS)
    if sc.get("mode") == "live":  # 速递：收到就发（还受每天上限、间隔、夜间不发限制），时分只是参考
        hm = f"{slot[:2]}:{slot[2:]}" if slot else None
    else:
        hm = publish_time(S, date)
    not_before = f"{date}T{hm}:00+08:00" if hm else None
    return [{"target": t, "not_before": not_before} for t in targets]


def new_doc(kind, S, date, slot=None, values=None, config=None, **extra):
    """一份清单的骨架。values 里没给的字段写 null（列表写 []），表示这一期没有。"""
    vals = {k: None for k in TEXT_FIELDS + FILE_FIELDS}
    vals.update({"images": [], **{k: [] for k in LIST_FIELDS}})
    vals.update(values or {})
    doc = {
        "schema": SCHEMA,
        "id": branch_name(S["id"], date, slot),
        "kind": kind,
        "channel": {"id": S["id"], "name": S.get("name") or S["id"]},
        "date": date,
        "slot": f"{slot[:2]}:{slot[2:]}" if slot else None,
        "created_at": datetime.datetime.now(BJ).isoformat(timespec="seconds"),
        "revision": 1,
        "order_id": None,
        "values": vals,
        "declaration": ((config or {}).get("publish") or {}).get("declaration", "内容由AI生成"),
        "collection": S.get("collection") or S.get("name") or S["id"],
        "sources": [],
        "publish": {"publisher": publisher_of(S, kind), "plan": suggest_plan(S, config or {}, date, slot, kind), "plan_source": "channel"},
    }
    doc.update(extra)
    return doc


def files_of(doc):
    """清单里引用的所有文件路径（分支内相对路径）。"""
    v = doc.get("values") if isinstance(doc.get("values"), dict) else {}
    out = [v[k] for k in FILE_FIELDS if isinstance(v.get(k), str) and v.get(k)]
    out += [p for p in v.get("images") or [] if isinstance(p, str)] if isinstance(v.get("images"), list) else []
    out += [p for p in v["covers"].values() if isinstance(p, str)] if isinstance(v.get("covers"), dict) else []
    return list(dict.fromkeys(out))


def _safe_path(p):
    return isinstance(p, str) and bool(p) and not p.startswith("/") and ".." not in p.split("/") and "\\" not in p


def validate(doc, base_dir=None):
    """返回问题列表（空 = 通过）。给了 base_dir 就顺便检查引用的文件在不在。"""
    errs = []
    if not isinstance(doc, dict):
        return ["清单不是 JSON 对象"]
    if doc.get("schema") != SCHEMA:
        errs.append(f"schema 要是 {SCHEMA}")
    if doc.get("kind") not in KINDS:
        errs.append(f"kind 要是 {' / '.join(KINDS)} 之一")
    m = TAG_RE.match(doc["id"]) if isinstance(doc.get("id"), str) else None
    if not m:
        errs.append("id 要是分支名 clip-<日期>-<频道>[-<时分>]")
    ch = doc.get("channel")
    if not (isinstance(ch, dict) and isinstance(ch.get("id"), str) and re.match(r"^[a-z0-9_]+$", ch["id"])):
        errs.append("channel.id 必填，只能是小写字母、数字、下划线")
    elif m and m[2] != ch["id"]:
        errs.append("channel.id 和分支名里的频道不一致")
    if not re.match(r"^\d{4}-\d{2}-\d{2}$", str(doc.get("date") or "")):
        errs.append("date 要是 YYYY-MM-DD")
    elif m and m[1] != doc["date"]:
        errs.append("date 和分支名里的日期不一致")
    sl = doc.get("slot")
    if sl is not None and not (isinstance(sl, str) and re.match(r"^\d{2}:\d{2}$", sl)):
        errs.append("slot 要是 HH:MM 或 null")
    elif m and (f"{m[3]}:{m[4]}" if m[3] else None) != sl:
        errs.append("slot 和分支名里的时分不一致")
    rev = doc.get("revision", 1)
    if not (isinstance(rev, int) and not isinstance(rev, bool) and rev >= 1):
        errs.append("revision 要是从 1 开始的整数")
    if doc.get("order_id") is not None and not (isinstance(doc["order_id"], str) and doc["order_id"]):
        errs.append("order_id 要是生产单 id 或 null")
    v = doc.get("values")
    if not isinstance(v, dict):
        errs.append("values 必填")
        v = {}
    if not (isinstance(v.get("title"), str) and v["title"].strip()):
        errs.append("values.title 必填")
    for k in TEXT_FIELDS:
        if v.get(k) is not None and not isinstance(v.get(k), str):
            errs.append(f"values.{k} 要是文字或 null")
    for k in FILE_FIELDS:
        if v.get(k) is not None and not _safe_path(v.get(k)):
            errs.append(f"values.{k} 要是分支里的相对路径或 null")
    for k in LIST_FIELDS + ("images",):
        if not isinstance(v.get(k, []), list) or not all(isinstance(x, str) for x in v.get(k, [])):
            errs.append(f"values.{k} 要是文字数组")
    for p in v.get("images") if isinstance(v.get("images"), list) else []:
        if not _safe_path(p):
            errs.append(f"values.images 里的 {p} 不是分支里的相对路径")
    if v.get("covers") is not None and not (isinstance(v["covers"], dict) and all(_safe_path(p) for p in v["covers"].values())):
        errs.append("values.covers 要是 {比例: 相对路径}")
    kind = doc.get("kind")
    txt = lambda k: v.get(k) if isinstance(v.get(k), str) else ""  # noqa: E731
    if kind == "video" and not v.get("video"):
        errs.append("视频期要有 values.video")
    if kind == "article" and not txt("body").strip():
        errs.append("长文要有 values.body")
    if kind == "note" and not v.get("images"):
        errs.append("图文要有 values.images")
    if kind == "text" and not txt("shortBody").strip():
        errs.append("短文案要有 values.shortBody")
    pub = doc.get("publish")
    if not isinstance(pub, dict) or pub.get("publisher") not in PUBLISHERS:
        errs.append(f"publish.publisher 要是 {' / '.join(PUBLISHERS)} 之一")
    else:
        if not isinstance(pub.get("plan", []), list):
            errs.append("publish.plan 要是数组")
        for i, step in enumerate(pub.get("plan") if isinstance(pub.get("plan"), list) else []):
            if not (isinstance(step, dict) and isinstance(step.get("target"), str) and step["target"]):
                errs.append(f"publish.plan[{i}].target 必填")
            nb = step.get("not_before") if isinstance(step, dict) else None
            if nb is not None:
                try:
                    ok = datetime.datetime.fromisoformat(nb).tzinfo is not None
                except (TypeError, ValueError):
                    ok = False
                if not ok:
                    errs.append(f"publish.plan[{i}].not_before 要是带时区的 ISO 时间或 null")
    if base_dir and not errs:
        for p in files_of(doc):
            if _safe_path(p) and not os.path.isfile(os.path.join(base_dir, p)):
                errs.append(f"引用的文件不存在：{p}")
    return errs


def write(doc, out_dir):
    errs = validate(doc, out_dir)
    if errs:
        raise ValueError("清单没通过校验：" + "；".join(errs))
    path = os.path.join(out_dir, "post.json")
    with open(path, "w", encoding="utf-8") as f:
        json.dump(doc, f, ensure_ascii=False, indent=1)
    return path


def video_package(S, config, date, slot, meta, caption, out_dir):
    """视频期：把发布信息里 base64 的封面解成图片文件，写 post.json。返回 out_dir 里要一起推送的文件名列表。
    video.mp4、meta.json、caption.txt 仍由 push_clip.sh 原样推送，这里不重复放。"""
    os.makedirs(out_dir, exist_ok=True)
    covers = {}
    for key, ratio, name in (("portrait", "3:4", "cover-3x4.jpg"), ("landscape", "4:3", "cover-4x3.jpg")):
        b64 = (meta.get("covers") or {}).get(key)
        if b64:
            with open(os.path.join(out_dir, name), "wb") as f:
                f.write(base64.b64decode(b64))
            covers[ratio] = name
    values = {
        "title": meta.get("title") or "",
        "shortBody": caption,
        "video": "video.mp4",
        "cover": covers.get("3:4"),
        "covers": covers or None,
        "tags": [t for t in meta.get("tags") or [] if isinstance(t, str)],
    }
    doc = new_doc("video", S, date, slot, values, config, format=meta.get("format"))
    if meta.get("declaration"):
        doc["declaration"] = meta["declaration"]
    if meta.get("collection"):
        doc["collection"] = meta["collection"]
    errs = validate(doc)
    if errs:
        raise ValueError("清单没通过校验：" + "；".join(errs))
    with open(os.path.join(out_dir, "post.json"), "w", encoding="utf-8") as f:
        json.dump(doc, f, ensure_ascii=False, indent=1)
    return ["post.json"] + list(covers.values())


def main(argv):
    if len(argv) == 2 and argv[0] == "check":
        doc = json.load(open(argv[1], encoding="utf-8"))
        errs = validate(doc, os.path.dirname(os.path.abspath(argv[1])))
        for e in errs:
            print("✗ " + e)
        if not errs:
            print(f"✓ {doc.get('id')}（{doc.get('kind')}）清单没问题")
        return 2 if errs else 0
    print(__doc__)
    return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
