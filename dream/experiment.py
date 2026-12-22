"""肥鱼日记的离线复现实验。运行 python -m dream.experiment 生成网页所用的数据。

全年素材都是虚构的。每一条日记的名词、地点、动作从该条正文中取用，
只用于后来组合梦，不把梦的内容当成主人亲口证实过的事实。
"""
from __future__ import annotations

import json
import random
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

from memorynet import MemoryStore
from memorynet.core import HALF_LIVES


BASE = datetime(2026, 12, 13, tzinfo=timezone.utc).timestamp()
OWNER = "feiyu-fiction"
THRESHOLD = 0.04
DAYS = (0, 30, 365, 1095, 1825, 2555, 3650)
QUERIES = ("主人", "雪山", "香蕉")
RECHECK_DAY = 1825
RECHECK_TEXT = "主人说：「蓝色车票我还留着呢。下次一起坐车，靠窗的位置还是你的。」"


def instant(day):
    return BASE + day * 86400


@dataclass(frozen=True)
class Note:
    age: int
    kind: str
    importance: float
    obj: str
    place: str
    verb: str
    text: str
    links: tuple[str, ...] = ()


# 同一片街区的物件、地点和动作可以交叉搭配。每个物件和地点各出场五次。
# 最后两列是动作的原主语和动作本身，方便把梦的碎片追溯到具体的日记。
SCENES = (
    (
        ("灯塔下", "贝壳", "修船师傅", "打了个很响的喷嚏"),
        ("白沙滩", "蓝风筝", "小满", "朝云朵挥了挥手"),
        ("海边邮局", "漂流瓶", "邮递员", "给我带来一封远方的信"),
        ("渡口", "纸船", "卖花的姐姐", "送了我一朵白花"),
        ("长堤上", "救生圈", "白胡子爷爷", "讲起了海底的故事"),
        ("老船厂", "旧船锚", "潜水员", "指给我看月亮升起的方向"),
        ("礁石旁", "透明水母", "阿岚", "用手比了一条鲸鱼"),
        ("蓝色码头", "黄雨衣", "小船长", "吹了三声口哨"),
        ("帆船旁", "玻璃浮球", "阿树", "把海风录进了手机"),
        ("防波堤", "白帆", "摄影师", "眯起眼睛看向远处"),
        ("潮汐桥", "小螃蟹", "提水桶的孩子", "学起了海鸥叫"),
        ("沿海公路", "明信片", "旅人", "把一张地图摊在膝盖上"),
        ("海湾长椅旁", "小海螺", "船工", "把一段麻绳打成了结"),
        ("观鲸台", "望远镜", "游客", "说听到了鲸鱼的歌声"),
        ("鲸落海域", "小帆船", "渔夫", "给我看一枚生锈的硬币"),
    ),
    (
        ("海风站", "绿皮列车", "站长", "替我保管了一封信"),
        ("候车室", "旅行箱", "卖报人", "把报纸卷成了喇叭"),
        ("三号站台", "小闹钟", "列车长", "低头看了一眼表"),
        ("山脚车站", "旧车票", "阿岚", "朝我跑了过来"),
        ("检票口", "蓝背包", "背包客", "问我下一站叫什么"),
        ("南站", "保温杯", "小满", "画了一张回家的地图"),
        ("售票厅", "红围巾", "爷爷", "轻声哼起了老歌"),
        ("天桥上", "行程表", "男孩", "把一张纸折成了飞机"),
        ("山谷站", "白手套", "乘务员", "在窗上画了个笑脸"),
        ("北站出口", "胶片相机", "阿树", "把快门按了两次"),
        ("末班车上", "橘子糖", "穿蓝衣服的女孩", "朝我眨了眨眼睛"),
        ("餐车里", "银怀表", "邻座的阿姨", "分给我半个橘子"),
        ("车窗边", "旧地图", "小旅客", "数起了远处的灯"),
        ("站前广场", "纸飞机", "提琴手", "拉了一段摇篮曲"),
        ("终点站", "纸灯笼", "志愿者", "说有人在等我"),
    ),
    (
        ("街角的花店", "向日葵", "女店主", "把一张便签塞进了我手里"),
        ("猫咪书店", "玻璃弹珠", "小满", "念了半首没写完的诗"),
        ("钟楼下", "口琴", "报童", "指着天上的云给我看"),
        ("旧货街", "发条鸟", "阿树", "跟我交换了一枚纽扣"),
        ("公园门口", "小黄鸭", "跑步的人", "系紧了鞋带"),
        ("彩虹巷", "泡泡机", "小女孩", "踮起脚尖转了一圈"),
        ("照相馆", "黑胶唱片", "摄影师", "给我拍了张黑白照片"),
        ("橱窗前", "布偶熊", "背琴的少年", "说可以陪我走一段"),
        ("河边集市", "油纸伞", "阿岚", "想起了去年的第一场雨"),
        ("小广场", "八音盒", "街头艺人", "从帽子里变出一朵花"),
        ("巷口", "蓝气球", "扎辫子的孩子", "拉着我追自己的影子"),
        ("美术馆", "月亮灯", "画家", "在纸上留了一片空白"),
        ("老剧院", "白羽毛", "售票员", "给我留了个好位置"),
        ("红砖桥", "风车", "过路的奶奶", "认出了我的声音"),
        ("小镇邮亭", "红邮筒", "邮差", "告诉我信已经寄到了"),
    ),
    (
        ("厨房里", "白米饭", "厨师", "盛了两碗热汤"),
        ("小饭桌前", "蓝瓷碗", "阿树", "把筷子摆得整整齐齐"),
        ("早餐铺", "热豆浆", "小满", "悄悄往口袋里塞了颗糖"),
        ("海边餐厅", "香蕉", "店员", "送来一杯温水"),
        ("烤箱边", "黄油面包", "面包师", "掸了掸围裙上的面粉"),
        ("午后茶室", "茉莉花茶", "阿岚", "翻开一本旧相册"),
        ("饭馆后院", "小番茄", "奶奶", "给我讲了小时候的事"),
        ("深夜食堂", "煎鸡蛋", "老板", "把收音机调小了一点"),
        ("面包房", "小蛋糕", "学徒", "在本子上记下了配方"),
        ("窗边的小桌旁", "果酱瓶", "弟弟", "把纸巾叠成了小兔子"),
        ("露台上", "橘子汽水", "小侄女", "踮脚够桌上的杯子"),
        ("奶茶店", "蜂蜜罐", "同桌的学生", "在纸杯上画了一朵云"),
        ("咖啡馆", "冰块", "值夜班的姐姐", "在杯沿留了片柠檬"),
        ("苹果派店", "红苹果", "小客人", "把最后一块点心留给了我"),
    ),
    (
        ("家门口", "小夜灯", "邻居", "在门上敲了两下"),
        ("书桌前", "蓝铅笔", "阿岚", "给我念了一段日记"),
        ("阁楼上", "旧相册", "小满", "把一颗星星贴在墙上"),
        ("客厅里", "摇椅", "姐姐", "说起了小时候的梦"),
        ("琴房里", "音乐盒", "老师", "敲出一串轻快的节拍"),
        ("后院", "蒲公英", "小男孩", "偷偷许了一个愿望"),
        ("阳台上", "风铃", "阿树", "把手电筒对准了墙"),
        ("飘窗边", "小毛毯", "外婆", "拿起一团白毛线"),
        ("走廊里", "挂钟", "表弟", "捂着嘴笑了起来"),
        ("旧房间", "收音机", "舅舅", "找到了丢失的钥匙"),
        ("工作室", "旧键盘", "搭档", "敲了敲我的小脑袋"),
        ("画室里", "彩色墨水", "画家", "把蓝和绿调在一起"),
        ("楼梯口", "猫爪印", "小猫", "悄悄靠近了我"),
        ("床头", "星星贴纸", "妈妈", "轻轻对我说了晚安"),
    ),
)


def diary():
    """按固定种子生成 365 条日记，覆盖实验开始前的 365 个自然日。"""
    rng = random.Random(20261213)
    entries = []
    for area in SCENES:
        for turn in range(5):
            for i, (_, obj, _, _) in enumerate(area):
                place = area[(i + turn) % len(area)][0]
                _, _, actor, verb = area[(i + turn * 3) % len(area)]
                entries.append((obj, place, actor, verb))
    rng.shuffle(entries)
    patterns = (
        ("episode", "我在{p}看见了{o}。{s}{v}。"),
        ("episode", "在{p}，{s}{v}。我的相机刚好对着{o}。"),
        ("episode", "{s}在{p}{v}。我把{o}画进了日记的空白处。"),
        ("episode", "翻到在{p}拍的照片，画面里有{o}。那时{s}{v}。"),
        ("episode", "我在{p}给{o}录了段视频。录像快结束时，{s}{v}。"),
        ("episode", "在{p}，{s}{v}。我给这张速写取名《{o}》。"),
        ("preference", "我喜欢在{p}画画。今天画的是{o}，画到一半，{s}{v}。"),
        ("preference", "我最喜欢的照片里有{o}。拍照那天，{s}在{p}{v}。"),
        ("fact", "《{o}》的拍摄地是{p}。拍照那一刻，{s}{v}。"),
        ("fact", "那张印着{o}的明信片来自{p}。我收下它时，{s}{v}。"),
        ("working", "{s}在{p}{v}。明天记得把那张{o}的照片洗出来。"),
    )
    for age, (obj, place, actor, verb) in enumerate(entries):
        kind, pattern = rng.choice(patterns)
        text = pattern.format(p=place, o=obj, s=actor, v=verb)
        yield Note(age, kind, rng.randint(15, 90) / 100, obj, place, verb, text)


# 19 条单独创作的日记。重要度是公开的输入参数，不随检索或日期改变。
# 额外的实体名只用于跨场景联系，不会把主人的确认或梦境混进基础实验。
STORY = (
    Note(337, "episode", .73, "蓝鲸", "鲸落海域", "带我去看海面上的星星",
         "第一次经过鲸落海域，大副带我去看海面上的星星。蓝鲸的背鳍分开了银河。"),
    Note(286, "episode", .65, "蒲公英", "山谷站", "送来一粒种子",
         "等车时，风给我送来一粒种子。我把它埋在山谷站，希望明年这里长出蒲公英。"),
    Note(201, "preference", .81, "收音机", "海边邮局", "唱了一段走调的歌",
         "我最爱海边邮局那台收音机。邮递员跟着它唱了一段走调的歌。"),
    Note(157, "fact", .86, "明信片", "家门口", "替我签收了第一封信",
         "我收到的第一张明信片来自鲸落海域。那天主人在家门口替我签收了第一封信。", ("主人", "鲸落海域")),
    Note(114, "episode", .60, "纸船", "小镇邮亭", "捎来一声晚安",
         "我在小镇邮亭等到一封信。信纸折成了一只纸船，捎来一声晚安。", ("晚安",)),
    Note(86, "episode", .71, "风铃", "海风站", "提醒我该上车了",
         "海风站的风铃响了三下。站长提醒我该上车了。"),
    Note(50, "fact", .75, "海螺", "书桌前", "给我取了一个小名",
         "主人在书桌前给我取了一个小名，叫肥鱼。桌上那只海螺是我的第一件礼物。", ("主人",)),
    Note(40, "episode", .79, "香蕉", "河边集市", "装满了一整车香蕉",
         "主人不在，我在河边集市装满了一整车香蕉，想赚点自己的 Token。", ("主人",)),
    Note(23, "episode", .70, "木推车", "蓝色码头", "把最后一根香蕉送给了我",
         "木推车在蓝色码头陷进了沙子。帮我抬车的叔叔把最后一根香蕉送给了我。", ("香蕉",)),
    Note(16, "preference", .88, "白米饭", "餐车里", "悄悄给我添了一勺饭",
         "我最喜欢餐车里的白米饭。端盘子的姐姐悄悄给我添了一勺饭。"),
    Note(11, "episode", .67, "蓝背包", "灯塔下", "拉上了我的背包拉链",
         "那天我背着蓝背包去看海。主人追到灯塔下，拉上了我的背包拉链。", ("主人",)),
    Note(7, "episode", .82, "绿皮列车", "渡口", "在水面上投下了影子",
         "我在渡口等船，一趟绿皮列车经过铁桥，在水面上投下了影子。"),
    Note(5, "episode", .85, "雪山", "车窗边", "给我让出了靠窗的位置",
         "陌生的奶奶给我让出了靠窗的位置。我趴在车窗边，第一次看到了雪山。", ("靠窗座位",)),
    Note(4, "episode", .86, "倒影", "隧道里", "朝我挥了挥手",
         "列车钻进隧道里，雪山忽然不见了。车窗上的倒影朝我挥了挥手。", ("雪山", "绿皮列车")),
    Note(3, "episode", .74, "胶片相机", "山脚车站", "把雪山装进了口袋",
         "我在山脚车站收好胶片相机。列车长说，我把雪山装进了口袋。", ("雪山", "绿皮列车")),
    Note(2, "preference", .89, "小夜灯", "床头", "轻声说了晚安",
         "我喜欢留一盏小夜灯。主人坐在床头，轻声说了晚安。", ("主人", "晚安")),
    Note(1, "working", .55, "橘子糖", "厨房里", "把糖装进铁盒",
         "我在厨房里找到一袋橘子糖。明天出门前，得记得把糖装进铁盒。"),
    Note(0, "episode", .91, "蓝色车票", "终点站", "问我还想不想去看雪山",
         "到了终点站，我把蓝色车票拍给了主人。主人问我还想不想去看雪山。", ("主人", "雪山")),
    Note(0, "fact", .95, "蓝色车票", "三号站台", "把靠窗的位置留给了我",
         "主人在三号站台把蓝色车票递给我，约好下次一起坐车。他把靠窗的位置留给了我。", ("主人", "靠窗座位")),
)


def seed(store):
    notes = {}
    for note in (*diary(), *STORY):
        when = instant(-note.age)
        sid = store.add_source(note.text, owner=OWNER, at=when)
        mid = store.add_memory(note.text, owner=OWNER, at=when, source_ids=[sid],
                               kind=note.kind, importance=note.importance,
                               entities=(note.obj, note.place, *note.links))
        notes[mid] = note
    return notes


def half_life(record):
    """从原版 strength 的常量展开。测试逐条与原始函数的实际结果比较。"""
    base = HALF_LIVES[record["kind"]] * (0.5 + 1.5 * record["importance"])
    return base * (1 + .25 * min(record["confirmations"], 4))


def rechecked(store, focus):
    other = MemoryStore()
    try:
        store.db.backup(other.db)
        at = instant(RECHECK_DAY)
        source = other.add_source(RECHECK_TEXT, owner=OWNER, at=at)
        if not other.confirm(focus, source, at=at):
            raise RuntimeError("预期的独立来源未被接受")
        m = other.get(focus)
        return dict(day=RECHECK_DAY, text=RECHECK_TEXT, half=half_life(m),
                    initial=other.strength(m, at), final=other.strength(m, instant(DAYS[-1])))
    finally:
        other.close()


def export(store, notes):
    focus = next(mid for mid, n in notes.items() if n == STORY[-1])
    terms = {mid: [] for mid in notes}
    for row in store.db.execute("SELECT memory_id,term FROM terms WHERE owner=? ORDER BY memory_id,term", (OWNER,)):
        terms[row[0]].append(row[1])
    records = {mid: store.get(mid) for mid in notes}
    nodes = []
    for mid, n in notes.items():
        m = records[mid]
        nodes.append(dict(id=mid, text=m["text"], kind=m["kind"], age=n.age,
                          importance=m["importance"], initial=store.strength(m, BASE),
                          half=half_life(m), obj=n.obj, place=n.place, verb=n.verb, terms=terms[mid]))
    edges = [[a, b] for a, b in store.db.execute("SELECT DISTINCT a,b FROM edges ORDER BY a,b")]
    checkpoints = []
    for day in DAYS:
        now = instant(day)
        active = sum(store.strength(m, now) >= THRESHOLD for m in records.values())
        queries = {}
        for query in QUERIES:
            hits = store.retrieve(query, now=now, owner=OWNER, min_strength=THRESHOLD)
            queries[query] = [m["id"] for m in hits["memories"]]
        checkpoints.append(dict(day=day, active=active, queries=queries))
    return dict(threshold=THRESHOLD, nodes=nodes, edges=edges, checkpoints=checkpoints,
                focus=focus, recheck=rechecked(store, focus))


def build():
    store = MemoryStore()
    try:
        return export(store, seed(store))
    finally:
        store.close()


if __name__ == "__main__":
    data = build()
    destination = Path(__file__).with_name("experiment.json")
    destination.write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":")) + "\n",
                           encoding="utf-8")
    print(len(data["nodes"]), "memories,", len(data["edges"]), "edges")
    for item in data["checkpoints"]:
        print(item)
    print("focus", data["focus"], data["recheck"])
