"""Conservative, explicit-scope Chinese demo extractor; unmatched text is not asserted as fact."""
import re

from .core import MemoryStore


def ingest(store: MemoryStore, text: str, *, owner="user", at=None):
    source = store.add_source(text, owner=owner, at=at)
    ids = []

    def add(body, **kwargs):
        mid = store.add_memory(body, source_ids=[source], owner=owner, at=at, **kwargs)
        ids.append(mid)
        return mid

    # Full matches intentionally reject reported speech, multiple people, and ambiguous names.
    pet = re.fullmatch(r"我(?:之前)?养过一只猫[，,]?叫([^，,。]{1,8})[，,]后来走丢了[，,]所以(?:我)?现在不太想养宠物[。！!]?", text)
    if pet:
        name = pet.group(1)
        entity = f"{owner}:pet:{name}"
        fact = add(f"用户曾养过一只猫，名字是{name}。", kind="fact", tags=["宠物", "关系"], entities=[entity])
        episode = add(f"{name}后来走丢了。",
                      kind="episode", tags=["经历", "失去"], entities=[entity], importance=0.8)
        pref = add("用户目前不太想养宠物。", kind="preference", tags=["宠物", "当前态度"],
                   state_key="pet_preference", importance=0.7)
        store.link(pref, episode, "reason")
        store.link(fact, episode, "related")
    elif re.fullmatch(r"我(?:现在)?喜欢(?:喝)?咖啡[。！!]?", text):
        add("用户喜欢喝咖啡。", kind="preference", tags=["咖啡"], state_key="coffee_preference")
    elif re.fullmatch(r"我(?:现在)?(?:已经)?戒咖啡了[。！!]?", text):
        add("用户已戒咖啡。", kind="preference", tags=["咖啡"], state_key="coffee_preference")
    elif re.fullmatch(r"我今天不想吃辣[。！!]?", text):
        add("用户在这次对话当天不想吃辣；不能据此推断长期口味。", kind="working", tags=["饮食", "吃辣"], importance=0.3)
    else:
        project = re.fullmatch(r"我的项目叫([^，,。]{1,30})[，,]截止日期是(\d{4}-\d{2}-\d{2})[。]?", text)
        if project:
            name, deadline = project.groups()
            add(f"用户的项目{name}，截止日期为{deadline}。", kind="fact", tags=["项目", "截止日期"],
                entities=[f"{owner}:project:{name}"], state_key=f"project:{name}:deadline", importance=0.8)
    return {"source_id": source, "memory_ids": ids,
            "status": "extracted" if ids else "source_only",
            "note": "已按演示规则提取" if ids else "超出演示规则；仅保存原文，尚未形成可检索记忆，请使用结构化接口标注。"}
