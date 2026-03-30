"""
전국버스정류장위치정보 CSV 로더
광주광역시 정류장만 필터링
"""

import logging
from pathlib import Path

import pandas as pd

logger = logging.getLogger(__name__)

CSV_PATH = Path("data/bus_stops.csv")

GJ_NODE_PREFIX = ("GJB",)
GJ_LAT_MIN, GJ_LAT_MAX = 35.05, 35.30
GJ_LON_MIN, GJ_LON_MAX = 126.70, 127.00

COLUMN_CANDIDATES = {
    "nodeId":   ["정류장번호", "정류소ID", "node_id", "nodeid", "BSTP_ID", "정류소번호", "NODE_ID"],
    "nodeName": ["정류장명",   "정류소명", "node_name", "nodenm", "정류소명칭", "NODE_NM"],
    "gpsLati":  ["위도", "Y좌표", "lat", "latitude", "GPS_Y", "WGS84위도", "LAT"],
    "gpsLong":  ["경도", "X좌표", "lon", "longitude", "GPS_X", "WGS84경도", "LON"],
    "cityName": ["지자체명", "시도명", "관할지자체", "도시명", "광역시도명", "도시코드명", "CITY_NM", "관리도시명"],
}


def _detect_col(df_cols: list[str], candidates: list[str]) -> str | None:
    # 공백 제거 후 비교
    col_stripped = {c.strip().lower(): c for c in df_cols}
    for cand in candidates:
        if cand in df_cols:
            return cand
        if cand.lower() in col_stripped:
            return col_stripped[cand.lower()]
    return None


def load_gwangju_stops(search_nm: str = "") -> dict:
    if not CSV_PATH.exists():
        return {"ok": False, "error": f"CSV 파일 없음: {CSV_PATH}"}

    # ── CSV 읽기 + 컬럼명 공백 제거 ──────────────────────────────
    df = None
    for enc in ["utf-8-sig", "utf-8", "cp949", "euc-kr"]:
        try:
            df = pd.read_csv(CSV_PATH, encoding=enc, dtype=str, low_memory=False)
            # 컬럼명 앞뒤 공백 제거 (핵심 수정)
            df.columns = df.columns.str.strip()
            logger.info(f"[CSV] 인코딩={enc}, 전체={len(df)}행, 컬럼={list(df.columns)}")
            break
        except UnicodeDecodeError:
            continue
        except Exception as e:
            return {"ok": False, "error": f"CSV 읽기 실패: {e}"}

    if df is None:
        return {"ok": False, "error": "CSV 인코딩 감지 실패"}

    # ── 컬럼 감지 ─────────────────────────────────────────────────
    col_map = {}
    for key, candidates in COLUMN_CANDIDATES.items():
        detected = _detect_col(list(df.columns), candidates)
        if detected:
            col_map[key] = detected
    logger.info(f"[CSV] 컬럼 매핑: {col_map}")

    if "gpsLati" not in col_map or "gpsLong" not in col_map:
        return {"ok": False, "error": f"위도/경도 컬럼 없음. 실제 컬럼: {list(df.columns)}"}

    lat_col = col_map["gpsLati"]
    lon_col = col_map["gpsLong"]

    # ── 값 공백 제거 + 숫자 변환 ──────────────────────────────────
    df[lat_col] = df[lat_col].str.strip()
    df[lon_col] = df[lon_col].str.strip()
    df[lat_col] = pd.to_numeric(df[lat_col], errors="coerce")
    df[lon_col] = pd.to_numeric(df[lon_col], errors="coerce")
    df = df.dropna(subset=[lat_col, lon_col])
    df = df[(df[lat_col] != 0) & (df[lon_col] != 0)]

    before = len(df)

    # ── 1순위: nodeId GJB 접두어 필터 ────────────────────────────
    if "nodeId" in col_map:
        node_col = col_map["nodeId"]
        mask_gjb = df[node_col].str.strip().str.upper().str.startswith(GJ_NODE_PREFIX, na=False)
        df_gjb   = df[mask_gjb]
        logger.info(f"[CSV] GJB 접두어 필터: {before} → {len(df_gjb)}행")

        if len(df_gjb) >= 10:
            df = df_gjb
        else:
            logger.warning("[CSV] GJB 결과 부족 → 좌표 필터로 전환")
            df = df[
                df[lat_col].between(GJ_LAT_MIN, GJ_LAT_MAX) &
                df[lon_col].between(GJ_LON_MIN, GJ_LON_MAX)
            ]
    else:
        df = df[
            df[lat_col].between(GJ_LAT_MIN, GJ_LAT_MAX) &
            df[lon_col].between(GJ_LON_MIN, GJ_LON_MAX)
        ]

    # ── 2순위: 좌표 범위로 최종 검증 ─────────────────────────────
    df = df[
        df[lat_col].between(GJ_LAT_MIN, GJ_LAT_MAX) &
        df[lon_col].between(GJ_LON_MIN, GJ_LON_MAX)
    ]
    logger.info(f"[CSV] 좌표 검증 후: {len(df)}행")

    # ── 이름 검색 ─────────────────────────────────────────────────
    if search_nm and "nodeName" in col_map:
        df = df[df[col_map["nodeName"]].str.contains(search_nm, na=False)]

    # ── 결과 변환 ─────────────────────────────────────────────────
    items = []
    for _, row in df.iterrows():
        items.append({
            "nodeId":   str(row[col_map["nodeId"]]).strip() if "nodeId" in col_map else "",
            "nodeName": str(row[col_map["nodeName"]]).strip() if "nodeName" in col_map else "",
            "nodeNo":   str(row[col_map["nodeId"]]).strip() if "nodeId" in col_map else "",
            "gpsLati":  float(row[lat_col]),
            "gpsLong":  float(row[lon_col]),
        })

    logger.info(f"[CSV] 최종 반환: {len(items)}개 광주 정류장")
    return {"ok": True, "items": items, "total": len(items)}
