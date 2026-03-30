"""
메인 화면 - 광주 버스 정류장 인터랙티브 지도
"""

import folium
from folium.plugins import MarkerCluster
import streamlit as st
from streamlit_folium import st_folium

from frontend.utils.api_client import api_client

st.set_page_config(
    page_title="🚌 광주 버스 도착 정보",
    page_icon="🚌",
    layout="wide",
    initial_sidebar_state="expanded",
)

st.markdown("""
<style>
.arrival-card {
    border:1px solid #e0e0e0; border-radius:12px;
    padding:14px 18px; margin-bottom:10px; background:#f8f9fa;
}
.route-badge {
    display:inline-block; color:white; border-radius:8px;
    padding:3px 12px; font-weight:bold; font-size:1.05em;
}
.source-badge {
    display:inline-block; font-size:0.75em; padding:2px 8px;
    border-radius:4px; margin-left:8px; color:white;
}
</style>
""", unsafe_allow_html=True)

GJ_LAT = 35.1595
GJ_LON  = 126.8526
SOURCE_LABEL = {
    "csv":    ("📄 CSV",   "#2e7d32"),
    "cache":  ("⚡ 캐시",  "#6a1b9a"),
    "api":    ("🌐 API",   "#1565c0"),
    "static": ("📌 기본",  "#757575"),
}


def render_sidebar():
    with st.sidebar:
        st.title("🚌 광주 버스 도착 정보")
        st.caption("공공데이터포털 TAGO API")
        st.divider()

        st.page_link("app.py",               label="🗺️ 지도 홈")
        st.page_link("pages/bus_arrival.py", label="🔍 정류장 ID 검색")
        st.page_link("pages/favorites.py",   label="⭐ 즐겨찾기")
        st.divider()

        st.subheader("🔎 정류장 검색")
        search_nm  = st.text_input("정류장 이름", placeholder="예) 금남로, 상무, 광주역")
        search_btn = st.button("검색", use_container_width=True, type="primary")
        if st.button("전체 보기", use_container_width=True):
            st.session_state.pop("last_search", None)
            st.cache_data.clear()
            st.rerun()

        st.divider()
        if api_client.health_check():
            st.success("✅ 백엔드 정상")
        else:
            st.error("❌ 백엔드 오프라인")

        st.divider()
        st.caption("🔄 정류장 캐시")
        st.caption("정류장 정보는 24시간 DB에 캐시됩니다.")
        if st.button("🔄 캐시 새로고침", use_container_width=True):
            with st.spinner("API에서 새로 불러오는 중... (약 20초)"):
                api_client.get_bus_stops(refresh=True)
            st.cache_data.clear()
            st.success("완료!")
            st.rerun()

    return search_nm if search_btn else st.session_state.get("last_search", "")


@st.cache_data(ttl=86400)  # 24시간 캐시
def load_stops(node_nm: str = "") -> tuple[list[dict], str]:
    result = api_client.get_bus_stops(node_nm=node_nm)
    if result["ok"] and result["data"].get("success"):
        data   = result["data"]
        return data.get("data", []), data.get("source", "static")
    return [], "static"


def build_map(stops: list[dict], selected_id: str = None) -> folium.Map:
    m       = folium.Map(location=[GJ_LAT, GJ_LON], zoom_start=13, tiles="CartoDB positron")
    cluster = MarkerCluster(
        options={"maxClusterRadius": 40, "disableClusteringAtZoom": 16}
    ).add_to(m)

    for stop in stops:
        lat, lon = stop.get("gpsLati", 0), stop.get("gpsLong", 0)
        if not lat or not lon:
            continue
        node_id   = stop.get("nodeId", "")
        node_name = stop.get("nodeName", "")
        is_sel    = (node_id == selected_id)

        popup_html = f"""
        <div style="font-family:sans-serif;min-width:180px;padding:4px">
            <b style="font-size:15px">🚏 {node_name}</b><br>
            <span style="color:#1a73e8;font-size:12px">ID: {node_id}</span>
        </div>"""

        if is_sel:
            folium.CircleMarker(
                location=[lat, lon], radius=12,
                color="#d93025", fill=True, fill_color="#ff6b6b",
                fill_opacity=0.9, weight=3,
                popup=folium.Popup(popup_html, max_width=230),
                tooltip=f"🚏 {node_name} ({node_id})",
            ).add_to(m)
        else:
            folium.CircleMarker(
                location=[lat, lon], radius=6,
                color="#1a73e8", fill=True, fill_color="#4a90e2",
                fill_opacity=0.85, weight=2,
                popup=folium.Popup(popup_html, max_width=230),
                tooltip=f"🚏 {node_name} ({node_id})",
            ).add_to(cluster)
    return m


def render_arrival_panel(station_id: str, station_name: str):
    st.subheader(f"🚏 {station_name}")
    st.caption(f"정류장 ID: `{station_id}`")

    with st.spinner("실시간 도착 정보 불러오는 중..."):
        result = api_client.get_bus_arrival(station_id)

    if not result["ok"]:
        st.error(f"연결 오류: {result['error']}")
        return

    payload   = result["data"]
    if not payload.get("success"):
        st.warning(f"⚠️ {payload.get('message','도착 정보 없음')}")
        return

    data_list = payload.get("data", [])
    if not data_list:
        st.info("🚌 현재 도착 예정 버스가 없습니다.")
    else:
        st.success(f"🚌 {len(data_list)}개 노선 운행 중")
        st.caption(f"조회 시각: {payload.get('queried_at','')}")
        for item in data_list:
            arr_time = item.get("arrival_time")
            if arr_time is not None and arr_time <= 180:
                badge_color, urgency = "#d93025", "⚡ 곧 도착"
            elif arr_time is not None and arr_time <= 360:
                badge_color, urgency = "#f4a100", "🟡 잠시 후"
            else:
                badge_color, urgency = "#1e8e3e", "🟢 여유 있음"
            low   = "♿ 저상" if item.get("low_plate") else "🚌 일반"
            stops = item.get("remained_stop_count", "-")
            st.markdown(f"""
            <div class="arrival-card">
                <span class="route-badge" style="background:{badge_color}">
                    {item.get('route_no','?')}번
                </span>&nbsp;&nbsp;<b>{urgency}</b>
                <div style="margin-top:8px;font-size:1.1em;color:#1a73e8;font-weight:bold;">
                    ⏱ {item.get('arrival_time_str','정보없음')}
                </div>
                <div style="color:#555;font-size:0.9em;margin-top:4px;">
                    📍 {stops}개 정류장 전 &nbsp;|&nbsp; {low}
                </div>
            </div>""", unsafe_allow_html=True)

    st.divider()
    col1, col2 = st.columns(2)
    with col1:
        if st.button("🔄 새로고침", use_container_width=True):
            st.rerun()
    with col2:
        if st.button("⭐ 즐겨찾기", use_container_width=True):
            fav = api_client.add_favorite(station_id, station_name)
            st.toast("즐겨찾기 추가!" if fav["ok"] else fav["error"],
                     icon="⭐" if fav["ok"] else "❌")


def main():
    search_nm = render_sidebar()
    if search_nm:
        st.session_state["last_search"] = search_nm

    st.title("🗺️ 광주 버스 정류장 지도")
    st.caption("마커를 클릭하면 오른쪽에 실시간 버스 도착 정보가 표시됩니다.")

    with st.spinner("정류장 데이터 불러오는 중... (첫 실행 시 약 20초 소요)"):
        stops, source = load_stops(node_nm=search_nm)

    if not stops:
        st.error("❌ 정류장 정보를 불러올 수 없습니다.")
        return

    src_label, src_color = SOURCE_LABEL.get(source, ("📌 기본", "#757575"))
    st.markdown(
        f"📍 **{len(stops):,}개** 정류장 표시 중 "
        f"<span class='source-badge' style='background:{src_color}'>{src_label}</span>"
        f"{'&nbsp;&nbsp;(검색: ' + search_nm + ')' if search_nm else ''}",
        unsafe_allow_html=True,
    )

    selected_id   = st.session_state.get("selected_id")
    map_col, info_col = st.columns([6, 4])

    with map_col:
        map_data = st_folium(
            build_map(stops, selected_id=selected_id),
            width="100%", height=630,
            returned_objects=["last_object_clicked_tooltip"],
        )

    tooltip = map_data.get("last_object_clicked_tooltip") or ""
    if tooltip and "(" in tooltip:
        try:
            new_id   = tooltip.split("(")[-1].rstrip(")").strip()
            new_name = tooltip.split("(")[0].replace("🚏", "").strip()
            if new_id and new_id != selected_id:
                st.session_state["selected_id"]   = new_id
                st.session_state["selected_name"] = new_name
                st.rerun()
        except Exception:
            pass

    with info_col:
        if "selected_id" in st.session_state:
            render_arrival_panel(
                st.session_state["selected_id"],
                st.session_state.get("selected_name", st.session_state["selected_id"]),
            )
        else:
            st.info("👈 지도에서 정류장을 클릭하세요.")
            st.markdown("""
#### 사용 방법
1. 숫자 원(클러스터)을 클릭해 확대
2. 개별 마커 클릭 시 도착 정보 표시
3. ⭐ 버튼으로 즐겨찾기 추가
4. 사이드바에서 이름 검색 가능
            """)
            fav_res = api_client.get_favorites()
            if fav_res["ok"]:
                favs = fav_res["data"].get("data", [])
                if favs:
                    st.divider()
                    st.caption("⭐ 즐겨찾기")
                    for fav in favs:
                        label = fav.get("station_name") or fav["station_id"]
                        if st.button(f"🚏 {label}", key=f"fav_{fav['station_id']}", use_container_width=True):
                            st.session_state["selected_id"]   = fav["station_id"]
                            st.session_state["selected_name"] = label
                            st.rerun()


if __name__ == "__main__":
    main()
