"""
즐겨찾기 관리 페이지 - 정류장 클릭 시 도착 정보 바로 표시
"""

import streamlit as st
from frontend.utils.api_client import api_client

st.set_page_config(page_title="⭐ 즐겨찾기", page_icon="⭐", layout="wide")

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
.stop-card {
    border:1px solid #e0e0e0; border-radius:10px;
    padding:12px 16px; margin-bottom:8px;
    background:white; cursor:pointer;
    transition: box-shadow 0.2s;
}
.stop-card:hover { box-shadow: 0 2px 8px rgba(0,0,0,0.12); }
.stop-card-selected {
    border:2px solid #1a73e8; border-radius:10px;
    padding:12px 16px; margin-bottom:8px;
    background:#e8f0fe;
}
</style>
""", unsafe_allow_html=True)


def render_arrival(station_id: str, station_name: str):
    """도착 정보 패널 렌더링"""
    st.subheader(f"🚏 {station_name}")
    st.caption(f"정류장 ID: `{station_id}`")

    with st.spinner("실시간 도착 정보 불러오는 중..."):
        result = api_client.get_bus_arrival(station_id)

    if not result["ok"]:
        st.error(f"❌ {result['error']}")
        return

    payload   = result["data"]
    if not payload.get("success"):
        st.warning(f"⚠️ {payload.get('message', '도착 정보 없음')}")
        return

    data_list = payload.get("data", [])
    queried   = payload.get("queried_at", "")

    if not data_list:
        st.info("🚌 현재 도착 예정 버스가 없습니다.")
    else:
        st.success(f"🚌 {len(data_list)}개 노선 운행 중")
        st.caption(f"조회 시각: {queried}")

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
            </div>
            """, unsafe_allow_html=True)

    col1, col2 = st.columns(2)
    with col1:
        if st.button("🔄 새로고침", use_container_width=True, key="refresh_btn"):
            st.rerun()
    with col2:
        if st.button("✖ 닫기", use_container_width=True, key="close_btn"):
            st.session_state.pop("fav_selected_id", None)
            st.session_state.pop("fav_selected_name", None)
            st.rerun()


def main():
    st.title("⭐ 즐겨찾기 정류장")
    st.caption("정류장을 클릭하면 실시간 버스 도착 정보를 확인할 수 있습니다.")
    st.divider()

    result = api_client.get_favorites()
    if not result["ok"]:
        st.error(f"불러오기 실패: {result['error']}")
        return

    favorites = result["data"].get("data", [])

    if not favorites:
        st.info("등록된 즐겨찾기가 없습니다.\n\n지도에서 정류장을 클릭하고 ⭐ 버튼으로 추가하세요.")
        return

    selected_id   = st.session_state.get("fav_selected_id")
    selected_name = st.session_state.get("fav_selected_name", "")

    # ── 레이아웃: 즐겨찾기 목록(왼쪽) + 도착정보(오른쪽) ─────────
    left_col, right_col = st.columns([4, 6])

    with left_col:
        st.subheader(f"📋 등록된 정류장 ({len(favorites)}개)")

        for fav in favorites:
            sid   = fav.get("station_id", "")
            sname = fav.get("station_name") or sid
            is_sel = (sid == selected_id)

            # 선택된 정류장 강조 표시
            card_style = "stop-card-selected" if is_sel else "stop-card"
            icon       = "📍" if is_sel else "🚏"

            col_btn, col_del = st.columns([5, 1])
            with col_btn:
                if st.button(
                    f"{icon} {sname}\n`{sid}`",
                    key=f"sel_{sid}",
                    use_container_width=True,
                    type="primary" if is_sel else "secondary",
                ):
                    st.session_state["fav_selected_id"]   = sid
                    st.session_state["fav_selected_name"] = sname
                    st.rerun()
            with col_del:
                if st.button("🗑️", key=f"del_{sid}", help="즐겨찾기에서 삭제"):
                    r = api_client.delete_favorite(sid)
                    if r["ok"]:
                        # 삭제된 정류장이 선택 중이었으면 초기화
                        if selected_id == sid:
                            st.session_state.pop("fav_selected_id", None)
                            st.session_state.pop("fav_selected_name", None)
                        st.toast(f"'{sname}' 삭제되었습니다.")
                        st.rerun()
                    else:
                        st.error(r["error"])

    with right_col:
        if selected_id:
            render_arrival(selected_id, selected_name)
        else:
            st.markdown("""
            <div style="
                text-align:center; padding:60px 20px;
                color:#999; border:2px dashed #ddd;
                border-radius:16px; margin-top:20px;
            ">
                <div style="font-size:3em">🚏</div>
                <div style="font-size:1.1em; margin-top:12px;">
                    왼쪽 목록에서 정류장을 클릭하면<br>
                    실시간 버스 도착 정보가 여기에 표시됩니다.
                </div>
            </div>
            """, unsafe_allow_html=True)


if __name__ == "__main__":
    main()
