from __future__ import annotations

from typing import Any, Dict, List, Optional

from qdrant_client.models import FieldCondition, Filter, MatchValue

from app.core.config import settings
from app.core.qdrant import get_qdrant_client
from app.services.ingestion.embedding_service import embed_texts


def _build_filter(
    filters: Optional[Dict[str, Any]] = None,
    source_type: str | None = None,
    source_subtype: str | None = None,
) -> Filter | None:
    must_conditions = []

    if source_type:
        must_conditions.append(
            FieldCondition(
                key="source_type",
                match=MatchValue(value=str(source_type)),
            )
        )

    if source_subtype:
        must_conditions.append(
            FieldCondition(
                key="source_subtype",
                match=MatchValue(value=str(source_subtype)),
            )
        )

    filters = filters or {}
    for key, value in filters.items():
        if value is None or value == "":
            continue

        must_conditions.append(
            FieldCondition(
                key=key,
                match=MatchValue(value=str(value)),
            )
        )

    if not must_conditions:
        return None

    return Filter(must=must_conditions)


def _normalize_point(point: Any, score: float = 0.0) -> Dict[str, Any]:
    payload = getattr(point, "payload", None) or {}

    point_score = getattr(point, "score", None)
    if point_score is None:
        point_score = score

    return {
        "score": float(point_score or 0.0),
        "point_id": str(getattr(point, "id", "")),
        "chunk_id": payload.get("chunk_id"),
        "source_type": payload.get("source_type"),
        "source_subtype": payload.get("source_subtype"),
        "source_id": payload.get("source_id"),
        "title": payload.get("title") or payload.get("meeting_title"),
        "tdoc_id": payload.get("tdoc_id"),
        "agenda_item": payload.get("agenda_item"),
        "meeting_id": payload.get("meeting_id"),
        "speaker_labels": payload.get("speaker_labels"),
        "start_ms": payload.get("start_ms"),
        "end_ms": payload.get("end_ms"),
        "text": payload.get("text"),
        "payload": payload,
    }


def _extract_query_points_result(response: Any) -> List[Any]:
    """
    兼容 qdrant-client 不同版本：
    - 新版 query_points 可能返回对象，points 在 response.points
    - 有些版本可能直接返回 list
    """
    if response is None:
        return []

    if isinstance(response, list):
        return response

    points = getattr(response, "points", None)
    if points is not None:
        return list(points)

    result = getattr(response, "result", None)
    if isinstance(result, list):
        return result

    return []


def _vector_search_once(
    query: str,
    top_k: int = 5,
    filters: Optional[Dict[str, Any]] = None,
    source_type: str | None = None,
    source_subtype: str | None = None,
) -> List[Dict[str, Any]]:
    query = (query or "").strip()
    if not query:
        return []

    client = get_qdrant_client()
    query_vector = embed_texts([query])[0]
    query_filter = _build_filter(filters, source_type, source_subtype)

    # 优先兼容新版 query_points。Qdrant 官方也把 Query Points 作为统一查询接口。:contentReference[oaicite:2]{index=2}
    if hasattr(client, "query_points"):
        try:
            response = client.query_points(
                collection_name=settings.qdrant_collection,
                query=query_vector,
                query_filter=query_filter,
                limit=top_k,
                with_payload=True,
                with_vectors=False,
            )
            points = _extract_query_points_result(response)
            normalized = [_normalize_point(point) for point in points]
            normalized = [item for item in normalized if item.get("text")]
            if normalized:
                return normalized
        except TypeError:
            # 某些版本参数名不是 query_filter，继续走老 search
            pass
        except Exception as exc:
            print(f"[retrieval] query_points failed: {exc}")

    # 兼容旧版 search
    if hasattr(client, "search"):
        try:
            points = client.search(
                collection_name=settings.qdrant_collection,
                query_vector=query_vector,
                query_filter=query_filter,
                limit=top_k,
                with_payload=True,
                with_vectors=False,
            )
            normalized = [_normalize_point(point) for point in points]
            normalized = [item for item in normalized if item.get("text")]
            if normalized:
                return normalized
        except Exception as exc:
            print(f"[retrieval] vector search failed: {exc}")

    return []


def _payload_scroll_once(
    top_k: int = 5,
    filters: Optional[Dict[str, Any]] = None,
    source_type: str | None = None,
    source_subtype: str | None = None,
) -> List[Dict[str, Any]]:
    """
    云端兜底检索：
    你已经验证 scroll agenda_item=6.6 可以 matched=12，
    所以 QA 不能只依赖向量 search。
    """
    query_filter = _build_filter(filters, source_type, source_subtype)
    if query_filter is None:
        return []

    client = get_qdrant_client()

    try:
        records, _ = client.scroll(
            collection_name=settings.qdrant_collection,
            scroll_filter=query_filter,
            limit=top_k,
            with_payload=True,
            with_vectors=False,
        )
    except Exception as exc:
        print(f"[retrieval] payload scroll failed: {exc}")
        return []

    normalized = [_normalize_point(point, score=0.01) for point in records]
    normalized = [item for item in normalized if item.get("text")]
    return normalized


def _deduplicate_and_sort(
    items: List[Dict[str, Any]],
    top_k: int,
) -> List[Dict[str, Any]]:
    seen = set()
    deduped: List[Dict[str, Any]] = []

    for item in sorted(items, key=lambda x: x.get("score", 0), reverse=True):
        key = (
            item.get("chunk_id")
            or item.get("point_id")
            or f"{item.get('source_type')}:{item.get('source_id')}:{item.get('source_subtype')}:{item.get('text')}"
        )

        if key in seen:
            continue

        seen.add(key)
        deduped.append(item)

    return deduped[:top_k]


def _search_with_fallback(
    query: str,
    top_k: int,
    filters: Optional[Dict[str, Any]],
    source_type: str | None = None,
    source_subtype: str | None = None,
) -> List[Dict[str, Any]]:
    # 1. 精确 source_type + filter 向量检索
    items = _vector_search_once(
        query=query,
        top_k=top_k,
        filters=filters,
        source_type=source_type,
        source_subtype=source_subtype,
    )
    items = _deduplicate_and_sort(items, top_k)
    if items:
        print(f"[retrieval] vector hit: source_type={source_type}, filters={filters}, count={len(items)}")
        return items

    # 2. 精确 source_type + filter payload scroll
    items = _payload_scroll_once(
        top_k=top_k,
        filters=filters,
        source_type=source_type,
        source_subtype=source_subtype,
    )
    items = _deduplicate_and_sort(items, top_k)
    if items:
        print(f"[retrieval] scroll hit: source_type={source_type}, filters={filters}, count={len(items)}")
        return items

    # 3. 去掉 source_type，只按 filters 搜。这个对云端已有数据很关键。
    if filters and source_type:
        items = _vector_search_once(
            query=query,
            top_k=top_k,
            filters=filters,
            source_type=None,
            source_subtype=None,
        )
        items = _deduplicate_and_sort(items, top_k)
        if items:
            print(f"[retrieval] relaxed vector hit: filters={filters}, count={len(items)}")
            return items

        items = _payload_scroll_once(
            top_k=top_k,
            filters=filters,
            source_type=None,
            source_subtype=None,
        )
        items = _deduplicate_and_sort(items, top_k)
        if items:
            print(f"[retrieval] relaxed scroll hit: filters={filters}, count={len(items)}")
            return items

    return []


def search_documents(
    query: str,
    top_k: int = 5,
    filters: Optional[Dict[str, Any]] = None,
) -> List[Dict[str, Any]]:
    return _search_with_fallback(
        query=query,
        top_k=top_k,
        filters=filters,
        source_type="document",
    )


def search_meetings(
    query: str,
    top_k: int = 5,
    filters: Optional[Dict[str, Any]] = None,
) -> List[Dict[str, Any]]:
    items = _search_with_fallback(
        query=query,
        top_k=top_k,
        filters=filters,
        source_type="meeting",
    )

    if items:
        return items

    return _search_with_fallback(
        query=query,
        top_k=top_k,
        filters=filters,
        source_type="report",
        source_subtype="meeting_summary",
    )


def search_reports(
    query: str,
    top_k: int = 5,
    filters: Optional[Dict[str, Any]] = None,
    source_subtype: str | None = None,
) -> List[Dict[str, Any]]:
    return _search_with_fallback(
        query=query,
        top_k=top_k,
        filters=filters,
        source_type="report",
        source_subtype=source_subtype,
    )


def search_all(
    query: str,
    top_k: int = 8,
    filters: Optional[Dict[str, Any]] = None,
    source_types: Optional[List[str]] = None,
) -> List[Dict[str, Any]]:
    source_types = source_types or ["document", "meeting", "report"]
    merged: List[Dict[str, Any]] = []

    # 第一轮：按指定 source_type 搜
    for source_type in source_types:
        merged.extend(
            _search_with_fallback(
                query=query,
                top_k=top_k,
                filters=filters,
                source_type=source_type,
            )
        )

    merged = _deduplicate_and_sort(merged, top_k)
    if merged:
        return merged

    # 第二轮：只按 filters 搜，不限制 source_type
    if filters:
        merged.extend(
            _search_with_fallback(
                query=query,
                top_k=top_k,
                filters=filters,
                source_type=None,
                source_subtype=None,
            )
        )
        merged = _deduplicate_and_sort(merged, top_k)
        if merged:
            return merged

    # 第三轮：完全无过滤向量检索兜底
    items = _vector_search_once(
        query=query,
        top_k=top_k,
        filters=None,
        source_type=None,
        source_subtype=None,
    )
    return _deduplicate_and_sort(items, top_k)