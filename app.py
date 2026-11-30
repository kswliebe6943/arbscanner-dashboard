
import os
from datetime import datetime, timezone, timedelta

import pandas as pd
import requests
import streamlit as st

st.set_page_config(
    page_title="실시간 거래소 차익 감시기",
    page_icon="📊",
    layout="wide",
    initial_sidebar_state="collapsed",
)

# Streamlit Cloud Secrets 설정
API_BASE_URL = str(st.secrets.get("API_BASE_URL", os.getenv("API_BASE_URL", ""))).rstrip("/")
API_USERNAME = str(st.secrets.get("API_USERNAME", "arbuser"))
API_PASSWORD = str(st.secrets.get("API_PASSWORD", ""))

EXCHANGE_NAMES = {
    "upbit": "업비트",
    "bithumb": "빗썸",
    "binance": "바이낸스",
}

PAIR_NAMES = {
    "upbit_bithumb": "업비트 ↔ 빗썸",
    "upbit_binance": "업비트 ↔ 바이낸스",
    "bithumb_binance": "빗썸 ↔ 바이낸스",
}


def api_get(path):
    if not API_BASE_URL:
        raise RuntimeError("API_BASE_URL이 설정되지 않았습니다.")
    if not API_PASSWORD:
        raise RuntimeError("API_PASSWORD가 설정되지 않았습니다.")

    response = requests.get(
        f"{API_BASE_URL}/{path.lstrip('/')}",
        auth=(API_USERNAME, API_PASSWORD),
        timeout=15,
    )
    response.raise_for_status()
    return response.json()


def fmt_money(value, decimals=0):
    try:
        return f"₩{float(value):,.{decimals}f}"
    except (TypeError, ValueError):
        return "—"


def fmt_number(value, decimals=4):
    try:
        return f"{float(value):,.{decimals}f}"
    except (TypeError, ValueError):
        return "—"


def fmt_pct(value):
    try:
        return f"{float(value):+.2f}%"
    except (TypeError, ValueError):
        return "—"


def fmt_time(value):
    if not value:
        return "—"
    try:
        dt = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(
            timezone(timedelta(hours=9))
        ).strftime("%Y-%m-%d %H:%M:%S")
    except (TypeError, ValueError):
        return str(value)


def render_network(item):
    wallet = item.get("wallet_check") or {}
    status = wallet.get("status", "확인 불가")
    warnings = wallet.get("warnings") or []
    networks = wallet.get("common_networks") or []

    if status == "전송 가능 네트워크 확인":
        st.success(
            "네트워크 확인: " +
            (", ".join(map(str, networks)) or "확인됨")
        )
    else:
        st.warning(f"네트워크 상태: {status}")

    for warning in warnings:
        st.caption(f"⚠️ {warning}")

    if item.get("warning"):
        st.caption(f"주의: {item['warning']}")


def render_opportunity(item, rank):
    symbol = item.get("symbol", "—")
    buy = EXCHANGE_NAMES.get(
        item.get("buy_exchange"),
        item.get("buy_exchange", "—")
    )
    sell = EXCHANGE_NAMES.get(
        item.get("sell_exchange"),
        item.get("sell_exchange", "—")
    )

    with st.container(border=True):
        left, right = st.columns([3, 1])

        with left:
            st.subheader(f"{rank}. {symbol}")
            st.caption(f"매수: {buy} → 매도: {sell}")

        with right:
            st.metric(
                "예상 순수익률",
                fmt_pct(item.get("net_profit_pct"))
            )
            st.metric(
                "예상 순수익",
                fmt_money(item.get("net_profit"))
            )

        a, b, c, d = st.columns(4)
        a.metric("매수 VWAP", fmt_number(item.get("buy_vwap"), 8))
        b.metric("매도 VWAP", fmt_number(item.get("sell_vwap"), 8))
        c.metric("예상 수량", fmt_number(item.get("quantity"), 4))
        d.metric("분석 예산", fmt_money(item.get("budget")))

        a, b, c, d = st.columns(4)
        a.metric("매수 수수료", fmt_money(item.get("buy_fee"), 2))
        b.metric("매도 수수료", fmt_money(item.get("sell_fee"), 2))

        try:
            buy_age = f"{float(item.get('buy_book_age')):.2f}초"
        except (TypeError, ValueError):
            buy_age = "—"

        try:
            sell_age = f"{float(item.get('sell_book_age')):.2f}초"
        except (TypeError, ValueError):
            sell_age = "—"

        c.metric("매수 호가 경과", buy_age)
        d.metric("매도 호가 경과", sell_age)

        render_network(item)


st.title("📊 실시간 거래소 차익 감시기")
st.caption("Oracle 서버 실시간 데이터 · 자동 주문 기능 없음")

if not API_BASE_URL or not API_PASSWORD:
    st.error("Oracle 서버 연결 설정이 아직 완료되지 않았습니다.")
    st.info(
        "Streamlit Cloud의 Settings → Secrets에서 "
        "서버 연결 정보를 설정해야 합니다."
    )
    st.stop()


@st.fragment(run_every=5)
def dashboard():

    try:
        state = api_get("/api/state")

    except requests.HTTPError as exc:
        code = exc.response.status_code if exc.response is not None else "알 수 없음"
        st.error(f"서버 응답 오류: HTTP {code}")
        return

    except Exception as exc:
        st.error(f"서버 연결 실패: {exc}")
        return

    running = bool(state.get("running"))
    status = state.get("status") or {}
    pair_counts = state.get("pair_symbols_count") or {}
    opportunities = state.get("opportunities") or []

    # 상단 요약
    cols = st.columns(4)

    cols[0].metric(
        "감시 상태",
        "실행 중" if running else "중지"
    )

    cols[1].metric(
        "공통 코인",
        f"{state.get('symbols_count', 0):,}개"
    )

    cols[2].metric(
        "최근 스캔",
        fmt_time(state.get("last_scan"))
    )

    cols[3].metric(
        "마지막 갱신",
        fmt_time(state.get("updated_at"))
    )

    if running:
        st.success("차익 감시기가 정상 실행 중입니다.")
    else:
        st.warning("차익 감시기가 중지된 상태입니다.")

    # 거래소 연결 상태
    st.subheader("거래소 연결 상태")

    cols = st.columns(3)
    last_messages = state.get("last_message") or {}

    for col, exchange in zip(
        cols,
        ("upbit", "bithumb", "binance")
    ):
        message = status.get(exchange, "상태 정보 없음")

        with col:
            if "수신 중" in str(message):
                st.success(
                    f"{EXCHANGE_NAMES[exchange]}: {message}"
                )
            else:
                st.warning(
                    f"{EXCHANGE_NAMES[exchange]}: {message}"
                )

            st.caption(
                f"최근 수신: {fmt_time(last_messages.get(exchange))}"
            )

    # 거래소 조합
    st.subheader("거래소 조합별 공통 코인")

    cols = st.columns(3)

    for col, key in zip(
        cols,
        (
            "upbit_bithumb",
            "upbit_binance",
            "bithumb_binance"
        )
    ):
        with col:
            st.metric(
                PAIR_NAMES[key],
                f"{pair_counts.get(key, 0):,}개"
            )

    st.divider()

    # TOP 5
    st.subheader("🔥 실시간 차익 기회 TOP 5")

    st.caption(
        "현재 호가와 거래 수수료 기준 예상치입니다. "
        "코인을 거래소에 미리 보유한다는 전제이며 "
        "입출금 및 전송 비용은 포함되지 않습니다."
    )

    ranked = sorted(
        opportunities,
        key=lambda x: float(x.get("net_profit", 0) or 0),
        reverse=True
    )[:5]

    if not ranked:
        st.info("현재 표시할 차익 후보가 없습니다.")
    else:
        for rank, item in enumerate(ranked, start=1):
            render_opportunity(item, rank)

    # 최근 기록
    with st.expander("최근 차익 기록"):
        try:
            logs = api_get("/api/logs")

            if isinstance(logs, dict):
                logs = logs.get(
                    "logs",
                    logs.get("items", [])
                )

            if logs:
                rows = []

                for log in logs[:30]:
                    rows.append({
                        "시각": fmt_time(log.get("created_at")),
                        "코인": log.get("symbol", "—"),
                        "거래 경로": log.get("route", "—"),
                        "예상 순수익": fmt_money(log.get("net_profit")),
                        "순수익률": fmt_pct(log.get("net_profit_pct")),
                    })

                st.dataframe(
                    pd.DataFrame(rows),
                    use_container_width=True,
                    hide_index=True
                )
            else:
                st.info("기록이 없습니다.")

        except Exception as exc:
            st.warning(f"기록 조회 실패: {exc}")

    # 서버 오류
    with st.expander("최근 서버 오류"):
        errors = state.get("errors") or []

        if errors:
            for error in errors[:10]:
                st.caption(
                    f"{fmt_time(error.get('time'))} | "
                    f"{error.get('exchange', '서버')} | "
                    f"{error.get('message', '')}"
                )
        else:
            st.success("최근 오류가 없습니다.")

    st.caption(
        "약 5초마다 자동 갱신됩니다. "
        "브라우저를 닫아도 Oracle 서버의 감시기는 계속 실행됩니다."
    )


dashboard()
