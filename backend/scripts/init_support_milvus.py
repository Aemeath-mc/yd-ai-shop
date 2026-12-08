import sys
import argparse
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.service.support_rag_service import collection_check


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument('--check', action='store_true')
    parser.add_argument('--create-if-missing', action='store_true')
    arguments = parser.parse_args()
    collection_check(create=arguments.create_if_missing)
    print("客服 Milvus 集合已核验或创建")
