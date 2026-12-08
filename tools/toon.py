"""自影 · 卡通镜头：用代码画扁平卡通角色、场景和道具，按稿子里写的动作动起来，渲染成一段竖屏视频。

不调用任何图片 / 视频生成服务，没有费用；同一个角色（同一份外观设定）每次画出来都一样。

稿子（script.json）里的写法：
  顶层 "cast"：这一期出场的角色外观，名字随便起，分镜里用名字引用
    "cast": {"张僧繇": {"hair": "bun", "beard": "short", "cloth": "#3f6fb5", "age": "adult"},
             "小和尚": {"hair": "bald", "cloth": "#d08a2c", "age": "kid"}}
    外观可选项（都可以不写，没写的按名字自动挑一套固定的）：
      hair   bun 古代发髻 / short 短发 / long 长发 / twin 双丫髻（小孩）/ bald 光头 / cap 官帽 / crown 王冠 / ponytail 马尾
      age    kid 小孩 / adult 大人 / old 老人（白头发，微微驼背）
      dress  robe 古装长袍（默认）/ modern 现代衣服
      beard  none / short / long；hair_color、skin、cloth（衣服主色）、cloth2（腰带和镶边）写颜色
  分镜 "shot"：
    {"type": "toon", "bg": "temple", "time": "day",
     "actors": [{"who": "张僧繇", "at": "left", "to": "center", "do": ["walk", "paint"], "say": "点上眼睛"},
                {"who": "小和尚", "at": "right", "face": "left", "do": ["surprised"]}],
     "props": [{"what": "dragon", "at": "center", "do": "fly"}],
     "camera": "push"}
  开场也可以用卡通：顶层写 "hook_toon": {同上，不用写 type}。

  bg       场景：courtyard 古代庭院 / temple 寺庙白墙 / mountain 山水 / river 河边 / field 田野 / palace 宫殿 /
           study 古代书房 / street 古代街市 / city 现代街道 / classroom 教室 / home 现代客厅 / sky 天空
  time     day（默认）/ dusk 黄昏 / night 夜晚
  at / to  位置：left / center / right，或 0–1 之间的数（从左到右）；写了 to 就会走过去
  face     朝向 left / right（默认朝向画面中间）
  do       动作，按顺序平均分配时间：idle 站着 / talk 说话 / walk 走 / run 跑 / point 指 / wave 招手 / surprised 吃惊 /
           happy 高兴跳起 / think 思考 / nod 点头 / shake 摇头 / paint 画画（手里有毛笔）/ write 写字 / read 看书 /
           bow 作揖鞠躬 / sad 难过 / angry 生气 / sleep 睡着 / carry 搬东西 / fight 挥剑
  say      头顶的对话气泡，不超过 10 个字
  props    道具：dragon 画上的龙 / tree 树 / stump 树桩 / rabbit 兔子 / rock 石头 / mountain 大山 / well 井 / frog 青蛙 /
           book 书 / scroll 卷轴 / sword 剑 / bowl 碗 / lantern 灯笼 / boat 小船 / horse 马 / bird 鸟 / sun 太阳 / moon 月亮 /
           cloud 云 / table 桌子 / drum 鼓 / basket 筐 / fish 鱼 / flower 花 / snake 蛇 / tiger 老虎 / fox 狐狸 / ox 牛 / sheep 羊 / fence 篱笆
           道具动作 do：appear 出现 / fly 飞走 / fall 掉下 / shake 抖动 / grow 变大 / glow 发光 / run 跑过 / hop 跳
           道具还可以写 when（0–1，动作在这一段的什么时候开始，例如 0.7 = 后段）、size（大小倍数）、face: "left"
  camera   push 缓慢推近（默认）/ pan 横移 / shake 晃动 / still 不动

用法（被 scenes.Ctx 调用）：clip(spec, cast, seconds, out_mp4, cache_dir, shape="full"|"card") -> 视频路径或 None
自己预览：python3 tools/toon.py demo [输出目录]     # 出一张总览图和一段样片
"""
import hashlib
import html
import json
import os
import re
import shutil
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
E = html.escape
T = lambda x: f"{x:.3f}"
W, H = 1080, 1920
GROUND = 1450           # 地面线（全屏时角色脚下）
OUT = "#2a1a14"         # 描边颜色
SW = 6                  # 描边粗细
CARD_VIEW = (690, 788)  # 卡片模式（柔光卡片里的 850×620 圆角框）只取 y=690 起 788 高的一段，正好装下人物和脚下的地面

BGS = ("courtyard", "temple", "mountain", "river", "field", "palace", "study", "street", "city", "classroom", "home", "sky")
ACTIONS = ("idle", "talk", "walk", "run", "point", "wave", "surprised", "happy", "think", "nod", "shake", "paint", "write",
           "read", "bow", "sad", "angry", "sleep", "carry", "fight")
PROPS = ("dragon", "tree", "stump", "rabbit", "rock", "mountain", "well", "frog", "book", "scroll", "sword", "bowl", "lantern",
         "boat", "horse", "bird", "sun", "moon", "cloud", "table", "drum", "basket", "fish", "flower", "snake", "tiger", "fox",
         "ox", "sheep", "fence")
PROP_DO = ("appear", "fly", "fall", "shake", "grow", "glow", "run", "hop")

SKINS = ["#f6d3b3", "#f1c6a0", "#eab68e", "#f8dcc4"]
CLOTHS = ["#3f6fb5", "#b8452f", "#2f8f6b", "#7a4fa3", "#c9892b", "#4a5a78", "#a33b5c", "#2c7a8c"]
HAIRS = ["#2b211d", "#3a2a20", "#1f1a1a"]


# ───────── 外观 ─────────
def look(name, spec=None):
    """把稿子里的外观设定补全成一套固定外观：没写的项按名字的哈希挑，保证同名角色每次一样。"""
    spec = dict(spec or {})
    h = int(hashlib.md5(str(name).encode()).hexdigest(), 16)
    age = spec.get("age") if spec.get("age") in ("kid", "adult", "old") else "adult"
    hair = spec.get("hair") if spec.get("hair") in ("bun", "short", "long", "twin", "bald", "cap", "crown", "ponytail") else \
        ("twin" if age == "kid" else "bun")
    return {
        "age": age, "hair": hair,
        "dress": spec.get("dress") if spec.get("dress") in ("robe", "modern") else "robe",
        "beard": spec.get("beard") if spec.get("beard") in ("none", "short", "long") else ("long" if age == "old" else "none"),
        "skin": _color(spec.get("skin")) or SKINS[h % len(SKINS)],
        "hair_color": _color(spec.get("hair_color")) or ("#e8e4dc" if age == "old" else HAIRS[(h >> 4) % len(HAIRS)]),
        "cloth": _color(spec.get("cloth")) or CLOTHS[(h >> 8) % len(CLOTHS)],
        "cloth2": _color(spec.get("cloth2")) or "#f1e3c2",
    }


def _color(c):
    return c if isinstance(c, str) and re.fullmatch(r"#[0-9a-fA-F]{3,8}", c) else None


def _shade(c, k=0.78):
    c = c.lstrip("#")
    if len(c) == 3:
        c = "".join(x * 2 for x in c)
    r, g, b = (int(c[i:i + 2], 16) for i in (0, 2, 4))
    return "#%02x%02x%02x" % tuple(max(0, min(255, int(v * k))) for v in (r, g, b))


# ───────── 角色（脚底中点为原点，朝右，身高约 560） ─────────
def character(cid, L):
    """返回角色的 SVG。各关节都是单独的 <g>，原点就在关节处，GSAP 绕 svgOrigin "0 0" 旋转。"""
    kid, old = L["age"] == "kid", L["age"] == "old"
    s = 0.78 if kid else 1.0
    skin, cl, cl2, hc = L["skin"], L["cloth"], L["cloth2"], L["hair_color"]
    dk = _shade(cl)
    robe = L["dress"] == "robe"
    st = f'stroke="{OUT}" stroke-width="{SW}" stroke-linejoin="round" stroke-linecap="round"'
    pants = dk if robe else "#3b4a6b"
    shoe = "#2a1a14"

    def leg(side):
        x = -28 if side == "L" else 28
        return (f'<g transform="translate({x},-175)"><g id="{cid}-leg{side}">'
                f'<rect x="-19" y="0" width="38" height="165" rx="16" fill="{pants}" {st}/>'
                f'<ellipse cx="10" cy="166" rx="32" ry="15" fill="{shoe}" {st}/></g></g>')

    def arm(side):
        x = -70 if side == "L" else 70
        sleeve = cl if side == "R" else dk
        cuff = (f'<rect x="-24" y="70" width="48" height="26" rx="12" fill="{cl2}" {st}/>' if robe else "")
        return (f'<g transform="translate({x},-340)"><g id="{cid}-arm{side}">'
                f'<rect x="-20" y="-6" width="40" height="104" rx="20" fill="{sleeve}" {st}/>{cuff}'
                f'<g transform="translate(0,92)"><g id="{cid}-fore{side}">'
                f'<rect x="-17" y="-6" width="34" height="80" rx="17" fill="{sleeve}" {st}/>'
                f'<circle cx="0" cy="84" r="21" fill="{skin}" {st}/>'
                f'<g id="{cid}-hand{side}" transform="translate(0,84)"></g>'
                f'</g></g></g></g>')

    if robe:
        torso = (f'<path d="M -72 -362 Q 0 -380 72 -362 L 100 -128 Q 0 -112 -100 -128 Z" fill="{cl}" {st}/>'
                 f'<path d="M -30 -366 L 0 -300 L 30 -366" fill="none" stroke="{cl2}" stroke-width="14" stroke-linecap="round"/>'
                 f'<path d="M -30 -366 L 0 -300 L 30 -366" fill="none" stroke="{OUT}" stroke-width="3"/>'
                 f'<rect x="-80" y="-262" width="160" height="26" rx="8" fill="{cl2}" {st}/>')
    else:
        torso = (f'<path d="M -70 -362 Q 0 -376 70 -362 L 74 -176 Q 0 -166 -74 -176 Z" fill="{cl}" {st}/>'
                 f'<path d="M -26 -366 Q 0 -340 26 -366" fill="none" stroke="{OUT}" stroke-width="4"/>')

    # 头：以脖子 (0,-360) 为原点，脸中心 (0,-118)
    face = (f'<circle cx="0" cy="-118" r="112" fill="{skin}" {st}/>'
            f'<circle cx="62" cy="-84" r="17" fill="#f29a8a" opacity="0.55"/><circle cx="-46" cy="-84" r="17" fill="#f29a8a" opacity="0.55"/>')
    eyes = (f'<g id="{cid}-eyes"><ellipse cx="44" cy="-124" rx="11" ry="16" fill="{OUT}"/><ellipse cx="-22" cy="-124" rx="11" ry="16" fill="{OUT}"/>'
            f'<circle cx="47" cy="-130" r="4" fill="#fff"/><circle cx="-19" cy="-130" r="4" fill="#fff"/></g>')
    brows = (f'<g id="{cid}-brows"><path d="M 28 -156 Q 44 -164 60 -156" fill="none" stroke="{OUT}" stroke-width="6" stroke-linecap="round"/>'
             f'<path d="M -38 -156 Q -22 -164 -6 -156" fill="none" stroke="{OUT}" stroke-width="6" stroke-linecap="round"/></g>')
    mouth = (f'<path id="{cid}-mc" d="M 0 -78 Q 14 -66 28 -78" fill="none" stroke="{OUT}" stroke-width="6" stroke-linecap="round"/>'
             f'<ellipse id="{cid}-mo" cx="14" cy="-74" rx="15" ry="13" fill="#8c2f2f" stroke="{OUT}" stroke-width="4" opacity="0"/>')
    back_hair, top_hair = "", ""
    hs = f'fill="{hc}" {st}'
    cap_path = f'M -112 -112 Q -118 -236 0 -238 Q 118 -236 112 -112 Q 96 -170 40 -178 Q -60 -186 -112 -112 Z'
    if L["hair"] == "bun":
        top_hair = (f'<path d="{cap_path}" {hs}/><circle cx="-6" cy="-252" r="34" {hs}/>'
                    f'<rect x="-50" y="-258" width="90" height="10" rx="5" fill="#d9b44a" stroke="{OUT}" stroke-width="3"/>')
    elif L["hair"] == "short":
        top_hair = f'<path d="M -114 -108 Q -122 -240 0 -240 Q 122 -240 114 -108 Q 100 -168 60 -170 Q 10 -200 -40 -176 Q -96 -170 -114 -108 Z" {hs}/>'
    elif L["hair"] == "long":
        back_hair = f'<path d="M -110 -150 Q -150 40 -60 60 L 70 60 Q 150 40 110 -150 Z" {hs}/>'
        top_hair = f'<path d="{cap_path}" {hs}/><circle cx="-80" cy="-210" r="26" {hs}/>'
    elif L["hair"] == "ponytail":
        back_hair = f'<path d="M -96 -200 Q -190 -150 -150 -40 Q -130 -120 -90 -150 Z" {hs}/>'
        top_hair = f'<path d="{cap_path}" {hs}/>'
    elif L["hair"] == "twin":
        top_hair = (f'<path d="{cap_path}" {hs}/><circle cx="-72" cy="-226" r="32" {hs}/><circle cx="72" cy="-226" r="32" {hs}/>'
                    f'<path d="M -98 -214 L -60 -200 M 98 -214 L 60 -200" stroke="#d94f4f" stroke-width="8"/>')
    elif L["hair"] == "bald":
        top_hair = (f'<path d="M -60 -206 Q -20 -228 20 -222" fill="none" stroke="#fff" stroke-width="10" stroke-linecap="round" opacity="0.6"/>'
                    f'<g fill="{OUT}"><circle cx="-14" cy="-196" r="4"/><circle cx="8" cy="-200" r="4"/><circle cx="30" cy="-196" r="4"/></g>')
    elif L["hair"] == "cap":
        top_hair = (f'<path d="{cap_path}" {hs}/><path d="M -92 -186 Q -96 -270 0 -272 Q 96 -270 92 -186 Z" fill="#1d1d24" {st}/>'
                    f'<rect x="-178" y="-212" width="70" height="20" rx="8" fill="#1d1d24" {st}/><rect x="108" y="-212" width="70" height="20" rx="8" fill="#1d1d24" {st}/>')
    elif L["hair"] == "crown":
        top_hair = (f'<path d="{cap_path}" {hs}/><path d="M -70 -200 L -70 -270 L -36 -238 L 0 -286 L 36 -238 L 70 -270 L 70 -200 Z" fill="#f2c230" {st}/>'
                    f'<circle cx="0" cy="-226" r="10" fill="#d93b3b" stroke="{OUT}" stroke-width="3"/>')
    beard = ""
    if L["beard"] == "short":
        beard = f'<path d="M -2 -50 Q 14 -6 30 -50 Q 14 -40 -2 -50 Z" fill="{hc}" {st}/>'
    elif L["beard"] == "long":
        beard = (f'<path d="M -34 -50 Q -30 10 14 70 Q 58 10 62 -50 Q 40 -26 14 -26 Q -12 -26 -34 -50 Z" fill="{hc}" {st}/>'
                 f'<path d="M -14 -92 Q 14 -100 42 -92" fill="none" stroke="{hc}" stroke-width="12" stroke-linecap="round"/>')
    head = (f'<g transform="translate(0,-360)"><g id="{cid}-head">{back_hair}{face}{eyes}{brows}{mouth}{beard}{top_hair}'
            f'<g id="{cid}-fx"></g></g></g>')
    lean = ' transform="rotate(6)"' if old else ""
    upper = (f'<g transform="translate(0,-175)"><g id="{cid}-upper"{lean}><g transform="translate(0,175)">'
             f'{arm("L")}{torso}{head}{arm("R")}</g></g></g>')
    return (f'<g id="{cid}-scale" transform="scale({s})"><g id="{cid}-body">'
            f'<ellipse cx="0" cy="6" rx="110" ry="16" fill="#000" opacity="0.16"/>'
            f'{leg("L")}{leg("R")}{upper}</g></g>')


# ───────── 手持物 ─────────
HELD = {
    "brush": f'<g transform="rotate(-30)"><rect x="-5" y="-70" width="10" height="90" rx="4" fill="#8a5a2b" stroke="{OUT}" stroke-width="3"/>'
             f'<path d="M -8 18 Q 0 50 8 18 Z" fill="{OUT}"/></g>',
    "book": f'<rect x="-40" y="-10" width="80" height="56" rx="6" fill="#3f6fb5" stroke="{OUT}" stroke-width="4"/>'
            f'<line x1="0" y1="-10" x2="0" y2="46" stroke="{OUT}" stroke-width="3"/>',
    "sword": f'<g transform="rotate(-80)"><rect x="-6" y="-150" width="12" height="150" fill="#d8dde3" stroke="{OUT}" stroke-width="3"/>'
             f'<rect x="-22" y="-6" width="44" height="12" rx="4" fill="#c9a23a" stroke="{OUT}" stroke-width="3"/>'
             f'<rect x="-6" y="6" width="12" height="34" rx="4" fill="#6b3b20" stroke="{OUT}" stroke-width="3"/></g>',
    "basket": f'<path d="M -50 -10 L 50 -10 L 38 50 L -38 50 Z" fill="#c69a5b" stroke="{OUT}" stroke-width="4"/>'
              f'<path d="M -44 10 L 44 10 M -40 30 L 40 30" stroke="{OUT}" stroke-width="3"/>',
}


# ───────── 道具（底部中点为原点） ─────────
def prop(kind, pid):
    st = f'stroke="{OUT}" stroke-width="{SW}" stroke-linejoin="round" stroke-linecap="round"'
    P = {
        "dragon": f'<path d="M -250 -170 Q -170 -380 -50 -250 Q 50 -140 150 -290 Q 190 -350 235 -335" fill="none" stroke="{OUT}" stroke-width="64" stroke-linecap="round"/>'
                  f'<path d="M -250 -170 Q -170 -380 -50 -250 Q 50 -140 150 -290 Q 190 -350 235 -335" fill="none" stroke="#2f8f5b" stroke-width="52" stroke-linecap="round"/>'
                  f'<path d="M -250 -170 Q -170 -380 -50 -250 Q 50 -140 150 -290 Q 190 -350 235 -335" fill="none" stroke="#f2c230" stroke-width="14" stroke-dasharray="2 22" stroke-linecap="round" transform="translate(0,14)"/>'
                  f'<path d="M -200 -300 l 10 -40 l 18 34 M -120 -330 l 12 -42 l 16 38 M 0 -200 l 14 -40 l 14 36 M 100 -250 l 16 -40 l 10 38" fill="#e0412f" {st}/>'
                  f'<path d="M -150 -250 l -20 70 l -30 10 M -150 -250 l 0 0 M 60 -200 l 10 70 l -24 16" fill="none" stroke="{OUT}" stroke-width="16" stroke-linecap="round"/>'
                  f'<path d="M -150 -250 l -20 70 l -30 10 M 60 -200 l 10 70 l -24 16" fill="none" stroke="#2f8f5b" stroke-width="8" stroke-linecap="round"/>'
                  f'<path d="M 220 -380 Q 250 -420 300 -400 L 340 -360 Q 350 -320 300 -300 L 230 -300 Z" fill="#2f8f5b" {st}/>'
                  f'<path d="M 250 -392 L 236 -450 M 280 -398 L 290 -456" {st}/><path d="M 340 -340 Q 380 -360 400 -330 M 336 -320 Q 380 -300 392 -270" fill="none" stroke="#f2c230" stroke-width="5"/>'
                  f'<circle cx="290" cy="-360" r="16" fill="#fff" stroke="{OUT}" stroke-width="4"/>'
                  f'<circle id="{pid}-eye" cx="294" cy="-360" r="9" fill="{OUT}" opacity="0"/>',
        "tree": f'<rect x="-26" y="-260" width="52" height="260" rx="10" fill="#8a5a2b" {st}/>'
                f'<circle cx="0" cy="-330" r="120" fill="#4f9d5a" {st}/><circle cx="-90" cy="-260" r="80" fill="#5bab66" {st}/><circle cx="90" cy="-270" r="84" fill="#5bab66" {st}/>',
        "stump": f'<path d="M -70 0 L -56 -90 L 56 -90 L 70 0 Z" fill="#8a5a2b" {st}/><ellipse cx="0" cy="-90" rx="56" ry="18" fill="#d9b48a" {st}/>'
                 f'<ellipse cx="0" cy="-90" rx="26" ry="8" fill="none" stroke="#a87a4b" stroke-width="4"/>',
        "rabbit": f'<ellipse cx="0" cy="-50" rx="60" ry="44" fill="#fafafa" {st}/><circle cx="50" cy="-96" r="34" fill="#fafafa" {st}/>'
                  f'<ellipse cx="40" cy="-160" rx="12" ry="40" fill="#fafafa" {st}/><ellipse cx="62" cy="-156" rx="12" ry="40" fill="#fafafa" {st}/>'
                  f'<circle cx="62" cy="-100" r="6" fill="{OUT}"/><circle cx="-60" cy="-56" r="14" fill="#fff" {st}/>',
        "rock": f'<path d="M -110 0 Q -120 -90 -40 -110 Q 40 -140 100 -70 Q 130 -20 110 0 Z" fill="#9a9a9a" {st}/>',
        "mountain": f'<path d="M -420 0 L -120 -560 L 0 -420 L 120 -620 L 440 0 Z" fill="#7d8f6a" {st}/>'
                    f'<path d="M 60 -500 L 120 -620 L 180 -500 L 140 -520 L 120 -490 L 100 -520 Z" fill="#fff" stroke="{OUT}" stroke-width="4"/>',
        "well": f'<rect x="-100" y="-130" width="200" height="130" rx="10" fill="#a9a9a9" {st}/><path d="M -100 -90 L 100 -90 M -100 -50 L 100 -50 M -40 -130 L -40 -90 M 40 -90 L 40 -50 M -20 -50 L -20 0" stroke="{OUT}" stroke-width="3"/>'
                f'<rect x="-120" y="-150" width="240" height="26" rx="10" fill="#8f8f8f" {st}/>',
        "frog": f'<ellipse cx="0" cy="-40" rx="62" ry="40" fill="#5bbf55" {st}/><circle cx="-30" cy="-82" r="22" fill="#5bbf55" {st}/><circle cx="30" cy="-82" r="22" fill="#5bbf55" {st}/>'
                f'<circle cx="-30" cy="-84" r="9" fill="{OUT}"/><circle cx="30" cy="-84" r="9" fill="{OUT}"/><path d="M -24 -40 Q 0 -24 24 -40" fill="none" stroke="{OUT}" stroke-width="5"/>',
        "book": f'<path d="M -90 0 L -90 -70 Q -45 -90 0 -70 Q 45 -90 90 -70 L 90 0 Q 45 -20 0 0 Q -45 -20 -90 0 Z" fill="#fff6e0" {st}/><line x1="0" y1="-70" x2="0" y2="0" stroke="{OUT}" stroke-width="4"/>',
        "scroll": f'<rect x="-90" y="-300" width="180" height="280" fill="#f7ecd2" {st}/><rect x="-110" y="-316" width="220" height="22" rx="10" fill="#8a5a2b" {st}/>'
                  f'<rect x="-110" y="-30" width="220" height="22" rx="10" fill="#8a5a2b" {st}/><path d="M -40 -250 L -40 -80 M 0 -250 L 0 -110 M 40 -250 L 40 -140" stroke="{OUT}" stroke-width="6" opacity="0.6"/>',
        "sword": f'<g transform="rotate(-20)"><rect x="-8" y="-220" width="16" height="190" fill="#d8dde3" {st}/><rect x="-36" y="-34" width="72" height="16" rx="6" fill="#c9a23a" {st}/><rect x="-8" y="-18" width="16" height="40" rx="5" fill="#6b3b20" {st}/></g>',
        "bowl": f'<path d="M -70 -60 L 70 -60 Q 64 0 0 0 Q -64 0 -70 -60 Z" fill="#e8f0f7" {st}/><path d="M -46 -40 L 46 -40" stroke="#3f6fb5" stroke-width="6"/>',
        "lantern": f'<line x1="0" y1="-360" x2="0" y2="-300" stroke="{OUT}" stroke-width="5"/><ellipse cx="0" cy="-240" rx="60" ry="70" fill="#e0412f" {st}/>'
                   f'<rect x="-30" y="-318" width="60" height="16" fill="#f2c230" {st}/><rect x="-30" y="-178" width="60" height="16" fill="#f2c230" {st}/><path d="M -10 -160 L -10 -110 M 10 -160 L 10 -110" stroke="#f2c230" stroke-width="5"/>',
        "boat": f'<path d="M -200 -60 L 200 -60 Q 160 0 0 0 Q -160 0 -200 -60 Z" fill="#a8743e" {st}/><path d="M -60 -60 Q 0 -130 60 -60 Z" fill="#d9b48a" {st}/>',
        "horse": f'<ellipse cx="0" cy="-170" rx="130" ry="64" fill="#b0743b" {st}/>'
                 f'<path d="M -90 -130 L -96 0 M -40 -120 L -40 0 M 50 -120 L 50 0 M 100 -130 L 96 0" stroke="{OUT}" stroke-width="22" stroke-linecap="round"/>'
                 f'<path d="M -90 -130 L -96 0 M -40 -120 L -40 0 M 50 -120 L 50 0 M 100 -130 L 96 0" stroke="#b0743b" stroke-width="12" stroke-linecap="round"/>'
                 f'<path d="M 100 -210 L 150 -320 Q 200 -330 210 -290 L 170 -200 Z" fill="#b0743b" {st}/><circle cx="178" cy="-298" r="7" fill="{OUT}"/>'
                 f'<path d="M 120 -250 Q 130 -300 150 -330" fill="none" stroke="#5a3418" stroke-width="18" stroke-linecap="round"/><path d="M -130 -190 Q -190 -150 -170 -80" fill="none" stroke="#5a3418" stroke-width="18" stroke-linecap="round"/>',
        "bird": f'<ellipse cx="0" cy="-30" rx="40" ry="26" fill="#4a90d9" {st}/><circle cx="34" cy="-50" r="18" fill="#4a90d9" {st}/><path d="M 50 -52 L 70 -46 L 50 -40 Z" fill="#f2a530" stroke="{OUT}" stroke-width="3"/>'
                f'<circle cx="38" cy="-54" r="4" fill="{OUT}"/><path id="{pid}-wing" d="M -10 -40 Q -30 -90 10 -70 Z" fill="#7ab3ea" {st}/>',
        "sun": f'<circle cx="0" cy="-120" r="90" fill="#ffcf3f" {st}/>',
        "moon": f'<path d="M 30 -200 A 90 90 0 1 0 30 -40 A 70 70 0 1 1 30 -200 Z" fill="#fff3b0" {st}/>',
        "cloud": f'<path d="M -120 0 Q -150 -60 -90 -70 Q -80 -130 -10 -110 Q 40 -150 90 -100 Q 150 -100 140 -40 Q 160 0 120 0 Z" fill="#fff" {st}/>',
        "table": f'<rect x="-150" y="-130" width="300" height="26" rx="6" fill="#9a6235" {st}/><path d="M -130 -104 L -130 0 M 130 -104 L 130 0" stroke="{OUT}" stroke-width="22" stroke-linecap="round"/><path d="M -130 -104 L -130 0 M 130 -104 L 130 0" stroke="#9a6235" stroke-width="12"/>',
        "drum": f'<rect x="-90" y="-180" width="180" height="150" rx="20" fill="#c8402f" {st}/><ellipse cx="0" cy="-180" rx="90" ry="24" fill="#f3e2c0" {st}/><path d="M -60 -30 L -80 0 M 60 -30 L 80 0" stroke="{OUT}" stroke-width="10"/>',
        "basket": f'<path d="M -80 -100 L 80 -100 L 64 0 L -64 0 Z" fill="#c69a5b" {st}/><path d="M -74 -66 L 74 -66 M -70 -32 L 70 -32" stroke="{OUT}" stroke-width="4"/><path d="M -60 -100 Q 0 -190 60 -100" fill="none" {st}/>',
        "fish": f'<ellipse cx="0" cy="-40" rx="70" ry="34" fill="#f08a3c" {st}/><path d="M -66 -40 L -120 -76 L -120 -4 Z" fill="#f08a3c" {st}/><circle cx="40" cy="-48" r="7" fill="{OUT}"/>',
        "flower": f'<path d="M 0 0 L 0 -110" stroke="#3f8f4a" stroke-width="10"/><g fill="#f27aa0" stroke="{OUT}" stroke-width="4"><circle cx="0" cy="-150" r="24"/><circle cx="-30" cy="-126" r="24"/><circle cx="30" cy="-126" r="24"/><circle cx="-18" cy="-96" r="24"/><circle cx="18" cy="-96" r="24"/></g><circle cx="0" cy="-122" r="18" fill="#ffd23f" stroke="{OUT}" stroke-width="4"/>',
        "snake": f'<path d="M -160 -20 Q -110 -80 -60 -20 Q -10 40 40 -20 Q 90 -80 140 -30" fill="none" stroke="{OUT}" stroke-width="40" stroke-linecap="round"/>'
                 f'<path d="M -160 -20 Q -110 -80 -60 -20 Q -10 40 40 -20 Q 90 -80 140 -30" fill="none" stroke="#6bb04a" stroke-width="28" stroke-linecap="round"/><circle cx="148" cy="-36" r="26" fill="#6bb04a" {st}/><circle cx="156" cy="-44" r="5" fill="{OUT}"/>',
        "tiger": f'<ellipse cx="0" cy="-130" rx="130" ry="64" fill="#f0a030" {st}/><path d="M -40 -190 L -30 -120 M 0 -194 L 6 -130 M 40 -188 L 40 -124" stroke="{OUT}" stroke-width="10"/>'
                 f'<path d="M -90 -90 L -90 0 M -30 -80 L -30 0 M 40 -80 L 40 0 M 100 -90 L 100 0" stroke="{OUT}" stroke-width="26" stroke-linecap="round"/><path d="M -90 -90 L -90 0 M -30 -80 L -30 0 M 40 -80 L 40 0 M 100 -90 L 100 0" stroke="#f0a030" stroke-width="16" stroke-linecap="round"/>'
                 f'<circle cx="150" cy="-190" r="64" fill="#f0a030" {st}/><circle cx="170" cy="-204" r="8" fill="{OUT}"/><path d="M 120 -250 L 130 -270 L 146 -252 M 170 -252 L 186 -270 L 192 -248" fill="#f0a030" {st}/><path d="M 196 -170 Q 206 -160 196 -152" fill="none" stroke="{OUT}" stroke-width="5"/>',
        "fox": f'<ellipse cx="0" cy="-90" rx="90" ry="44" fill="#e2702e" {st}/><path d="M -80 -100 Q -200 -160 -150 -60 Q -120 -70 -84 -80 Z" fill="#e2702e" {st}/>'
               f'<path d="M 60 -110 L 110 -200 L 120 -150 L 150 -190 L 150 -110 Q 130 -80 90 -84 Z" fill="#e2702e" {st}/><circle cx="128" cy="-128" r="6" fill="{OUT}"/><path d="M -50 -50 L -50 0 M 50 -50 L 50 0" stroke="{OUT}" stroke-width="16" stroke-linecap="round"/>',
        "ox": f'<ellipse cx="0" cy="-150" rx="150" ry="74" fill="#7a5a44" {st}/><path d="M -100 -100 L -100 0 M -40 -90 L -40 0 M 50 -90 L 50 0 M 110 -100 L 110 0" stroke="{OUT}" stroke-width="28" stroke-linecap="round"/>'
              f'<path d="M -100 -100 L -100 0 M -40 -90 L -40 0 M 50 -90 L 50 0 M 110 -100 L 110 0" stroke="#7a5a44" stroke-width="18" stroke-linecap="round"/><ellipse cx="170" cy="-180" rx="58" ry="50" fill="#7a5a44" {st}/>'
              f'<path d="M 140 -220 Q 120 -270 150 -280 M 200 -220 Q 220 -270 190 -280" fill="none" stroke="#efe3c8" stroke-width="12" stroke-linecap="round"/><circle cx="188" cy="-190" r="7" fill="{OUT}"/>',
        "sheep": f'<g fill="#fff" {st}><circle cx="-50" cy="-110" r="50"/><circle cx="0" cy="-130" r="54"/><circle cx="50" cy="-110" r="50"/><circle cx="0" cy="-90" r="54"/></g>'
                 f'<ellipse cx="100" cy="-130" rx="34" ry="42" fill="#3a3a3a" {st}/><circle cx="110" cy="-140" r="5" fill="#fff"/><path d="M -40 -50 L -40 0 M 40 -50 L 40 0" stroke="#3a3a3a" stroke-width="16" stroke-linecap="round"/>',
        "fence": "".join(f'<rect x="{x - 16}" y="-150" width="32" height="150" fill="#c9965a" {st}/>' for x in range(-180, 200, 60))
                 + f'<rect x="-200" y="-120" width="400" height="20" fill="#b07e45" {st}/><rect x="-200" y="-60" width="400" height="20" fill="#b07e45" {st}/>',
    }
    return P.get(kind, P["rock"])


# ───────── 场景 ─────────
SKY = {"day": ("#8fd3f4", "#d8f1fb"), "dusk": ("#f7a072", "#fde3b5"), "night": ("#1b2550", "#3f4f8a")}


def backdrop(bg, time):
    """返回 (远景 svg, 中景 svg, 地面 svg)。远景和中景在镜头移动时做视差。"""
    t1, t2 = SKY.get(time, SKY["day"])
    G = GROUND
    st = f'stroke="{OUT}" stroke-width="{SW}" stroke-linejoin="round"'
    sky = (f'<defs><linearGradient id="skyg" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="{t1}"/><stop offset="1" stop-color="{t2}"/></linearGradient></defs>'
           f'<rect x="-200" y="-200" width="{W + 400}" height="{H + 400}" fill="url(#skyg)"/>')
    if time == "night":
        sky += "".join(f'<circle cx="{(k * 197) % 1080}" cy="{120 + (k * 131) % 700}" r="{3 + k % 3}" fill="#fff" opacity="0.8"/>' for k in range(26))
        sky += f'<circle cx="820" cy="380" r="70" fill="#fff3b0"/>'
    elif time == "dusk":
        sky += f'<circle cx="760" cy="{G - 380}" r="120" fill="#ffcf6a" opacity="0.9"/>'
    else:
        sky += f'<circle cx="860" cy="360" r="80" fill="#fff1a8" opacity="0.9"/>'
    clouds = "" if time == "night" else (
        f'<g fill="#fff" opacity="0.9"><ellipse cx="200" cy="520" rx="140" ry="44"/><ellipse cx="270" cy="490" rx="90" ry="50"/>'
        f'<ellipse cx="760" cy="640" rx="160" ry="40"/><ellipse cx="700" cy="614" rx="80" ry="44"/></g>')
    hills = (f'<path d="M -200 {G - 120} Q 100 {G - 420} 380 {G - 200} Q 620 {G - 460} 900 {G - 180} Q 1100 {G - 330} 1300 {G - 150} L 1300 {G} L -200 {G} Z" fill="#a7c99a" opacity="0.9"/>'
             f'<path d="M -200 {G - 60} Q 200 {G - 260} 520 {G - 90} Q 860 {G - 250} 1300 {G - 80} L 1300 {G} L -200 {G} Z" fill="#8dbb83"/>')
    grass = f'<rect x="-200" y="{G}" width="{W + 400}" height="{H - G + 200}" fill="#9ccc7f"/><rect x="-200" y="{G}" width="{W + 400}" height="10" fill="#7fb466"/>'
    floor_wood = (f'<rect x="-200" y="{G - 40}" width="{W + 400}" height="{H - G + 240}" fill="#c99a68"/>'
                  + "".join(f'<line x1="-200" y1="{G - 40 + k * 70}" x2="{W + 200}" y2="{G - 40 + k * 70}" stroke="#a97a4a" stroke-width="4"/>' for k in range(1, 8)))
    stone = (f'<rect x="-200" y="{G - 20}" width="{W + 400}" height="{H - G + 220}" fill="#cfc6b6"/>'
             + "".join(f'<line x1="{-200 + k * 160}" y1="{G - 20}" x2="{-260 + k * 160}" y2="{H}" stroke="#b5ab99" stroke-width="4"/>' for k in range(10)))

    def roof(x, y, w, color="#3d4a5c"):
        return (f'<path d="M {x - 40} {y} Q {x + w / 2} {y - 40} {x + w + 40} {y} L {x + w + 10} {y - 70} Q {x + w / 2} {y - 110} {x - 10} {y - 70} Z" fill="{color}" {st}/>'
                f'<path d="M {x - 40} {y} Q {x - 60} {y - 10} {x - 66} {y - 34} M {x + w + 40} {y} Q {x + w + 60} {y - 10} {x + w + 66} {y - 34}" fill="none" {st}/>')

    def window(x, y, w, h):
        lat = "".join(f'<line x1="{x + k * w / 4}" y1="{y}" x2="{x + k * w / 4}" y2="{y + h}" stroke="#6b3b20" stroke-width="5"/>' for k in range(1, 4))
        lat += "".join(f'<line x1="{x}" y1="{y + k * h / 4}" x2="{x + w}" y2="{y + k * h / 4}" stroke="#6b3b20" stroke-width="5"/>' for k in range(1, 4))
        return f'<rect x="{x}" y="{y}" width="{w}" height="{h}" fill="#f6e7c1" {st}/>{lat}'

    far, mid, ground = sky + clouds, "", grass
    if bg == "courtyard":
        far += hills
        mid = (f'<rect x="-100" y="{G - 360}" width="{W + 200}" height="360" fill="#e9e1d3" {st}/>' + roof(-100, G - 360, W + 200, "#4b5868")
               + f'<rect x="420" y="{G - 300}" width="240" height="300" rx="6" fill="#9c3b2c" {st}/><circle cx="520" cy="{G - 150}" r="10" fill="#f2c230"/><circle cx="560" cy="{G - 150}" r="10" fill="#f2c230"/>'
               + window(110, G - 280, 180, 140) + window(790, G - 280, 180, 140))
        ground = stone
    elif bg == "temple":
        mid = (f'<rect x="-100" y="{G - 860}" width="{W + 200}" height="860" fill="#f4efe4" {st}/>' + roof(-100, G - 860, W + 200, "#5b4636")
               + f'<rect x="-100" y="{G - 120}" width="{W + 200}" height="120" fill="#b9b0a0" {st}/>'
               + f'<rect x="60" y="{G - 760}" width="960" height="560" fill="none" stroke="#c9b99a" stroke-width="8" stroke-dasharray="20 12"/>')
        ground = stone
    elif bg == "mountain":
        far += (f'<path d="M -200 {G - 200} L 100 {G - 880} L 300 {G - 560} L 520 {G - 1000} L 760 {G - 620} L 960 {G - 860} L 1300 {G - 200} Z" fill="#9fb3c8" opacity="0.8"/>'
                f'<path d="M -200 {G - 100} L 200 {G - 600} L 420 {G - 380} L 700 {G - 700} L 1000 {G - 360} L 1300 {G - 100} Z" fill="#7f9a86"/>'
                f'<g fill="#fff" opacity="0.75"><ellipse cx="300" cy="{G - 520}" rx="220" ry="40"/><ellipse cx="820" cy="{G - 440}" rx="240" ry="36"/></g>')
        mid = hills
    elif bg == "river":
        far += hills
        ground = (f'<rect x="-200" y="{G}" width="{W + 400}" height="{H - G + 200}" fill="#9ccc7f"/>'
                  f'<path d="M -200 {G + 70} Q 300 {G + 40} 600 {G + 90} Q 900 {G + 130} 1300 {G + 80} L 1300 {H + 200} L -200 {H + 200} Z" fill="#5fa8d3"/>'
                  f'<path d="M 100 {G + 160} q 40 -14 80 0 M 600 {G + 220} q 40 -14 80 0 M 360 {G + 300} q 40 -14 80 0" fill="none" stroke="#fff" stroke-width="6" opacity="0.7"/>')
    elif bg == "field":
        far += hills
        mid = "".join(f'<path d="M {x} {G} L {x + 30} {G - 90} L {x + 60} {G}" fill="#e3c25a" stroke="#b38f2c" stroke-width="4"/>' for x in range(-100, 1200, 70))
        ground = f'<rect x="-200" y="{G}" width="{W + 400}" height="{H - G + 200}" fill="#c9a86a"/>' + "".join(
            f'<line x1="-200" y1="{G + k * 60}" x2="{W + 200}" y2="{G + k * 60}" stroke="#a88a50" stroke-width="5"/>' for k in range(1, 8))
    elif bg == "palace":
        mid = (f'<rect x="-100" y="{G - 980}" width="{W + 200}" height="980" fill="#b8392b" {st}/>' + roof(-100, G - 980, W + 200, "#e0a92a")
               + "".join(f'<rect x="{x}" y="{G - 900}" width="70" height="900" fill="#9c2c20" {st}/>' for x in (80, 380, 630, 930))
               + "".join(f'<rect x="-100" y="{G - k * 40}" width="{W + 200}" height="40" fill="#e8dcc6" {st}/>' for k in (1, 2, 3)))
        ground = stone
    elif bg == "study":
        far = (f'<rect x="-200" y="-200" width="{W + 400}" height="{H + 400}" fill="#efe1c6"/>'
               + window(620, G - 900, 330, 380) + f'<rect x="120" y="{G - 1020}" width="220" height="440" fill="#f7ecd2" {st}/>'
               + f'<path d="M 160 {G - 950} L 160 {G - 650} M 210 {G - 950} L 210 {G - 700} M 260 {G - 950} L 260 {G - 740}" stroke="{OUT}" stroke-width="10" opacity="0.5"/>')
        mid = (f'<rect x="-100" y="{G - 520}" width="260" height="520" fill="#8a5a2b" {st}/>'
               + "".join(f'<rect x="-80" y="{G - 500 + k * 120}" width="220" height="16" fill="#6b3b20"/><rect x="-60" y="{G - 476 + k * 120}" width="40" height="80" fill="{c}" stroke="{OUT}" stroke-width="3"/>'
                         for k, c in enumerate(("#3f6fb5", "#b8452f", "#2f8f6b", "#c9892b"))))
        ground = floor_wood
    elif bg == "street":
        far += hills
        mid = "".join(f'<rect x="{x}" y="{G - 420}" width="300" height="420" fill="#e9e1d3" {st}/>' + roof(x, G - 420, 300, "#4b5868")
                      + f'<rect x="{x + 40}" y="{G - 300}" width="220" height="300" fill="#9c3b2c" {st}/>'
                      + f'<rect x="{x + 110}" y="{G - 400}" width="80" height="80" fill="#f2c230" {st}/>' for x in (-160, 220, 600, 980))
        ground = stone
    elif bg == "city":
        far += "".join(f'<rect x="{x}" y="{G - h}" width="170" height="{h}" fill="{c}" {st}/>' + "".join(
            f'<rect x="{x + 24 + (k % 3) * 46}" y="{G - h + 30 + (k // 3) * 70}" width="28" height="40" fill="#fff4c2"/>' for k in range(min(15, h // 70 * 3)))
                       for x, h, c in ((-60, 760, "#8aa4c8"), (150, 980, "#7590b8"), (360, 700, "#9db3d1"), (580, 1100, "#6f87ad"), (800, 820, "#8aa4c8"), (1000, 640, "#9db3d1")))
        ground = f'<rect x="-200" y="{G - 20}" width="{W + 400}" height="{H - G + 220}" fill="#8a8f99"/>' + "".join(
            f'<rect x="{x}" y="{G + 120}" width="120" height="18" fill="#f4f4f4"/>' for x in range(-100, 1200, 240))
    elif bg == "classroom":
        far = (f'<rect x="-200" y="-200" width="{W + 400}" height="{H + 400}" fill="#f1e9d8"/>'
               f'<rect x="120" y="{G - 1000}" width="840" height="440" rx="10" fill="#2f5b46" stroke="#8a5a2b" stroke-width="16"/>')
        mid = "".join(f'<rect x="{x}" y="{G - 160}" width="200" height="22" fill="#c48a52" {st}/><path d="M {x + 20} {G - 138} L {x + 20} {G} M {x + 180} {G - 138} L {x + 180} {G}" stroke="{OUT}" stroke-width="10"/>' for x in (40, 840))
        ground = floor_wood
    elif bg == "home":
        far = (f'<rect x="-200" y="-200" width="{W + 400}" height="{H + 400}" fill="#f4e6da"/>' + window(640, G - 920, 300, 360)
               + f'<rect x="120" y="{G - 900}" width="220" height="160" fill="#fff" {st}/><circle cx="230" cy="{G - 820}" r="50" fill="#f2c230"/>')
        mid = (f'<rect x="-80" y="{G - 300}" width="420" height="200" rx="40" fill="#5f8fc9" {st}/><rect x="-80" y="{G - 200}" width="420" height="200" rx="20" fill="#4f7fb9" {st}/>')
        ground = floor_wood
    elif bg == "sky":
        far = sky + clouds + f'<g fill="#fff" opacity="0.9"><ellipse cx="400" cy="1100" rx="260" ry="60"/><ellipse cx="900" cy="1300" rx="200" ry="50"/></g>'
        ground = f'<g fill="#fff"><ellipse cx="200" cy="{G + 60}" rx="320" ry="90"/><ellipse cx="800" cy="{G + 80}" rx="360" ry="100"/><rect x="-200" y="{G + 80}" width="{W + 400}" height="600"/></g>'
    else:  # 没写或写错：山水草地
        far += hills
    return far, mid, ground


# ───────── 位置与动作 ─────────
def _x(at, default):
    if isinstance(at, (int, float)):
        return 120 + max(0.0, min(1.0, float(at))) * 840
    return {"left": 260, "center": 540, "middle": 540, "right": 820, "offleft": -200, "offright": 1280}.get(str(at or "").lower(), default)


def _actor_js(cid, a, s, e, face, x0, x1, held_ids):
    """一个角色在 [s, e) 里做动作 a 的 GSAP 语句。朝右时前手是 R（画面右边那只）。"""
    d = max(0.4, e - s)
    j = []
    ar, al, fr, fl = f"#{cid}-armR", f"#{cid}-armL", f"#{cid}-foreR", f"#{cid}-foreL"
    head, up, body = f"#{cid}-head", f"#{cid}-upper", f"#{cid}-body"
    lr, ll, mo, eyes = f"#{cid}-legR", f"#{cid}-legL", f"#{cid}-mo", f"#{cid}-eyes"
    O = 'svgOrigin: "0 0"'

    def rot(sel, v, t, dur=0.3, ease="power2.out"):
        j.append(f'tl.to("{sel}", {{rotation: {v}, {O}, duration: {T(dur)}, ease: "{ease}"}}, {T(t)});')

    def back(t, sels=(ar, al, fr, fl, head, up)):
        j.append(f'tl.to([{", ".join(chr(34) + x + chr(34) for x in sels)}], {{rotation: 0, {O}, duration: 0.3, ease: "power2.inOut"}}, {T(t)});')

    def mouth(t0, t1, k=0.14):
        n = max(1, int((t1 - t0) / k))
        j.append(f'tl.fromTo("{mo}", {{opacity: 0}}, {{opacity: 1, duration: {T(k)}, ease: "steps(1)", yoyo: true, repeat: {n if n % 2 else n - 1}}}, {T(t0)});')

    def legs(t0, t1, k, amp):
        n = max(1, int((t1 - t0) / k))
        j.append(f'tl.fromTo("{lr}", {{rotation: -{amp}, {O}}}, {{rotation: {amp}, {O}, duration: {T(k)}, ease: "sine.inOut", yoyo: true, repeat: {n - 1}}}, {T(t0)});')
        j.append(f'tl.fromTo("{ll}", {{rotation: {amp}, {O}}}, {{rotation: -{amp}, {O}, duration: {T(k)}, ease: "sine.inOut", yoyo: true, repeat: {n - 1}}}, {T(t0)});')
        j.append(f'tl.fromTo("{ar}", {{rotation: {amp * 0.8}, {O}}}, {{rotation: -{amp * 0.8}, {O}, duration: {T(k)}, ease: "sine.inOut", yoyo: true, repeat: {n - 1}}}, {T(t0)});')
        j.append(f'tl.fromTo("{al}", {{rotation: -{amp * 0.8}, {O}}}, {{rotation: {amp * 0.8}, {O}, duration: {T(k)}, ease: "sine.inOut", yoyo: true, repeat: {n - 1}}}, {T(t0)});')
        j.append(f'tl.fromTo("{body}", {{y: 0}}, {{y: -12, duration: {T(k / 2)}, ease: "sine.inOut", yoyo: true, repeat: {2 * n - 1}}}, {T(t0)});')
        j.append(f'tl.to(["{lr}", "{ll}", "{ar}", "{al}"], {{rotation: 0, {O}, duration: 0.15}}, {T(t1)});')

    def pop(sym, t, color="#e0412f"):
        j.append(f'tl.call(() => {{ const g = document.querySelector("#{cid}-fx"); g.querySelectorAll(".sym").forEach(n => n.style.opacity = 0); }}, null, {T(t)});')
        j.append(f'tl.fromTo("#{cid}-sym-{sym}", {{opacity: 0, scale: 0.3, svgOrigin: "120 -260"}}, {{opacity: 1, scale: 1, svgOrigin: "120 -260", duration: 0.25, ease: "back.out(3)"}}, {T(t)});')
        j.append(f'tl.to("#{cid}-sym-{sym}", {{opacity: 0, duration: 0.2}}, {T(min(e, t + 1.4) - 0.2)});')

    if a in ("walk", "run"):
        k = 0.22 if a == "run" else 0.34
        legs(s, e, k, 34 if a == "run" else 24)
        if x0 != x1:
            j.append(f'tl.fromTo("#{cid}", {{x: {x0}}}, {{x: {x1}, duration: {T(d)}, ease: "none"}}, {T(s)});')
    elif a == "talk":
        mouth(s, e - 0.1)
        j.append(f'tl.fromTo("{head}", {{rotation: -3, {O}}}, {{rotation: 3, {O}, duration: 0.45, ease: "sine.inOut", yoyo: true, repeat: {max(1, int(d / 0.45)) - 1}}}, {T(s)});')
        rot(ar, -40, s + 0.1); rot(fr, -50, s + 0.1)
        back(e - 0.3)
    elif a == "point":
        rot(ar, -95, s, 0.25, "back.out(2)"); rot(fr, -10, s, 0.25)
        rot(head, -4, s)
        j.append(f'tl.fromTo("{ar}", {{rotation: -95, {O}}}, {{rotation: -88, {O}, duration: 0.3, yoyo: true, repeat: {max(1, int(d / 0.3)) - 1}, ease: "sine.inOut"}}, {T(s + 0.3)});')
        mouth(s + 0.2, min(e, s + 1.2))
        back(e - 0.3)
    elif a == "wave":
        rot(ar, -160, s, 0.3, "back.out(2)")
        j.append(f'tl.fromTo("{fr}", {{rotation: -20, {O}}}, {{rotation: 25, {O}, duration: 0.22, ease: "sine.inOut", yoyo: true, repeat: {max(1, int((d - 0.6) / 0.22)) | 1}}}, {T(s + 0.3)});')
        back(e - 0.3)
    elif a in ("surprised", "happy"):
        rot(ar, -150, s, 0.2, "back.out(3)"); rot(al, 150, s, 0.2, "back.out(3)")
        hops = 1 if a == "surprised" else max(2, int(d / 0.5))
        j.append(f'tl.fromTo("{body}", {{y: 0}}, {{y: -70, duration: 0.2, ease: "power2.out", yoyo: true, repeat: {2 * hops - 1}}}, {T(s)});')
        if a == "surprised":
            j.append(f'tl.to("{eyes}", {{scale: 1.35, svgOrigin: "11 -124", duration: 0.15}}, {T(s)});')
            j.append(f'tl.to("{mo}", {{opacity: 1, duration: 0.05}}, {T(s)});')
            j.append(f'tl.to("{eyes}", {{scale: 1, svgOrigin: "11 -124", duration: 0.2}}, {T(e - 0.3)});')
            j.append(f'tl.to("{mo}", {{opacity: 0, duration: 0.05}}, {T(e - 0.3)});')
            pop("bang", s)
        else:
            mouth(s, e - 0.2, 0.25)
            pop("note", s, "#3f6fb5")
        back(e - 0.3)
    elif a == "think":
        rot(ar, -25, s, 0.35); rot(fr, -125, s, 0.35)
        rot(head, 8, s, 0.4)
        pop("q", s + 0.3)
        back(e - 0.35)
    elif a in ("nod", "shake"):
        n = max(2, int(d / 0.35))
        if a == "nod":
            j.append(f'tl.fromTo("{head}", {{rotation: 0, {O}}}, {{rotation: 10, {O}, duration: 0.18, ease: "sine.inOut", yoyo: true, repeat: {2 * n - 1}}}, {T(s)});')
        else:
            j.append(f'tl.fromTo("{head}", {{x: -10}}, {{x: 10, duration: 0.14, ease: "sine.inOut", yoyo: true, repeat: {2 * n - 1}}}, {T(s)});')
            j.append(f'tl.to("{head}", {{x: 0, duration: 0.1}}, {T(e - 0.1)});')
    elif a in ("paint", "write"):
        rot(ar, -75, s, 0.3); rot(fr, -40, s, 0.3)
        if held_ids.get("R"):
            j.append(f'tl.to("#{held_ids["R"]}", {{opacity: 1, duration: 0.1}}, {T(s)});')
        n = max(2, int((d - 0.5) / 0.26))
        j.append(f'tl.fromTo("{fr}", {{rotation: -55, {O}}}, {{rotation: -15, {O}, duration: 0.26, ease: "sine.inOut", yoyo: true, repeat: {n - 1}}}, {T(s + 0.3)});')
        rot(head, 6, s)
        back(e - 0.3)
    elif a == "read":
        rot(ar, -60, s, 0.3); rot(fr, -70, s, 0.3); rot(al, 30, s, 0.3); rot(fl, -60, s, 0.3)
        if held_ids.get("R"):
            j.append(f'tl.to("#{held_ids["R"]}", {{opacity: 1, duration: 0.1}}, {T(s)});')
        rot(head, 12, s, 0.4)
        back(e - 0.3)
    elif a == "bow":
        rot(ar, -70, s, 0.3); rot(fr, -60, s, 0.3); rot(al, 20, s, 0.3); rot(fl, -100, s, 0.3)
        j.append(f'tl.to("{up}", {{rotation: 28, {O}, duration: 0.4, ease: "power2.inOut", yoyo: true, repeat: 1, repeatDelay: {T(max(0.1, d - 1.2))}}}, {T(s + 0.2)});')
        back(e - 0.3, (ar, al, fr, fl))
    elif a == "sad":
        rot(head, 16, s, 0.6); rot(up, 8, s, 0.6)
        j.append(f'tl.to("#{cid}-brows", {{rotation: 0, y: 6, duration: 0.3}}, {T(s)});')
        j.append(f'tl.fromTo("#{cid}-tear", {{opacity: 0, y: 0}}, {{opacity: 1, y: 60, duration: 0.9, repeat: {max(0, int(d / 1.0) - 1)}}}, {T(s + 0.3)});')
        j.append(f'tl.to("#{cid}-tear", {{opacity: 0, duration: 0.1}}, {T(e - 0.1)});')
        back(e - 0.4)
        j.append(f'tl.to("#{cid}-brows", {{y: 0, duration: 0.3}}, {T(e - 0.3)});')
    elif a == "angry":
        j.append(f'tl.fromTo("{head}", {{x: -6}}, {{x: 6, duration: 0.06, yoyo: true, repeat: {max(3, int(d / 0.06)) | 1}}}, {T(s)});')
        j.append(f'tl.to("{head}", {{x: 0, duration: 0.05}}, {T(e - 0.05)});')
        rot(ar, -20, s); rot(al, 20, s); rot(fr, -90, s); rot(fl, 90, s)
        mouth(s, e - 0.2, 0.1)
        pop("anger", s)
        back(e - 0.3)
    elif a == "sleep":
        rot(head, 20, s, 0.6)
        j.append(f'tl.to("{eyes}", {{scaleY: 0.12, svgOrigin: "11 -124", duration: 0.3}}, {T(s)});')
        pop("z", s + 0.4, "#3f6fb5")
        j.append(f'tl.to("{eyes}", {{scaleY: 1, svgOrigin: "11 -124", duration: 0.2}}, {T(e - 0.2)});')
        back(e - 0.3)
    elif a == "carry":
        rot(ar, -80, s, 0.3); rot(al, 80, s, 0.3); rot(fr, -60, s, 0.3); rot(fl, 60, s, 0.3)
        if held_ids.get("R"):
            j.append(f'tl.to("#{held_ids["R"]}", {{opacity: 1, duration: 0.1}}, {T(s)});')
        if x0 != x1:
            legs(s, e, 0.4, 18)
            j.append(f'tl.fromTo("#{cid}", {{x: {x0}}}, {{x: {x1}, duration: {T(d)}, ease: "none"}}, {T(s)});')
        back(e - 0.3, (ar, al, fr, fl))
    elif a == "fight":
        if held_ids.get("R"):
            j.append(f'tl.to("#{held_ids["R"]}", {{opacity: 1, duration: 0.1}}, {T(s)});')
        n = max(1, int(d / 0.6))
        j.append(f'tl.fromTo("{ar}", {{rotation: -170, {O}}}, {{rotation: -60, {O}, duration: 0.3, ease: "power3.in", yoyo: true, repeat: {2 * n - 1}}}, {T(s)});')
        back(e - 0.3)
    else:  # idle
        rot(ar, -8, s, 0.5); rot(al, 8, s, 0.5)
    return j


SYMS = {
    "bang": f'<text x="120" y="-250" font-size="120" font-weight="900" fill="#e0412f" stroke="{OUT}" stroke-width="4">!</text>',
    "q": f'<text x="110" y="-250" font-size="110" font-weight="900" fill="#3f6fb5" stroke="{OUT}" stroke-width="4">?</text>',
    "note": f'<text x="110" y="-250" font-size="100" font-weight="900" fill="#f2a530" stroke="{OUT}" stroke-width="4">♪</text>',
    "z": f'<text x="100" y="-250" font-size="80" font-weight="900" fill="#3f6fb5" stroke="{OUT}" stroke-width="3">Z z</text>',
    "anger": f'<path d="M 110 -300 l 20 20 m 20 -20 l -20 20 m 40 -10 l 20 -20 m -40 0 l 20 20" stroke="#e0412f" stroke-width="10" stroke-linecap="round"/>',
}


def build(spec, cast, seconds, shape="full"):
    """返回 (svg/html 片段, js 语句列表, 用到的文字)。"""
    bg = spec.get("bg") if spec.get("bg") in BGS else "courtyard"
    time = spec.get("time") if spec.get("time") in SKY else "day"
    far, mid, ground = backdrop(bg, time)
    js, chars, layers = [], [], []
    actors = [x for x in (spec.get("actors") or []) if isinstance(x, dict)][:3]
    props = [x for x in (spec.get("props") or []) if isinstance(x, dict) and x.get("what") in PROPS][:4]
    if not actors and not props:
        raise ValueError("卡通镜头至少要有一个角色或道具")
    # 道具（画在角色后面）
    for k, p in enumerate(props):
        pid = f"p{k}"
        kind = p["what"]
        sky_item = kind in ("sun", "moon", "cloud", "bird") and not p.get("ground")
        x = _x(p.get("at"), 540 if kind in ("dragon", "mountain") else [380, 700, 200, 880][k % 4])
        y = (GROUND - 820 if kind in ("sun", "moon") else GROUND - 700) if sky_item else (GROUND - 330 if kind == "dragon" else GROUND)
        sc = float(p.get("size") or 1)
        flip = ' transform="scale(-1,1)"' if p.get("face") == "left" else ""
        layers.append(f'<g id="{pid}" transform="translate({x},{y})"><g id="{pid}-in" transform="scale({sc})"><g{flip}>{prop(kind, pid)}</g></g></g>')
        when = p.get("when")
        when = max(0.1, min(0.9, float(when))) if isinstance(when, (int, float)) else None
        js.extend(_prop_js(pid, kind, p.get("do"), seconds, x, y, sc, when))
    # 角色
    n = len(actors)
    defaults = {1: [540], 2: [300, 780], 3: [220, 540, 860]}[n] if n else []
    for k, a in enumerate(actors):
        cid = f"a{k}"
        name = str(a.get("who") or f"角色{k + 1}")
        L = look(name, (cast or {}).get(name))
        x0 = _x(a.get("at"), defaults[k])
        x1 = _x(a.get("to"), x0) if a.get("to") else x0
        dos = [d for d in (a.get("do") or ["idle"]) if d in ACTIONS][:4] or ["idle"]
        if "walk" in dos or "run" in dos:
            if x1 == x0 and a.get("to") is None:  # 走但没写去哪：朝画面中间走一段
                x1 = x0 + (180 if x0 < 540 else -180)
        face = a.get("face") or ("right" if (x1 > x0 or (x1 == x0 and x0 <= 540)) else "left")
        flip = -1 if face == "left" else 1
        held = {"paint": "brush", "write": "brush", "read": "book", "fight": "sword", "carry": "basket"}
        hk = next((held[d] for d in dos if d in held), None)
        held_ids = {}
        svg = character(cid, L)
        if hk:
            held_ids["R"] = f"{cid}-held"
            svg = svg.replace(f'<g id="{cid}-handR" transform="translate(0,84)"></g>',
                              f'<g id="{cid}-handR" transform="translate(0,84)"><g id="{cid}-held" opacity="0">{HELD[hk]}</g></g>')
        fx = "".join(f'<g id="{cid}-sym-{k2}" class="sym" opacity="0">{v}</g>' for k2, v in SYMS.items())
        fx += f'<path id="{cid}-tear" d="M -20 -104 q -12 22 0 30 q 12 -8 0 -30 Z" fill="#7ec8f0" opacity="0"/>'
        svg = svg.replace(f'<g id="{cid}-fx"></g>', f'<g id="{cid}-fx">{fx}</g>')
        bubble = ""
        say = re.sub(r"\s+", "", str(a.get("say") or ""))[:10]
        if say:
            chars.append(say)
            # 气泡放在头的侧面（空间大的一边），不往上叠，免得挡住画面上方的标题
            bw, sc_ = 70 + 54 * len(say), (0.78 if L["age"] == "kid" else 1.0)
            hy = -478 * sc_
            right = x1 + 120 * sc_ + bw + 20 < 1060 and (x1 <= 540 or x1 - 120 * sc_ - bw - 20 < 20)
            bx = 120 * sc_ + 24 if right else -120 * sc_ - 24 - bw
            by = hy - 150
            tip = (f'M {bx + 30:.0f} {by + 92:.0f} L {bx - 10:.0f} {by + 130:.0f} L {bx + 62:.0f} {by + 92:.0f} Z' if right else
                   f'M {bx + bw - 62:.0f} {by + 92:.0f} L {bx + bw + 10:.0f} {by + 130:.0f} L {bx + bw - 30:.0f} {by + 92:.0f} Z')
            bubble = (f'<g id="{cid}-say" opacity="0"><path d="{tip}" fill="#fff" stroke="{OUT}" stroke-width="5" stroke-linejoin="round"/>'
                      f'<rect x="{bx:.0f}" y="{by:.0f}" width="{bw}" height="96" rx="40" fill="#fff" stroke="{OUT}" stroke-width="5"/>'
                      f'<text x="{bx + bw / 2:.0f}" y="{by + 66:.0f}" font-size="52" font-weight="900" text-anchor="middle" fill="{OUT}">{E(say)}</text></g>')
        layers.append(f'<g id="{cid}" transform="translate({x0},{GROUND})"><g transform="scale({flip},1)">{svg}</g>{bubble}</g>')
        # 常驻：呼吸、眨眼
        js.append(f'tl.fromTo("#{cid}-upper", {{scaleY: 1, svgOrigin: "0 0"}}, {{scaleY: 1.02, svgOrigin: "0 0", duration: 1.1, ease: "sine.inOut", yoyo: true, repeat: {max(1, int(seconds / 1.1)) | 1}}}, 0);')
        for bt in [0.9 + k * 0.4 + 2.7 * m for m in range(int(seconds / 2.7) + 1) if 0.9 + k * 0.4 + 2.7 * m < seconds - 0.3]:
            js.append(f'tl.to("#{cid}-eyes", {{scaleY: 0.1, svgOrigin: "11 -124", duration: 0.07, yoyo: true, repeat: 1}}, {T(bt)});')
        # 动作按顺序平均分配；位置只在 walk / run / carry 里变化
        t0 = 0.15 + k * 0.2
        span = (seconds - t0 - 0.1) / len(dos)
        moving = [d for d in dos if d in ("walk", "run", "carry")]
        for m, d in enumerate(dos):
            s, e = t0 + m * span, t0 + (m + 1) * span
            if d in moving and d == moving[0]:
                js.extend(_actor_js(cid, d, s, e, face, x0, x1, held_ids))
            else:
                js.extend(_actor_js(cid, d, s, e, face, x1 if m > dos.index(moving[0]) else x0, x1 if m > dos.index(moving[0]) else x0, held_ids)
                          if moving else _actor_js(cid, d, s, e, face, x0, x0, held_ids))
        if say:
            ts = t0 + (dos.index("talk") * span if "talk" in dos else 0.3)
            js.append(f'tl.fromTo("#{cid}-say", {{opacity: 0, scale: 0.6, svgOrigin: "0 -500"}}, {{opacity: 1, scale: 1, svgOrigin: "0 -500", duration: 0.25, ease: "back.out(2)"}}, {T(ts)});')
            if x1 != x0:  # 气泡跟着人走：气泡在角色组里，自动跟随
                pass
    cam = spec.get("camera") if spec.get("camera") in ("push", "pan", "shake", "still") else "push"
    if cam == "push":
        js.append(f'tl.fromTo("#cam", {{scale: 1}}, {{scale: 1.07, svgOrigin: "540 {GROUND - 300}", duration: {T(seconds)}, ease: "none"}}, 0);')
    elif cam == "pan":
        js.append(f'tl.fromTo("#cam", {{x: 40, scale: 1.08, svgOrigin: "540 {GROUND - 300}"}}, {{x: -40, duration: {T(seconds)}, ease: "none"}}, 0);')
    elif cam == "shake":
        js.append(f'tl.fromTo("#cam", {{x: -8, scale: 1.04, svgOrigin: "540 {GROUND - 300}"}}, {{x: 8, duration: 0.07, yoyo: true, repeat: {max(1, int(seconds / 0.07)) | 1}}}, 0);')
    if cam != "still":
        js.append(f'tl.fromTo("#far", {{x: 0}}, {{x: -30, duration: {T(seconds)}, ease: "none"}}, 0);')
        js.append(f'tl.fromTo("#mid", {{x: 0}}, {{x: -14, duration: {T(seconds)}, ease: "none"}}, 0);')
    vb = f"0 {CARD_VIEW[0]} {W} {CARD_VIEW[1]}" if shape == "card" else f"0 0 {W} {H}"
    vw, vh = (W, CARD_VIEW[1]) if shape == "card" else (W, H)
    svg = (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="{vb}" width="{vw}" height="{vh}" style="position:absolute;left:0;top:0;font-family:ZenHei,sans-serif">'
           f'<g id="cam"><g id="far">{far}</g><g id="mid">{mid}</g><g id="ground">{ground}</g>{"".join(layers)}</g></svg>')
    return svg, js, "".join(chars), (vw, vh)


def _prop_js(pid, kind, do, seconds, x, y, sc, when=None):
    """道具动作；when 是动作开始的时间点（占整段的比例），不写用各动作的默认值。"""
    j = []
    d = do if do in PROP_DO else None
    at = lambda dflt: seconds * (when if when is not None else dflt)
    if kind == "bird" and d != "fly":
        j.append(f'tl.fromTo("#{pid}-wing", {{rotation: 0, svgOrigin: "0 -50"}}, {{rotation: -30, svgOrigin: "0 -50", duration: 0.2, yoyo: true, repeat: {max(1, int(seconds / 0.2)) | 1}}}, 0);')
    if d == "appear":
        j.append(f'tl.fromTo("#{pid}-in", {{scale: 0, opacity: 0}}, {{scale: {sc}, opacity: 1, duration: 0.4, ease: "back.out(2)"}}, {T(at(0.25))});')
    elif d == "fly":
        t = max(0.7, at(0.6))
        if kind == "dragon":  # 画龙点睛：先点上眼睛，再飞走
            j.append(f'tl.to("#{pid}-eye", {{opacity: 1, duration: 0.1}}, {T(t - 0.6)});')
            j.append(f'tl.fromTo("#{pid}-in", {{filter: "brightness(1)"}}, {{filter: "brightness(1.6)", duration: 0.2, yoyo: true, repeat: 1}}, {T(t - 0.4)});')
        j.append(f'tl.to("#{pid}", {{x: {x + 700}, y: {y - 1200}, rotation: -15, duration: {T(max(0.8, seconds - t))}, ease: "power2.in"}}, {T(t)});')
        if kind == "bird":
            j.append(f'tl.fromTo("#{pid}-wing", {{rotation: 0, svgOrigin: "0 -50"}}, {{rotation: -40, svgOrigin: "0 -50", duration: 0.12, yoyo: true, repeat: {max(1, int(seconds / 0.12)) | 1}}}, 0);')
    elif d == "fall":
        j.append(f'tl.fromTo("#{pid}", {{y: {y - 900}}}, {{y: {y}, duration: 0.7, ease: "bounce.out"}}, {T(at(0.3))});')
    elif d == "shake":
        j.append(f'tl.fromTo("#{pid}-in", {{rotation: -4}}, {{rotation: 4, duration: 0.08, yoyo: true, repeat: {max(1, int(seconds * 0.6 / 0.08)) | 1}}}, {T(at(0.2))});')
    elif d == "grow":
        j.append(f'tl.fromTo("#{pid}-in", {{scale: {sc * 0.4}}}, {{scale: {sc * 1.2}, duration: {T(seconds * 0.6)}, ease: "power1.inOut"}}, {T(at(0.15))});')
    elif d == "glow":
        j.append(f'tl.fromTo("#{pid}-in", {{filter: "drop-shadow(0 0 0px #ffe066)"}}, {{filter: "drop-shadow(0 0 40px #ffe066)", duration: 0.6, yoyo: true, repeat: {max(1, int(seconds / 0.6)) | 1}}}, 0);')
    elif d == "run":
        j.append(f'tl.fromTo("#{pid}", {{x: -300}}, {{x: 1380, duration: {T(seconds * 0.8)}, ease: "none"}}, {T(seconds * 0.1)});')
        j.append(f'tl.fromTo("#{pid}-in", {{y: 0}}, {{y: -30, duration: 0.15, yoyo: true, repeat: {max(1, int(seconds * 0.8 / 0.15)) | 1}}}, {T(seconds * 0.1)});')
    elif d == "hop":
        j.append(f'tl.fromTo("#{pid}-in", {{y: 0}}, {{y: -80, duration: 0.25, ease: "power2.out", yoyo: true, repeat: {max(1, int(seconds / 0.5)) * 2 - 1}}}, 0.2);')
    return j


# ───────── 渲染 ─────────
FONT_SRC = "/usr/share/fonts/truetype/wqy/wqy-zenhei.ttc"


def _font(chars, out):
    from fontTools.ttLib import TTCollection
    from fontTools import subset
    tmp = out + ".ttf"
    TTCollection(FONT_SRC).fonts[0].save(tmp)
    opts = subset.Options(); opts.flavor = "woff2"
    f = subset.load_font(tmp, opts)
    s = subset.Subsetter(opts); s.populate(text=chars + "!?♪Zz"); s.subset(f); subset.save_font(f, out, opts)
    os.remove(tmp)


def page(spec, cast, seconds, shape="full"):
    svg, js, chars, (vw, vh) = build(spec, cast, seconds, shape)
    return chars, f'''<!doctype html>
<html lang="zh-CN">
  <head>
    <meta charset="UTF-8" />
    <meta name="viewport" content="width={vw}, height={vh}" />
    <script src="assets/gsap.min.js"></script>
    <style>
      @font-face {{ font-family: "ZenHei"; src: url("assets/zh.woff2") format("woff2"); font-weight: 400 900; }}
      * {{ margin: 0; padding: 0; box-sizing: border-box; }}
      html, body {{ width: {vw}px; height: {vh}px; overflow: hidden; background: #000; }}
      #root {{ position: relative; width: 100%; height: 100%; overflow: hidden; }}
    </style>
  </head>
  <body>
    <div id="root" data-composition-id="main" data-start="0" data-duration="{T(seconds)}" data-width="{vw}" data-height="{vh}">
      <div id="stage" class="clip" data-start="0" data-duration="{T(seconds)}" data-track-index="0">{svg}</div>
    </div>
    <script>
      const tl = gsap.timeline({{ paused: true }});
      {chr(10).join("      " + x for x in js).strip()}
      window.__timelines["main"] = tl;
    </script>
  </body>
</html>
'''


def _hf():
    return os.path.join(HERE, "node_modules", ".bin", "hyperframes")


def available():
    return os.path.exists(_hf())


def clip(spec, cast, seconds, out_mp4, cache_dir, shape="full"):
    """把一个卡通镜头渲染成视频，按内容缓存。失败抛异常（由调用方退回文字镜头）。"""
    seconds = round(max(1.0, float(seconds)), 2)
    used = {n: (cast or {}).get(n) for n in (str(a.get("who")) for a in (spec.get("actors") or []) if isinstance(a, dict))}
    key = hashlib.md5(json.dumps([spec, used, seconds, shape, 4], sort_keys=True, ensure_ascii=False).encode()).hexdigest()[:14]
    os.makedirs(cache_dir, exist_ok=True)
    cached = os.path.join(cache_dir, f"toon-{key}.mp4")
    if not os.path.exists(cached):
        work = os.path.join(cache_dir, f"toon-{key}")
        shutil.rmtree(work, ignore_errors=True)
        os.makedirs(f"{work}/assets")
        chars, doc = page(spec, cast, seconds, shape)
        open(f"{work}/index.html", "w").write(doc)
        json.dump({"name": "toon"}, open(f"{work}/hyperframes.json", "w"))
        gsap = os.path.join(HERE, "node_modules", "gsap", "dist", "gsap.min.js")
        shutil.copy(gsap, f"{work}/assets/gsap.min.js")
        _font(chars or "的", f"{work}/assets/zh.woff2")
        env = {**os.environ, "HYPERFRAMES_NO_TELEMETRY": "1"}
        r = subprocess.run([_hf(), "render", "--quality", "looks", "-o", cached + ".part.mp4"], cwd=work, env=env,
                           capture_output=True, text=True, timeout=900)
        if r.returncode or not os.path.exists(cached + ".part.mp4"):
            raise RuntimeError("卡通镜头渲染失败：" + (r.stdout + r.stderr).strip()[-400:])
        # 去掉音轨、统一编码，方便后面当素材用
        subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-i", cached + ".part.mp4", "-an", "-c:v", "libx264", "-preset", "veryfast",
                        "-crf", "20", "-pix_fmt", "yuv420p", "-g", "15", cached], check=True)
        os.remove(cached + ".part.mp4")
        shutil.rmtree(work, ignore_errors=True)
    os.makedirs(os.path.dirname(out_mp4) or ".", exist_ok=True)
    shutil.copy(cached, out_mp4)
    return out_mp4


def check(spec):
    """稿子检查用：返回问题列表（空 = 没问题）。"""
    errs = []
    if not isinstance(spec, dict):
        return ["卡通镜头要写成对象"]
    if spec.get("bg") and spec["bg"] not in BGS:
        errs.append(f"场景 bg「{spec['bg']}」不认识，可选：{' / '.join(BGS)}")
    for a in spec.get("actors") or []:
        bad = [d for d in (a.get("do") or []) if d not in ACTIONS]
        if bad:
            errs.append(f"{a.get('who', '角色')}的动作 {bad} 不认识，可选：{' / '.join(ACTIONS)}")
        if len(str(a.get("say") or "")) > 10:
            errs.append(f"{a.get('who', '角色')}的对话气泡超过 10 个字")
    for p in spec.get("props") or []:
        if p.get("what") not in PROPS:
            errs.append(f"道具「{p.get('what')}」不认识，可选：{' / '.join(PROPS)}")
    if not (spec.get("actors") or spec.get("props")):
        errs.append("卡通镜头至少要有一个角色或道具")
    return errs


DEMO_CAST = {"张僧繇": {"hair": "bun", "beard": "short", "cloth": "#3f6fb5"},
             "小和尚": {"hair": "bald", "age": "kid", "cloth": "#d08a2c"},
             "老人": {"age": "old", "cloth": "#7a4fa3"},
             "小明": {"hair": "short", "dress": "modern", "age": "kid", "cloth": "#e0412f"}}
DEMO = {"bg": "temple", "actors": [{"who": "张僧繇", "at": "left", "to": 0.35, "do": ["walk", "paint", "point"], "say": "点上眼睛"},
                                   {"who": "小和尚", "at": "right", "do": ["think", "surprised"]}],
        "props": [{"what": "dragon", "at": "center", "do": "fly"}]}


def _sheet(out_png):
    """所有角色造型、场景和道具的总览图（用 Playwright 截图，只用来检查画得对不对）。"""
    cells = []
    looks = [("张僧繇", DEMO_CAST["张僧繇"]), ("小和尚", DEMO_CAST["小和尚"]), ("老人", DEMO_CAST["老人"]), ("小明", DEMO_CAST["小明"]),
             ("女子", {"hair": "long", "cloth": "#a33b5c"}), ("官员", {"hair": "cap", "cloth": "#b8452f", "beard": "short"}),
             ("国王", {"hair": "crown", "cloth": "#c9892b", "beard": "long"}), ("姐姐", {"hair": "ponytail", "dress": "modern", "cloth": "#2f8f6b"})]
    for k, (n, sp) in enumerate(looks):
        cells.append(f'<svg viewBox="-160 -640 320 680" width="240" height="510"><g>{character(f"c{k}", look(n, sp))}</g></svg>')
    bgs = []
    for b in BGS:
        far, mid, ground = backdrop(b, "night" if b == "street" else "day")
        bgs.append(f'<svg viewBox="0 600 1080 1320" width="216" height="264"><g>{far}{mid}{ground}</g></svg>')
    props = "".join(f'<svg viewBox="-260 -460 520 500" width="130" height="125"><g>{prop(p, "x" + p)}</g></svg>' for p in PROPS)
    doc = f'<html><body style="margin:0;background:#fff;width:1100px;font-family:sans-serif">{"".join(cells)}<div>{"".join(bgs)}</div><div>{props}</div></body></html>'
    page_f = out_png + ".html"
    open(page_f, "w").write(doc)
    js = ("const {chromium}=require('playwright');(async()=>{const b=await chromium.launch();const p=await b.newPage({viewport:{width:1100,height:800}});"
          f"await p.goto('file://{os.path.abspath(page_f)}');await p.screenshot({{path:'{os.path.abspath(out_png)}',fullPage:true}});await b.close();}})();")
    subprocess.run(["node", "-e", js], check=True)
    os.remove(page_f)


if __name__ == "__main__":
    if len(sys.argv) >= 2 and sys.argv[1] == "demo":
        out = sys.argv[2] if len(sys.argv) > 2 else "/tmp/toon-demo"
        os.makedirs(out, exist_ok=True)
        _sheet(os.path.join(out, "总览.png"))
        print("总览图：" + os.path.join(out, "总览.png"))
        print("样片：" + clip(DEMO, DEMO_CAST, 6.0, os.path.join(out, "样片.mp4"), os.path.join(out, "cache")))
    else:
        print(__doc__)
