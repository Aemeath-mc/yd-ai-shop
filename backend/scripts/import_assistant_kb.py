import argparse
import json
import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.db.postgres import SessionLocal
from app.models.assistant import AssistantKnowledge
from app.models.goods import Goods
from app.service.assistant_kb_service import POLICY_PATTERN


def main():
    parser = argparse.ArgumentParser(description="导入有来源的商品知识JSON数组")
    parser.add_argument("path", type=Path)
    arguments = parser.parse_args()
    records = json.loads(arguments.path.read_text(encoding="utf-8-sig"))
    if not isinstance(records, list):
        raise ValueError("知识资料必须是JSON数组")
    with SessionLocal() as db:
        for record in records:
            if not all(isinstance(record.get(key), str) and record[key].strip() for key in ("id", "title", "source", "content")):
                raise ValueError("每条资料必须有id、title、source、content")
            if len(record["id"]) > 64 or len(record["title"]) > 200 or len(record["source"]) > 500 or len(record["content"]) > 10000:
                raise ValueError("知识字段长度超出限制")
            if POLICY_PATTERN.search(record["title"] + record["content"]):
                raise ValueError("导购知识库不导入售后政策资料")
            if record.get("goods_id") and db.get(Goods, record["goods_id"]) is None:
                raise ValueError("资料关联的商品不存在")
            row = db.get(AssistantKnowledge, record["id"]) or AssistantKnowledge(id=record["id"])
            for key in ("title", "source", "content", "goods_id"):
                setattr(row, key, record.get(key))
            row.enabled = True
            row.updated_at = datetime.utcnow()
            db.add(row)
        db.commit()
    print(f"已导入 {len(records)} 条有来源资料。")


if __name__ == "__main__":
    main()
