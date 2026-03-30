import asyncio
import logging
import sqlite3

import aiosqlite
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from backend.config import settings
from backend.db import init_db_sync
from backend.routers import bus

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)-8s | %(name)s | %(message)s",
)
logger = logging.getLogger(__name__)

app = FastAPI(title="🚌 광주 버스 도착 정보 API", version="0.1.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:8501", "http://127.0.0.1:8501"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


async def _prefetch_stops():
    """서버 시작 시 백그라운드에서 정류장 캐시를 미리 채웁니다."""
    await asyncio.sleep(2)  # 서버 완전 기동 후 실행

    # 캐시가 이미 있으면 스킵
    try:
        async with aiosqlite.connect(settings.database_url) as db:
            db.row_factory = aiosqlite.Row
            cur = await db.execute("SELECT COUNT(*) FROM bus_stops")
            row = await cur.fetchone()
            count = row[0]
        if count > 0:
            logger.info(f"[prefetch] 캐시 이미 존재 ({count}개) → 스킵")
            return
    except Exception as e:
        logger.warning(f"[prefetch] 캐시 확인 실패: {e}")

    logger.info("[prefetch] 정류장 캐시 백그라운드 수집 시작...")
    try:
        import httpx
        async with httpx.AsyncClient(timeout=60) as client:
            r = await client.get(
                f"http://localhost:{settings.backend_port}/api/v1/bus/stops",
                params={"refresh": "true"},
            )
            data = r.json()
            logger.info(f"[prefetch] 완료: {data.get('total', 0)}개 캐시 저장")
    except Exception as e:
        logger.warning(f"[prefetch] 실패 (무시): {e}")


@app.on_event("startup")
async def startup():
    init_db_sync()
    asyncio.create_task(_prefetch_stops())
    logger.info(f"FastAPI 시작 → http://localhost:{settings.backend_port}/docs")


app.include_router(bus.router)


@app.get("/health", tags=["상태 확인"])
async def health():
    # 캐시 현황도 함께 반환
    try:
        async with aiosqlite.connect(settings.database_url) as db:
            cur = await db.execute("SELECT COUNT(*), MAX(cached_at) FROM bus_stops")
            row = await cur.fetchone()
            cached_count, cached_at = row[0], row[1]
    except Exception:
        cached_count, cached_at = 0, None

    return {
        "status": "ok",
        "version": "0.1.0",
        "stops_cached": cached_count,
        "cached_at": cached_at,
    }
