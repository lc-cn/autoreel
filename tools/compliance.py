"""自影 · 平台规则自检：出片前按抖音社区规范和网信办对「自媒体」的要求检查稿子，不合规就退回改稿。

发布前没有人工审核，所以这里把能用文字规则判断的硬伤先挡住（配音和渲染之前，省时间）：
- 来源：时事类频道（channel.json 写了 "news": true）每段都要写具体来源，不能是「网传」「公开报道」这类模糊说法；
- 标题党、惊悚词，拿伤亡、灾难做钩子（消费灾难）；
- 广告法绝对化用语；财经预测和投资建议（抖音财经公约：没有财经认证不能发）；
- 疾病诊断、治疗、用药（没有医疗认证不能发）；
- 诱导点赞转发、引流到站外；冒充媒体、自称实拍现场；敏感时政。
画面上的问题（病死动物、事故现场等）由 footage.py / scenes.py 在取素材时把关。

    problems, warnings = check(data, S)   # problems 非空就退回改稿
    python3 tools/compliance.py <频道id> script.json   # 单独检查一份稿子
"""
import json
import os
import re
import sys

# (名称, 正则, 查哪些字段, 说明)。字段：all 全部文字；head 钩子、标题、话题、每段 title；ask 互动问题和选项
RULES = [
    ("标题党", r"震惊|惊呆|吓人|吓死|速看|快看|刚刚|紧急通知|重磅|突发|内幕|曝光|太可怕|细思极恐|看哭|泪目|不看后悔|必看|赶紧看|出大事",
     "head", "标题、钩子不要用惊悚、夸张字眼（抖音按标题党和恶意营销处理），直接写事实和反差"),
    ("消费灾难", r"尸|血|惨|哭声|哭喊|绝望|撕心裂肺|触目惊心",
     "head", "惨状不能拿来做钩子、标题或话题（网信办明令禁止消费灾难事故），开场改写成事实、进展或和观众有关的实用信息"),
    ("伤亡细节", r"\d+\s*(?:人|名|位)?\s*(?:死亡|遇难|身亡|丧生|罹难|受伤|失踪)|(?:死亡|遇难|受伤|失踪)(?:人数)?\s*(?:达|升至|增至|超)?\s*\d+",
     "all", "不写伤亡人数和细节；灾害、事故只讲官方通报的预警、停运、救援进展和防范提示"),
    ("绝对化用语", r"最佳|最好的|顶级|极致|国家级|世界级|全网最|史上最|万能|百分之百|100%|零风险|无副作用|根治|包治|特效药|神药",
     "all", "广告法禁用的绝对化用语，换成具体事实或数字"),
    ("财经建议", r"荐股|股票代码|建议买入|建议卖出|抄底|赶紧上车|上车机会|目标价|必涨|稳赚|保本保息|还会涨|还会跌|还会再涨|还会再跌|会涨吗|会跌吗|"
              r"能涨到|能跌到|该不该买|值不值得买|值得买吗|建议买|现在买|赶紧买|理财推荐|收益保证|收益翻倍",
     "all", "没有财经认证不能预测涨跌、给投资建议（抖音财经治理公约）；金价、房价、利率只报事实和官方数据，ask 也不要问涨跌"),
    ("医疗健康", r"治疗方法|怎么治|(?:能|可以)治(?!理|安|水|沙|污)|治好(?!了?(?:污|水|沙))|治愈|疗效|偏方|秘方|药方|吃什么药|用药建议|怎么吃药|食疗|祛病|能降血压|能降血糖|能防癌|能抗癌",
     "all", "没有医疗认证不能讲疾病预防、诊断、治疗和用药（抖音社区公约 1.6），换个角度或换题"),
    ("诱导互动", r"点赞过万|点赞破|转发给|不转不是|赶紧转发|转发扩散|扩散出去|@你的|艾特你的|私信我|私信领取|加微信|加V|加群|关注领取|扣1|扣个1|扣666",
     "all", "不要诱导点赞、转发，不要引流到私信和站外；结尾的 A/B 提问已经足够"),
    ("冒充媒体", r"本台|本报|我台|记者获悉|记者了解到|本台记者|独家|现场画面|实拍|记者在现场|一线直击",
     "all", "这是 AI 生成的作品，不能自称媒体、记者或实拍现场（素材都是示意画面）"),
    ("敏感时政", r"台独|藏独|疆独|港独|法轮|六四|颜色革命|领导人|总书记|国家主席|政治局|中央军委|政变",
     "all", "时政新闻需要资质，自媒体不做（领导人活动、高层人事、敏感议题一律不碰）"),
]
VAGUE = re.compile(r"^(?:网传|网友|爆料|网络|网上|公开报道|公开资料|公开信息|媒体报道|外媒|据报道|据悉|热搜|热榜|自媒体|知情人士|消息人士|社交媒体|朋友圈|综合报道|综合|整理)+$")
DISASTER = re.compile(r"地震|洪水|洪涝|台风|暴雨|暴雪|寒潮|山火|火灾|爆炸|坍塌|塌方|泥石流|事故|撞车|坠机|沉船|疫情")
# 只提醒、不退回：事实本身可以报，但写法要克制
SOFT = [
    ("伤亡做标题", r"死亡|遇难|身亡|丧生|罹难|伤亡|死伤", "head",
     "钩子或标题里有伤亡字眼：确认是全国关注的大事、有官方通报，并优先写进展和回应（如「总领馆回应」），不要只为了刺激"),
]
NEWS_TOON = "时事类频道不用卡通镜头：卡通会把真实新闻里的人和事演成情节（摆拍演绎）"


def _strip(t):
    t = re.sub(r"\{([^{}|]+)\|[^{}]*\}", r"\1", str(t or ""))
    return t.replace("**", "").replace("|", "")


def _fields(data):
    items = data.get("items") or []
    head = [("hook", data.get("hook")), ("headline", data.get("headline")), ("topic", data.get("topic")),
            ("topic_say", data.get("topic_say"))] + [(f"第{i + 1}段 title", it.get("title")) for i, it in enumerate(items)]
    ask = [("ask", data.get("ask"))] + [("ask_options", "、".join(map(str, data.get("ask_options") or [])))]
    body = []
    for i, it in enumerate(items):
        body += [(f"第{i + 1}段 say", it.get("say")), (f"第{i + 1}段 detail", it.get("detail")), (f"第{i + 1}段 tag", it.get("tag"))]
        sh = it.get("shot") or {}
        if sh.get("type") == "quote":
            body.append((f"第{i + 1}段 quote", sh.get("text")))
    q = data.get("quiz") or {}
    body += [("next", data.get("next")), ("quiz", " ".join([str(q.get("question") or "")] + [str(x) for x in q.get("options") or []])),
             ("hashtags", " ".join(map(str, data.get("hashtags") or [])))]
    return {"head": head, "ask": ask, "all": head + ask + body}


def is_news(S):
    return bool(S.get("news"))


def check(data, S):
    """返回 (problems, warnings)。problems 是必须改的，warnings 只提醒。"""
    problems, warnings = [], []
    F = _fields(data)
    for name, pat, scope, why in RULES:
        rx = re.compile(pat, re.I)
        hits = []
        for where, text in F[scope]:
            m = rx.search(_strip(text))
            if m:
                hits.append(f"{where}「{m.group(0)}」")
        if hits:
            problems.append(f"平台规则·{name}：{'；'.join(hits[:4])}。{why}")
    for name, pat, scope, why in SOFT:
        hits = [f"{w}「{m.group(0)}」" for w, t in F[scope] for m in [re.search(pat, _strip(t))] if m]
        if hits:
            warnings.append(f"{name}：{'；'.join(hits[:3])}。{why}")
    items = data.get("items") or []
    if is_news(S):
        bad = []
        for i, it in enumerate(items):
            srcs = [x.strip() for x in re.split(r"[、,，/;；]", str(it.get("source") or "")) if x.strip()]
            if not srcs or all(VAGUE.match(x) for x in srcs):
                bad.append(f"第{i + 1}段「{it.get('source') or '没写'}」")
        if bad:
            problems.append("平台规则·信息来源：" + "；".join(bad) + "。时事内容必须写清具体来源（如「新华社」「央视新闻」「国家统计局」），"
                            "「网传」「公开报道」「外媒」这类模糊说法会被网信办按未规范标注来源处置")
        toon = [i + 1 for i, it in enumerate(items) if (it.get("shot") or {}).get("type") == "toon"]
        if toon or data.get("hook_toon"):
            problems.append(f"平台规则·演绎：{NEWS_TOON}（{'、'.join(f'第{i}段' for i in toon) or '开场'}）")
        text = " ".join(_strip(t) for _, t in F["all"])
        m = DISASTER.search(text)
        if m:
            warnings.append(f"这一期讲到「{m.group(0)}」：只用官方通报，讲预警、停运、救援进展、怎么防范；"
                            "不写伤亡细节、不渲染惨状，画面只用地图、图表、文字（脚本会自动不配实拍）")
    return problems, warnings


if __name__ == "__main__":
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    cid, path = sys.argv[1], sys.argv[2]
    S = json.load(open(os.path.join(root, "channels", cid, "channel.json"), encoding="utf-8"))
    p, w = check(json.load(open(path, encoding="utf-8")), S)
    for x in p:
        print("✗ " + x)
    for x in w:
        print("· " + x)
    print("通过" if not p else "需要改稿")
    sys.exit(2 if p else 0)
