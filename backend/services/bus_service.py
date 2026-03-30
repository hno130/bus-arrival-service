import json
import logging
from typing import Optional

import aiosqlite
import requests

from backend.config import settings
from backend.models import ArrivalInfo, ArrivalListResponse

logger = logging.getLogger(__name__)

STOP_LIST_URL = "http://apis.data.go.kr/1613000/BusSttnInfoInqireService/getSttnNoList"


class BusService:
    def __init__(self, db: aiosqlite.Connection):
        self.db = db

    # ── 정류장 목록 조회 (지도용) ─────────────────────────────────
    def fetch_stops(self, node_nm: str = "", num_of_rows: int = 1000, page_no: int = 1) -> dict:
        # serviceKey는 URL에 직접 붙여 이중인코딩 방지
        url = (
            f"{STOP_LIST_URL}"
            f"?serviceKey={settings.bus_api_service_key}"
            f"&cityCode={settings.bus_city_code}"
            f"&_type=json"
            f"&numOfRows={num_of_rows}"
            f"&pageNo={page_no}"
        )
        if node_nm:
            url += f"&nodeNm={requests.utils.quote(node_nm)}"

        logger.info(f"[fetch_stops] 요청 URL: {url}")

        try:
            resp = requests.get(url, timeout=10)
            logger.info(f"[fetch_stops] 응답 코드: {resp.status_code}")
            logger.info(f"[fetch_stops] 응답 내용(앞 500자): {resp.text[:500]}")
            resp.raise_for_status()
        except requests.exceptions.Timeout:
            return {"ok": False, "error": "API 응답 시간 초과"}
        except Exception as e:
            return {"ok": False, "error": f"요청 실패: {e}"}

        try:
            data = resp.json()
        except Exception:
            return {"ok": False, "error": f"JSON 파싱 실패 (XML 응답 의심): {resp.text[:300]}"}

        try:
            header     = data["response"]["header"]
            result_code = header.get("resultCode", "")
            result_msg  = header.get("resultMsg", "")
            logger.info(f"[fetch_stops] API resultCode={result_code}, resultMsg={result_msg}")

            if result_code != "00":
                return {"ok": False, "error": f"API 오류 [{result_code}]: {result_msg}"}

            body  = data["response"]["body"]
            total = body.get("totalCount", 0)
            logger.info(f"[fetch_stops] totalCount={total}")

            if total == 0:
                return {"ok": True, "items": [], "total": 0}

            raw = body["items"]["item"]
            if isinstance(raw, dict):
                raw = [raw]

            items = [
                {
                    "nodeId":   i.get("nodeid"),
                    "nodeName": i.get("nodenm"),
                    "nodeNo":   i.get("nodeno"),
                    "gpsLati":  float(i.get("gpslati", 0)),
                    "gpsLong":  float(i.get("gpslong", 0)),
                }
                for i in raw
                if i.get("gpslati") and i.get("gpslong")
            ]
            return {"ok": True, "items": items, "total": total}

        except (KeyError, TypeError) as e:
            logger.error(f"[fetch_stops] 파싱 오류: {e} / 원문: {resp.text[:300]}")
            return {"ok": False, "error": f"응답 파싱 오류: {e}"}

    # ── 버스 도착 정보 조회 ───────────────────────────────────────
    def _fetch_arrival_from_api(self, node_id: str) -> dict:
        url = (
            f"{settings.bus_api_base_url}"
            f"?serviceKey={settings.bus_api_service_key}"
            f"&cityCode={settings.bus_city_code}"
            f"&nodeId={node_id}"
            f"&_type=json"
            f"&numOfRows=20"
            f"&pageNo=1"
        )
        logger.info(f"[fetch_arrival] 요청 URL: {url}")

        try:
            resp = requests.get(url, timeout=10)
            logger.info(f"[fetch_arrival] 응답 코드: {resp.status_code}")
            logger.info(f"[fetch_arrival] 응답 내용(앞 500자): {resp.text[:500]}")
            resp.raise_for_status()
        except requests.exceptions.Timeout:
            return {"ok": False, "error": "API 응답 시간 초과 (10초)"}
        except requests.exceptions.ConnectionError:
            return {"ok": False, "error": "공공데이터포털 서버에 연결할 수 없습니다."}
        except requests.exceptions.HTTPError as e:
            return {"ok": False, "error": f"HTTP 오류: {e}"}

        try:
            data = resp.json()
        except Exception:
            return {"ok": False, "error": f"JSON 파싱 실패: {resp.text[:200]}"}

        try:
            header = data["response"]["header"]
            if header.get("resultCode") != "00":
                return {"ok": False, "error": f"API 오류: {header.get('resultMsg')}"}

            body  = data["response"]["body"]
            total = body.get("totalCount", 0)
            if total == 0:
                return {"ok": True, "items": [], "node_name": None}

            raw = body["items"]["item"]
            if isinstance(raw, dict):
                raw = [raw]

            return {
                "ok":        True,
                "items":     raw,
                "node_name": raw[0].get("nodenm") if raw else None,
                "raw":       json.dumps(data, ensure_ascii=False),
            }
        except (KeyError, TypeError) as e:
            return {"ok": False, "error": f"응답 파싱 오류: {e}"}

    async def get_arrival_info(self, station_id: str) -> ArrivalListResponse:
        logger.info(f"[BusService] 도착 정보 조회 → {station_id}")
        result = self._fetch_arrival_from_api(station_id)

        if not result["ok"]:
            return ArrivalListResponse(success=False, message=result["error"], station_id=station_id, data=[])

        items     = result["items"]
        node_name = result.get("node_name")
        arrivals: list[ArrivalInfo] = []

        for item in items:
            arr_time = item.get("arrtime")
            if arr_time is not None:
                m, s = divmod(int(arr_time), 60)
                arr_str = f"{m}분 {s}초 후 도착" if m > 0 else f"{s}초 후 도착"
            else:
                arr_str = "정보 없음"

            arrivals.append(ArrivalInfo(
                route_id=item.get("routeid"),
                route_no=item.get("routeno"),
                arrival_time=arr_time,
                arrival_time_str=arr_str,
                low_plate=bool(item.get("lowplate", 0)),
                remained_stop_count=item.get("arrprevstationcnt"),
                vehicle_no=item.get("vehicletp"),
            ))

        await self._save_log(station_id, arrivals, result.get("raw", "{}"))
        return ArrivalListResponse(
            success=True,
            message=f"총 {len(arrivals)}개 노선 도착 정보 조회 성공",
            station_id=station_id,
            station_name=node_name,
            data=arrivals,
        )

    async def _save_log(self, station_id, arrivals, raw):
        try:
            for a in arrivals:
                await self.db.execute(
                    "INSERT INTO arrival_logs (station_id, route_id, route_no, arrival_time, raw_response) VALUES (?,?,?,?,?)",
                    (station_id, a.route_id, a.route_no, a.arrival_time, raw),
                )
        except Exception as e:
            logger.warning(f"이력 저장 실패: {e}")

    # ── 즐겨찾기 ─────────────────────────────────────────────────
    async def add_favorite(self, station_id, station_name, memo=None):
        try:
            await self.db.execute(
                "INSERT OR IGNORE INTO favorite_stops (station_id, station_name, memo) VALUES (?,?,?)",
                (station_id, station_name, memo),
            )
            return True
        except Exception as e:
            logger.error(f"즐겨찾기 추가 실패: {e}")
            return False

    async def get_favorites(self):
        cursor = await self.db.execute("SELECT * FROM favorite_stops ORDER BY created_at DESC")
        rows = await cursor.fetchall()
        return [dict(row) for row in rows]

    async def delete_favorite(self, station_id):
        try:
            await self.db.execute("DELETE FROM favorite_stops WHERE station_id = ?", (station_id,))
            return True
        except Exception as e:
            logger.error(f"즐겨찾기 삭제 실패: {e}")
            return False
