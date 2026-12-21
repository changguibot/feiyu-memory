"""把选中的三个意象发给本机 Ollama，检查输出句式和素材匹配。"""
import json
import re
import urllib.request

MODEL = "deepseek-r1:1.5b"
URL = "http://127.0.0.1:11434/api/generate"
SHAPE = r"^我梦见[一-龥，、]{17,55}。$"
STYLE = (
    "让一件东西变成另一件，像给孩子讲故事。",
    "有一件东西会飞，或会说话。写出奇遇的细节。",
    "像小孩子说梦话，要离奇、有趣，又很温柔。",
    "只写眼前看到的画面，像一首童话小诗。",
)

def build_prompt(items, seed):
    words = "、".join(n["obj"] for n in items)
    return (f"请融合这三个词写一首童话诗：{words}。"
            f"{STYLE[seed % len(STYLE)]}短短一句即可，用我梦见开头，写进JSON字段梦境。\n梦境素材：{words}。文体：童话小诗，一句话，三十字，三个意象。")


class _LocalOnly(urllib.request.HTTPRedirectHandler):
    """本机服务如重定向，不继续请求。"""
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def infer(prompt, seed, items):
    # 结构化采样把输出限定为一句中文梦话。保留模型给出的原句，不对内容做后期拼接。
    words = "|".join(re.escape(n["obj"]) for n in items)
    prompt, cue = prompt.rsplit("\n",1)
    pattern = "^我梦见(自己|" + words + ")[一-龥]{2,14}，[一-龥，]{12,31}。$"
    rule = {"type":"object", "required":["梦境"],
            "properties":{"梦境":{"type":"string","pattern":pattern}}}
    # prompt 两行分别为用户指令和固定格式的素材提示。
    suffix = "<｜Assistant｜><think>\n" + cue + "\n</think>\n\n"
    body = {"model":MODEL, "prompt":"<｜User｜>"+prompt+suffix, "stream":False, "raw":True,
            "options":{"seed":seed, "num_predict":110, "temperature":.77, "top_p":.95},
            "format":rule}
    req = urllib.request.Request(URL, data=json.dumps(body, ensure_ascii=False).encode("utf8"),
                                headers={"Content-Type":"application/json"})
    client = urllib.request.build_opener(urllib.request.ProxyHandler({}), _LocalOnly())
    try:
        with client.open(req, timeout=35) as response:
            raw = json.load(response)
    except (OSError, ValueError) as exc:
        raise RuntimeError("本机模型不可用，请检查 Ollama 和 deepseek-r1:1.5b。") from exc
    try:
        text = json.loads(raw["response"])["梦境"]
    except (ValueError, TypeError, KeyError) as exc:
        raise ValueError("这次没能得到完整的梦境。") from exc
    if not isinstance(text, str) or not re.fullmatch(pattern, text):
        raise ValueError("这次没能得到完整的梦境。")
    return text


# 只通过有完整句尾、至少两个意象的结果。规则无法保证审美质量。
_REJECT = re.compile(
    r"用户|这些元素|这个故事|童话故事|梦境日记|这三个|第一人称|三个意象|美好时光|奇妙的世界|"
    r"一条旧地图|一个纸船|一个海螺|一只车票|智慧的光芒|我梦见我的|童话诗|"
    r"小孩子说|发情|短短一句|离奇有趣|一件东西|三十字|温柔又温柔|故事情节|"
    r"一[只条双个支辆座件盏]蓝色的?车票|一[只艘个]蓝鲸|一[艘条座]绿皮列车|"
    r"[的把将又有带和就与为从在是也到给着向仍才但便会被用之且则跟让这那而当得像还做所，]。|"
    r"仿佛。|，我。|，，|，[一-龥]。|(.{2,5})\1|([一-龥])\2\2"
)


def qualifies(text, items):
    if not re.fullmatch(SHAPE, text) or _REJECT.search(text):
        return False
    # 临近格式字数上限时小模型常强行结束。宁可重采样，不拼补句子。
    rest = text.partition("，")[2][:-1]
    return len(rest) < 31 and len({n["obj"][-2:] for n in items if n["obj"][-2:] in text}) >= 2
