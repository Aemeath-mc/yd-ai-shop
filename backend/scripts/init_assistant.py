import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.agents.shopping_guide import guide_checkpointer
from app.db.postgres import Base, engine
from app.models.assistant import AssistantCheckoutDraft, AssistantKnowledge, AssistantOperation, AssistantSession


def main():
    tables = [model.__table__ for model in (AssistantSession, AssistantOperation, AssistantCheckoutDraft, AssistantKnowledge)]
    Base.metadata.create_all(engine, tables=tables)
    with guide_checkpointer() as saver:
        saver.setup()
    print("导购业务表与对话持久化表初始化完成；未修改原有业务数据。")


if __name__ == "__main__":
    main()
