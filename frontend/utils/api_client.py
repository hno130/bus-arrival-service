import logging
import os
import requests
from dotenv import load_dotenv

load_dotenv()
logger = logging.getLogger(__name__)

BASE_URL       = f"http://{os.getenv('BACKEND_HOST','localhost')}:{os.getenv('BACKEND_PORT','8000')}"
TIMEOUT_SHORT  = 10   # 헬스체크, 도착정보 등
TIMEOUT_STOPS  = 60   # 정류장 목록 (첫 수집 시 오래 걸림)


class APIClient:
    def __init__(self):
        self.session = requests.Session()

    def _get(self, endpoint, params=None, timeout=TIMEOUT_SHORT):
        url = f"{BASE_URL}{endpoint}"
        try:
            r = self.session.get(url, params=params, timeout=timeout)
            r.raise_for_status()
            return {"ok": True, "data": r.json()}
        except requests.exceptions.ConnectionError:
            logger.error(f"[APIClient] 연결 실패 → {url}")
            return {"ok": False, "error": "백엔드 서버에 연결할 수 없습니다."}
        except requests.exceptions.Timeout:
            return {"ok": False, "error": f"요청 시간 초과 ({timeout}초)"}
        except Exception as e:
            return {"ok": False, "error": str(e)}

    def _post(self, endpoint, body=None):
        try:
            r = self.session.post(f"{BASE_URL}{endpoint}", json=body, timeout=TIMEOUT_SHORT)
            r.raise_for_status()
            return {"ok": True, "data": r.json()}
        except requests.exceptions.ConnectionError:
            return {"ok": False, "error": "백엔드 서버에 연결할 수 없습니다."}
        except Exception as e:
            return {"ok": False, "error": str(e)}

    def _delete(self, endpoint):
        try:
            r = self.session.delete(f"{BASE_URL}{endpoint}", timeout=TIMEOUT_SHORT)
            r.raise_for_status()
            return {"ok": True, "data": r.json()}
        except Exception as e:
            return {"ok": False, "error": str(e)}

    def health_check(self):
        r = self._get("/health")
        return r["ok"]

    def get_health_detail(self):
        return self._get("/health")

    def get_bus_stops(self, node_nm="", num_of_rows=9999, refresh=False):
        # 정류장 목록은 타임아웃을 넉넉하게
        return self._get(
            "/api/v1/bus/stops",
            params={"node_nm": node_nm, "refresh": str(refresh).lower()},
            timeout=TIMEOUT_STOPS,
        )

    def get_bus_arrival(self, station_id):
        return self._get("/api/v1/bus/arrival", params={"station_id": station_id})

    def get_favorites(self):
        return self._get("/api/v1/bus/favorites")

    def add_favorite(self, station_id, station_name=None, memo=None):
        return self._post("/api/v1/bus/favorites",
                          body={"station_id": station_id, "station_name": station_name, "memo": memo})

    def delete_favorite(self, station_id):
        return self._delete(f"/api/v1/bus/favorites/{station_id}")


api_client = APIClient()
