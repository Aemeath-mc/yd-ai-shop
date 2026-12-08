import math
from datetime import datetime
from functools import lru_cache

import httpx
from pymilvus import DataType, MilvusClient

from app.models.support_knowledge import SupportChunk, SupportDocument, SupportVersion
from app.utils import support_config as config


class EmbeddingConfigError(RuntimeError):
    pass


@lru_cache(maxsize=1)
def milvus():
    return MilvusClient(uri=config.MILVUS_URI, token=config.MILVUS_TOKEN, db_name=config.MILVUS_DB, timeout=12)


def collection_check(create=False):
    client = milvus()
    if not client.has_collection(config.COLLECTION):
        if not create:
            raise RuntimeError("客服向量集合尚未初始化")
        schema = MilvusClient.create_schema(auto_id=False, enable_dynamic_field=False, description=config.FINGERPRINT)
        schema.add_field("chunk_id", DataType.VARCHAR, is_primary=True, max_length=64)
        schema.add_field("embedding", DataType.FLOAT_VECTOR, dim=config.DIM)
        for name, length in (("document_id", 64), ("version_id", 64), ("domain", 32), ("category", 256),
                             ("scope_key", 512), ("text", 16000), ("source_title", 1024)):
            schema.add_field(name, DataType.VARCHAR, max_length=length)
        indexes = client.prepare_index_params()
        indexes.add_index("embedding", index_type="HNSW", metric_type="COSINE", params={"M": 16, "efConstruction": 128})
        client.create_collection(config.COLLECTION, schema=schema, index_params=indexes, consistency_level="Strong")
    description = client.describe_collection(config.COLLECTION)
    vector = next((field for field in description["fields"] if field["name"] == "embedding"), {})
    if int(vector.get("params", {}).get("dim", 0)) != config.DIM or description.get("description") != config.FINGERPRINT:
        raise RuntimeError("客服集合模型指纹或维度不一致，需新建集合，禁止覆盖已有数据")
    client.load_collection(config.COLLECTION)
    return description


def embeddings(texts):
    if not config.DASHSCOPE_API_KEY:
        raise EmbeddingConfigError("未配置文本向量模型密钥，请配置后重启服务并重试。")
    vectors = []
    for start in range(0, len(texts), 10):
        batch = texts[start:start + 10]
        response = httpx.post(config.DASHSCOPE_BASE_URL + "/embeddings", timeout=12,
                              headers={"Authorization": "Bearer " + config.DASHSCOPE_API_KEY},
                              json={"model": config.EMBEDDING_MODEL, "input": batch, "dimensions": config.DIM,
                                    "encoding_format": "float"})
        if response.status_code != 200:
            try:
                code = response.json()["error"]["code"]
            except (ValueError, KeyError, TypeError):
                code = None
            if code == "AllocationQuota.FreeTierOnly":
                raise EmbeddingConfigError("通义向量模型免费额度已用尽；原文已保留，恢复额度后可重试。")
            if response.status_code == 401:
                raise EmbeddingConfigError("通义向量模型认证失败，请检查后端密钥后重试。")
            raise RuntimeError(f"文本向量服务请求失败（HTTP {response.status_code}）")
        data = sorted(response.json().get("data", []), key=lambda item: item["index"])
        if len(data) != len(batch):
            raise RuntimeError("文本向量返回数量异常")
        for item in data:
            vector = item["embedding"]
            if len(vector) != config.DIM or not all(math.isfinite(value) for value in vector) or not any(vector):
                raise ValueError("文本向量维度或数值异常")
            vectors.append(vector)
    return vectors


def usable(document, version, now=None):
    now = now or datetime.utcnow()
    return bool(document and version and document.enabled and not document.deleted_at
                and document.active_version_id == version.id and version.review_status == "published"
                and version.index_status == "ready" and version.model_fingerprint == config.FINGERPRINT
                and (not version.valid_from or version.valid_from <= now) and (not version.valid_to or version.valid_to > now))


def search(db, question, version_id=None, scope_key="all"):
    if version_id:
        version = db.get(SupportVersion, version_id)
        if not version or version.index_status != "ready":
            raise ValueError("该草稿版本尚未完成索引")
    import json
    expression = 'domain == "customer_service"'
    if version_id:
        expression += " and version_id == " + json.dumps(version_id)
    eligible = []
    if not version_id:
        for document in db.query(SupportDocument).filter(SupportDocument.enabled.is_(True), SupportDocument.deleted_at.is_(None),
                                                         SupportDocument.scope_key.in_(["all", scope_key])).all():
            version = db.get(SupportVersion, document.active_version_id) if document.active_version_id else None
            if usable(document, version):
                eligible.append(version.id)
        if not eligible:
            return []
        expression += " and version_id in " + json.dumps(eligible)
    collection_check()
    vector = embeddings([question])[0]
    hits = milvus().search(config.COLLECTION, data=[vector], limit=80,
                           filter=expression,
                           search_params={"metric_type": "COSINE", "params": {"ef": 96}},
                           output_fields=["version_id"], consistency_level="Strong")[0]
    selected = []
    for hit in hits:
        chunk = db.get(SupportChunk, str(hit.get("chunk_id") or hit.get("id") or hit.get("entity", {}).get("chunk_id")))
        version = db.get(SupportVersion, chunk.version_id) if chunk else None
        document = db.get(SupportDocument, version.document_id) if version else None
        if not document or document.deleted_at:
            continue
        if version_id:
            if version.id != version_id:
                continue
        elif not usable(document, version) or document.scope_key not in {"all", scope_key}:
            continue
        if float(hit["distance"]) < 0.25:
            continue
        selected.append({"chunk_id": chunk.id, "document_id": document.id, "version_id": version.id,
                         "revision": document.revision, "title": document.title, "version": version.version_no,
                         "content": chunk.content, "page": chunk.page, "score": float(hit["distance"]),
                         "source": version.source})
        if len(selected) == 5:
            break
    return selected


def references_valid(db, refs):
    for reference in sorted(refs, key=lambda item: item["document_id"]):
        document = db.query(SupportDocument).filter_by(id=reference["document_id"]).populate_existing().with_for_update().first()
        version = db.query(SupportVersion).filter_by(id=reference["version_id"]).populate_existing().first()
        if not usable(document, version) or document.revision != reference["revision"]:
            return False
    return True
