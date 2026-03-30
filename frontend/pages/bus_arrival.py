"""
버스 도착 정보 조회 페이지 (정류장 ID 직접 입력)
"""

import pandas as pd
import streamlit as st
from frontend.utils.api_client import api_client

st.set_page_config(page_title="버스 도착 정보", page_icon="🚌", layout="wide")


def main():
    st.title("🔍 정류장 ID로 조회")
    st.caption("정류장 ID를 직접 입력하여 버스 도착 정보를 확인합니다.")
    st.divider()

    col1, col2 = st.columns([4, 1])
    with col1:
        station_id = st.text_input("정류장 ID", placeholder="예) GJB8001793")
    with col2:
        view_mode = st.radio("보기", ["카드", "표"], horizontal=True)

    search_btn = st.button("🔍 조회", type="primary")

    if search_btn:
        if not station_id.strip():
            st.warning("정류장 ID를 입력해주세요.")
            return

        with st.spinner("도착 정보 불러오는 중..."):
            result = api_client.get_bus_arrival(station_id.strip())

        if not result["ok"]:
            st.error(f"오류: {result['error']}")
            return

        payload = result["data"]
        if not payload.get("success"):
            st.error(f"API 오류: {payload.get('message')}")
            return

        station_name = payload.get("station_name") or station_id
        data_list    = payload.get("data", [])

        st.success(f"**📍 {station_name}** · {len(data_list)}개 노선")

        if not data_list:
            st.info("현재 도착 예정 버스가 없습니다.")
            return

        if view_mode == "카드":
            cols = st.columns(min(len(data_list), 3))
            for i, item in enumerate(data_list):
                arr_time = item.get("arrival_time")
                color = "#d93025" if arr_time and arr_time <= 180 else ("#f4a100" if arr_time and arr_time <= 360 else "#1e8e3e")
                with cols[i % 3]:
                    st.markdown(f"""
                    <div style="border:1px solid #ddd;border-radius:12px;padding:16px;margin-bottom:10px;background:#fafafa">
                        <div style="background:{color};color:white;border-radius:8px;padding:2px 10px;display:inline-block;font-weight:bold">
                            {item.get('route_no','?')}번
                        </div>
                        <div style="margin-top:8px;font-size:1.1em;font-weight:bold;color:{color}">
                            ⏱ {item.get('arrival_time_str','정보없음')}
                        </div>
                        <div style="color:#555;font-size:0.9em;margin-top:4px">
                            📍 {item.get('remained_stop_count','-')}개 정류장 전<br>
                            {'♿ 저상버스' if item.get('low_plate') else '🚌 일반버스'}
                        </div>
                    </div>
                    """, unsafe_allow_html=True)
        else:
            rows = [{
                "노선번호":   item.get("route_no", "-"),
                "도착예정":   item.get("arrival_time_str", "-"),
                "남은정류장": item.get("remained_stop_count", "-"),
                "저상버스":   "✅" if item.get("low_plate") else "❌",
                "차량종류":   item.get("vehicle_no", "-"),
            } for item in data_list]
            st.dataframe(pd.DataFrame(rows), use_container_width=True, hide_index=True)

        st.divider()
        if st.button("⭐ 즐겨찾기 추가"):
            r = api_client.add_favorite(station_id.strip(), station_name)
            st.toast("추가 완료!" if r["ok"] else r["error"], icon="⭐" if r["ok"] else "❌")


if __name__ == "__main__":
    main()
