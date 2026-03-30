import logging
from datetime import datetime, timedelta

import aiosqlite
from fastapi import APIRouter, Depends, HTTPException, Query

from backend.db import get_db_dep
from backend.gwangju_stops import GWANGJU_STOPS
from backend.services.csv_loader import load_gwangju_stops
from backend.models import ArrivalListResponse, FavoriteListResponse, FavoriteStopCreate, BaseResponse
from backend.services.bus_service import BusService

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/v1/bus", tags=["버스 도착 정보"])

# 광주광역시 좌표 경계
GJ_LAT_MIN, GJ_LAT_MAX = 35.05, 35.25
GJ_LON_MIN, GJ_LON_MAX = 126.75, 127.00

# DB 캐시 유효 시간 (24시간)
CACHE_TTL_HOURS = 24


def _in_gwangju(stop: dict) -> bool:
    lat = stop.get("gpsLati", 0)
    lon = stop.get("gpsLong", 0)
    return GJ_LAT_MIN <= lat <= GJ_LAT_MAX and GJ_LON_MIN <= lon <= GJ_LON_MAX


async def _load_from_db(db: aiosqlite.Connection, node_nm: str = "") -> list[dict]:
    """DB 캐시에서 광주 정류장 조회"""
    if node_nm:
        cursor = await db.execute(
            "SELECT * FROM bus_stops WHERE node_name LIKE ? ORDER BY node_name",
            (f"%{node_nm}%",)
        )
    else:
        cursor = await db.execute("SELECT * FROM bus_stops ORDER BY node_name")
    rows = await cursor.fetchall()
    return [
        {
            "nodeId":   row["node_id"],
            "nodeName": row["node_name"],
            "nodeNo":   row["node_no"],
            "gpsLati":  row["gps_lati"],
            "gpsLong":  row["gps_long"],
        }
        for row in rows
    ]


async def _cache_to_db(db: aiosqlite.Connection, stops: list[dict]) -> None:
    """정류장 목록을 DB에 캐시 저장"""
    await db.execute("DELETE FROM bus_stops")
    await db.executemany(
        """INSERT OR REPLACE INTO bus_stops (node_id, node_name, node_no, gps_lati, gps_long)
           VALUES (?, ?, ?, ?, ?)""",
        [
            (s["nodeId"], s["nodeName"], s.get("nodeNo", ""),
             s["gpsLati"], s["gpsLong"])
            for s in stops
        ]
    )
    logger.info(f"[stops] DB 캐시 저장 완료: {len(stops)}개")


async def _is_cache_valid(db: aiosqlite.Connection) -> bool:
    """캐시가 유효한지 확인 (24시간 이내 & 데이터 존재)"""
    cursor = await db.execute(
        "SELECT COUNT(*), MIN(cached_at) FROM bus_stops"
    )
    row = await cursor.fetchone()
    count, cached_at = row[0], row[1]
    if count == 0 or not cached_at:
        return False
    try:
        cached_time = datetime.strptime(cached_at, "%Y-%m-%d %H:%M:%S")
        return datetime.now() - cached_time < timedelta(hours=CACHE_TTL_HOURS)
    except Exception:
        return False


@router.get("/stops", summary="광주 버스 정류장 목록")
async def get_bus_stops(
    node_nm: str = Query("", description="정류장 이름 검색어"),
    refresh: bool = Query(False, description="캐시 무시하고 새로 조회"),
    db: aiosqlite.Connection = Depends(get_db_dep),
):
    # ── 1순위: CSV ────────────────────────────────────────────────
    csv_result = load_gwangju_stops(search_nm=node_nm)
    if csv_result["ok"] and csv_result["total"] > 0:
        logger.info(f"[stops] CSV: {csv_result['total']}개")
        return {"success": True, "total": csv_result["total"],
                "data": csv_result["items"], "source": "csv"}

    # ── 2순위: DB 캐시 ────────────────────────────────────────────
    if not refresh and await _is_cache_valid(db):
        cached = await _load_from_db(db, node_nm)
        logger.info(f"[stops] DB 캐시 히트: {len(cached)}개")
        return {"success": True, "total": len(cached),
                "data": cached, "source": "cache"}

    # ── 3순위: 공공 API 전체 수집 → DB 저장 ──────────────────────
    logger.info("[stops] API에서 새로 수집 시작...")
    service   = BusService(db)
    all_items = []
    page      = 1
    while True:
        result = service.fetch_stops(node_nm="", num_of_rows=1000, page_no=page)
        if not result["ok"]:
            logger.warning(f"[stops] API 실패: {result['error']}")
            break
        items = result.get("items", [])
        all_items.extend(items)
        total = result.get("total", 0)
        logger.info(f"[stops] API 페이지{page}: {len(items)}개 (누적 {len(all_items)}/{total})")
        if len(all_items) >= total or len(items) == 0 or page >= 10:
            break
        page += 1

    if all_items:
        gj_items = [s for s in all_items if _in_gwangju(s)]
        logger.info(f"[stops] 광주 필터 후 {len(gj_items)}개")
        # DB에 캐시 저장
        await _cache_to_db(db, gj_items)
        # 이름 검색 적용
        if node_nm:
            gj_items = [s for s in gj_items if node_nm in s.get("nodeName", "")]
        return {"success": True, "total": len(gj_items),
                "data": gj_items, "source": "api"}

    # ── 4순위: 정적 데이터 폴백 ──────────────────────────────────
    logger.warning("[stops] 정적 데이터 사용")
    stops = GWANGJU_STOPS if not node_nm else [s for s in GWANGJU_STOPS if node_nm in s["nodeName"]]
    return {"success": True, "total": len(stops), "data": stops, "source": "static"}


@router.get("/arrival", response_model=ArrivalListResponse)
async def get_bus_arrival(
    station_id: str = Query(...),
    db: aiosqlite.Connection = Depends(get_db_dep),
):
    if not station_id.strip():
        raise HTTPException(status_code=400, detail="station_id는 필수입니다.")
    return await BusService(db).get_arrival_info(station_id.strip())


@router.get("/favorites", response_model=FavoriteListResponse)
async def list_favorites(db: aiosqlite.Connection = Depends(get_db_dep)):
    return FavoriteListResponse(data=await BusService(db).get_favorites())


@router.post("/favorites", response_model=BaseResponse)
async def add_favorite(body: FavoriteStopCreate, db: aiosqlite.Connection = Depends(get_db_dep)):
    ok = await BusService(db).add_favorite(body.station_id, body.station_name, body.memo)
    if not ok:
        raise HTTPException(status_code=500, detail="즐겨찾기 추가 실패")
    return BaseResponse(message="즐겨찾기에 추가되었습니다.")


@router.delete("/favorites/{station_id}", response_model=BaseResponse)
async def delete_favorite(station_id: str, db: aiosqlite.Connection = Depends(get_db_dep)):
    ok = await BusService(db).delete_favorite(station_id)
    if not ok:
        raise HTTPException(status_code=500, detail="즐겨찾기 삭제 실패")
    return BaseResponse(message="즐겨찾기에서 삭제되었습니다.")
