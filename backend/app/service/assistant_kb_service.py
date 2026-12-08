import re

from app.models.assistant import AssistantKnowledge


POLICY_PATTERN = re.compile(r"退货|退款|运费|保修|售后|七天无理由|包邮")


def search_knowledge(db, query, goods_id=None, limit=3):
    if POLICY_PATTERN.search(query):
        return []
    tokens = set(re.findall(r"[a-zA-Z0-9]+|[\u4e00-\u9fff]{2,}", query.lower()))
    for phrase in list(tokens):
        if re.fullmatch(r"[\u4e00-\u9fff]+", phrase):
            tokens.update(phrase[index:index + 2] for index in range(len(phrase) - 1))
    rows = db.query(AssistantKnowledge).filter(AssistantKnowledge.enabled.is_(True))
    if goods_id:
        rows = rows.filter((AssistantKnowledge.goods_id == goods_id) | AssistantKnowledge.goods_id.is_(None))
    matches = []
    for row in rows.order_by(AssistantKnowledge.id).limit(2000):
        if POLICY_PATTERN.search(row.title + row.content):
            continue
        score = sum(token in (row.title + row.content).lower() for token in tokens)
        if score:
            matches.append((score, {"id": row.id, "title": row.title, "source": row.source,
                                    "content": row.content[:1200], "goods_id": row.goods_id,
                                    "updated_at": row.updated_at.isoformat()}))
    matches.sort(key=lambda item: (-item[0], item[1]["id"]))
    return [item[1] for item in matches[:limit]]
