"""从虚构日记和固定种子的模板生成全新示例库。拒绝覆盖已有网络。"""
from __future__ import annotations
from collections import defaultdict
from contextlib import closing
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import random
from tempfile import TemporaryDirectory
from memorynet.core import MemoryStore, tokenize
from memorynet.associative import AssociativeMemory

ROOT = Path(__file__).resolve().parent
BASE = datetime(2026, 10, 29, tzinfo=timezone(timedelta(hours=8))).timestamp()
FISH = ROOT / 'dream' / 'experiment.json'
NEW = ROOT / 'artifacts' / 'network.sqlite3'
N_EXTRA = 12000 - 384

# 题材、地点、实物、与主题相符的见闻。日记只使用虚构的场所和人物。
WORLDS = """
海岸拾遗|白沙滩 潮汐桥 灯塔下 月牙湾 蓝色码头 旧船厂|海螺 白帆 漂流瓶 玻璃浮球 银色鱼钩 贝壳 海星 珊瑚礁 蓝背包|浪花把脚印全冲平了/白色的小船慢慢出了港/海鸥绕着桅杆转了一圈/海水漫到最下面一级台阶
列车日记|海风站 山脚车站 站台尽头 北站出口 候车室 三号站台|蓝色车票 旧车票 旅行箱 小闹钟 行程表 白手套 绿皮列车 车窗倒影 银怀表|广播把下一站的名字念了两遍/最后一节车厢拐过弯道/有人隔着雾蒙蒙的玻璃写字/列车长吹了三声口哨
观星笔记|山顶观测站 岬角 天文台 学校天台 松林营地 海岛旅馆|星图 望远镜 红手电 月球照片 星座卡 星盘 流星 相机 银河|月亮躲进了一片薄云/有一颗星星落进了镜头/我们把镜头上的雾气擦了三遍/北边的灯光渐渐熄了
出门写生|河边步道 老街巷口 画室 拱桥下 湖心亭 钟楼广场|蓝铅笔 小本子 水彩盒 旧画夹 明信片 速写本 炭笔 调色盘 纸风车|纸上的颜色比记忆里深/树影悄悄移到了纸外/最不起眼的那根线留下了/画里多了一只停在窗边的小鸟
街巷寻踪|图书馆 市民展厅 地图书店 旧车站 小城档案馆 学校阅览室|老街地图 旧门牌 蓝印章 城市画册 公交卡 木书签 折页报纸 旧照片 玻璃底片|路名在两版地图上对不上/地图角落还画着一条河/我们认出了被拆掉的老剧院/书页里夹着一份泛黄的时刻表
冬日远行|客栈门口 山道驿站 湖边木屋 云南小镇 索道站 观景台|雪山 围巾 路线图 保温杯 棕色皮箱 木牌 登山杖 羊毛手套 蓝雨衣|远处的山只露出一道亮边/石阶上的冰已经化了/山雾一下子盖住了松林/我们坐下来听了很久的风声
面包工坊|烘焙小屋 旧厨房 家庭烘焙课 面包店 谷物集市 甜点教室|全麦面包 蓝色量杯 面粉 黄油面包 蜂蜜罐 烤盘 叉子 格子围裙 木勺|空气里都是烤麦子的香气/第一盘出炉的时候大家都笑了/桌上洒了一圈细粉/玻璃上蒙了一层热气
餐桌小记|老街面馆 姨妈家 餐车里 深夜食堂 小厨房 巷口饭馆|白米饭 番茄鸡蛋面 旧花纹饭碗 竹筷子 甜玉米 煎蛋 玻璃杯 米白餐布 青瓷盘|饭桌上只剩下碗筷的声音/热气把眼镜都熏白了/我们把手机留在了口袋里/隔壁桌的小孩在数饭粒
声音收藏|唱片行 学校琴房 老电影院 录音间 音乐教室 小剧场|黑胶唱片 收音机 口琴 风铃 八音盒 手鼓 谱架 唱片封套 竹笛|旋律停下后还听得见回声/有人轻轻跟着拍子点头/有个音符总是慢半拍/大家把最后一小节又唱了一遍
纸上邮局|海边邮局 小镇邮亭 老街信箱旁 邮船甲板 山村代办处 校门口|蓝色信封 纪念邮票 纸船 铅笔 信笺 明信片 橘子糖 旧相册 钢笔|墨迹还没干透/信封角上留着一小片水渍/邮递员停下来同我们问好/一封寄错地址的信找到了主人
庭院观察|温室花房 学校苗圃 后院 池塘边 玻璃花房 阳台上|蒲公英 小喷壶 向日葵 树叶标本 小瓢虫 牵牛花 迷迭香 花盆 竹篮|水珠顺着叶脉落进泥里/新芽从石头缝里钻出来/风吹得叶子翻出了白色的背面/小小的蜗牛藏进了阴影
屋子整理|书桌旁 卧室门口 二楼阁楼 储藏间 木头书架旁 家里|小纸盒 小夜灯 相册 贝壳项链 旧地图 布偶 胶片相机 玻璃弹珠 笔筒|抽屉里又多出一小格空位/我们在箱底发现了一张合影/架子上的灰尘画出了一条线/最底下那格藏着小时候的涂鸦
手工试验|手工教室 木工坊 旧仓库 创意集市 街角修理铺 模型社|纸飞机 小木船 齿轮 彩色纸带 水车 钟表 零件盒 螺丝 木尺|桌面上堆满了细小的纸屑/模型的影子投在白墙上/我们把装反的零件换了方向/邻座的小朋友也凑过来看
运动记录|江边 公园 长堤上 橡胶跑道 体育场门口 桥边|跑鞋 蓝风筝 长椅 水杯 计时器 跳绳 羽毛球 黄色背包 毛巾|大家放慢步子等最后一个人/风从耳朵边呼呼地过去/我们在路边歇了一小会儿/牵引绳另一头的小狗也在等我们
海面航行|鲸落海域 海湾观测船 渡口 渔船甲板 海峡航线 浮桥上|蓝鲸 透明水母 救生圈 望远镜 鱼群 海豚 旧船锚 航海图 指南针|一排小浪顺着船身滑过去/船尾拖出一条白色的长线/远处的浪头忽然亮了起来/水面倒映着一小块天空
界面创作|电脑桌前 自习室 程序设计课 共享工作室 展示厅 学校机房|界面草图 触控笔 蓝色鼠标 机械键盘 便签纸 曲线图 色卡 记忆星图 小屏幕|第一版演示终于跑通了/按钮旁边又空出一行字的位置/我们把多余的边框去掉了/光标在空白页上闪个不停
街角市集|河边集市 集市入口 橘子摊旁 周末市集 石桥边 广场西口|香蕉 木推车 小纸袋 袖珍秤 草帽 小风车 黄油面包 木箱 水果篮|卖花的小姑娘把零钱叠得很整齐/远处响起了收摊的铃声/遮阳棚被风吹得鼓了起来/人群慢慢让出一条路
街头摄影|公园 树荫下 老站台 水塔旁 红砖街区 湖边栈道|相机 胶片相机 小雨伞 路灯 远处的桥 长椅 玻璃幕墙 石阶 银杏树|我们换了个角度又拍了一次/取景框里忽然闯进一只鸽子/画面边缘留了一小块空白/倒影和实景在镜头里重叠了
""".strip()
PEOPLE = "小满 阿树 阿莲 陶陶 冬青 阿盏 小鹿 南星 竹子 阿沐 石头 朵朵 小夏 星野 阿景 北北 橘子姐姐 小唐 谷雨 木木 陈叔 小船长 小桐 栗子 阿诚 许老师 叶子 云朵 小雪 小麦 阿七 方圆".split()
BEGIN = "刚到的时候/临走前/等人的时候/休息的间隙/那次碰面时/准备回家的时候/聊天的时候/安静下来的时候/收好背包后/写日记之前".split("/")
FORMS = {
 "episode": [
  "我和{p}在{l}看见了{o}。{s}，那一幕很像画里的情景。",
  "{l}的那次见面，{p}指给我看{o}。{s}。",
  "在{l}，{s}。我把{o}画在纸上，送给了{p}。",
  "{p}说起{o}的时候，我俩还在{l}。{s}。",
  "我在{l}拍下了{o}，正想把照片发给{p}，{s}。",
  "我和{p}都记得{l}那天的{o}。{b}，{s}。",
  "{b}，我向{p}打听{o}的来历。我记得那是在{l}，{s}。",
  "我和{p}在{l}玩猜画游戏。我画了{o}，{p}一眼就猜中了。",
  "在{l}，{p}给我看了一张{o}的照片。{s}，我连快门声都没听清。",
  "在{l}遇见{p}那天，我们聊了许久的{o}。回忆里最清楚的是，{s}。",
 ],
 "fact": [
  "我和{p}的相册里有一张{o}的照片，拍摄地点是{l}。当时{s}。",
  "那张画着{o}的明信片是{p}在{l}送我的。背面写的是当天看到的事。{s}。",
  "我把{p}画的{o}收进了小册子，画的落款是{l}。旁边还写着「{s}」。",
  "「{s}」是{p}给那幅{o}速写配的文字。我在{l}第一次见到这张画。",
  "在{l}那天的录音里，先是{p}讲起{o}，接着是我说「{s}」。",
  "拍{o}的那天我和{p}都在{l}。相册旁的注释是我写的，记的是「{s}」。",
 ],
 "preference": [
  "我喜欢{p}在{l}画的那幅{o}。它让我记起一个瞬间，{s}。",
  "比起在{l}拍的其他照片，我更想把{o}那张印出来送给{p}。那时候{s}。",
  "我偏爱{l}那页日记。{p}在页边画了{o}，我在下面写了「{s}」。",
  "我想留着{p}在{l}给我的那张{o}速写。每次看它，我都想起当时{s}。",
  "我更想听{p}再讲一遍{o}的故事。上次在{l}听到一半，{s}。",
 ],
 "working": [
  "想把在{l}拍的{o}照片寄给{p}，附言就写「{s}」。",
  "下次见{p}，想问问在{l}画的{o}还留着吗。那次{s}。",
  "记得整理{l}的录音，找到{p}讲{o}的那一段。那天{s}。",
  "计划和{p}再去一趟{l}，补一张{o}的近景。还记得上次{s}。",
 ]}


def expand():
    worlds=[r.split('|') for r in WORLDS.splitlines()]
    rng=random.Random(10100)
    seen=set()
    for index in range(N_EXTRA):
        topic,places,things,actions=worlds[index%len(worlds)]
        kind=rng.choices(['episode','fact','preference','working'],weights=[50,24,19,7])[0]
        while True:
            p=rng.choice(PEOPLE)
            place=rng.choice(places.split())
            obj=rng.choice(things.split())
            text=rng.choice(FORMS[kind]).format(p=p,l=place,o=obj,s=rng.choice(actions.split('/')),b=rng.choice(BEGIN))
            if text not in seen: break
        seen.add(text)
        age=rng.randint(0,{'fact':925,'episode':350,'preference':552,'working':45}[kind])
        yield text,kind,age,round(rng.uniform(.51,.93),2),[topic,obj,p],[obj,place,p],dict(
            dataset='extra',topic=topic,subject='肥鱼',location=place,object=obj,person=p)

def populate(db):
    db.execute('PRAGMA foreign_keys=ON')
    assert db.execute('SELECT count(*) FROM memories').fetchone()[0]==0
    original=json.loads(FISH.read_text(encoding='utf-8'))
    assert len(original['nodes'])==384
    seq=0
    per=defaultdict(list)
    pairs={}
    def edge(i,j,rel):
        if i!=j:pairs.setdefault((min(i,j),max(i,j)),rel)
    def add(text,kind,age,imp,tags,entities,context):
        nonlocal seq
        seq+=1
        at=BASE-age*86400
        sid=db.execute("INSERT INTO sources(owner,text,occurred) VALUES('user',?,?)",(text,at)).lastrowid
        db.execute("""INSERT INTO memories(id,owner,text,kind,tags,entities,occurred,reinforced,importance,confidence,origin)
                     VALUES(?,'user',?,?,?,?,?,?,?,1.0,'explicit')""",
                    (seq,text,kind,json.dumps(tags,ensure_ascii=False),json.dumps(entities,ensure_ascii=False),at,at,imp))
        db.execute('INSERT INTO provenance VALUES(?,?)',(seq,sid))
        db.executemany("INSERT INTO terms VALUES('user',?,?)",((x,seq) for x in sorted(tokenize(' '.join([text,*tags,*entities])))))
        db.executemany("INSERT INTO memory_context VALUES(?,?,?)",((seq,k,str(v)) for k,v in context.items()))
        for v in entities:per[v].append(seq)
        return seq
    for n in original['nodes']:
        mid=add(n['text'],n['kind'],n['age'],n['importance'],['肥鱼日记',n['obj']],[n['obj'],n['place']],
             dict(subject='肥鱼',object=n['obj'],location=n['place'],dataset='fish',original_id=n['id']))
        assert mid==0+n['id']
    for i,j in original['edges']:edge(i,j,'shared_entity')
    for row in expand():add(*row)
    # Two preceding encounters per shared entity. Repeated objects, people and places
    # produce explicit associative paths without connecting a complete clique.
    for value,group in per.items():
        for k,mid in enumerate(group):
            if mid<=384:continue
            for nxt in group[max(0,k-2):k]:edge(mid,nxt,'shared_entity')
    db.executemany('INSERT INTO edges VALUES(?,?,?)',((a,b,v) for (a,b),v in pairs.items()))
    db.commit()
    assert not db.execute('PRAGMA foreign_key_check').fetchall()
    print('nodes',seq,'edges',db.execute('select count(*) from edges').fetchone()[0])

def build(target=NEW):
    target=Path(target)
    target.parent.mkdir(parents=True,exist_ok=True)
    if target.exists():
        raise FileExistsError(f'已有数据库，已保留原文件 {target}')
    with TemporaryDirectory(dir=target.parent) as temp:
        draft=Path(temp)/'network.sqlite3'
        with closing(MemoryStore(draft)) as store:
            AssociativeMemory(store)
            populate(store.db)
        # Make the finished file visible atomically, without replacing another run.
        target.hardlink_to(draft)

if __name__=='__main__':
    build()
