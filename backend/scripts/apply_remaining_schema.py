import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.db.postgres import engine


if __name__ == "__main__":
    with engine.begin() as connection:
        connection.exec_driver_sql(Path(__file__).with_name("remaining_schema.sql").read_text(encoding="utf-8"))
    print("categories, goods, regions 和订单明细迁移完成")
