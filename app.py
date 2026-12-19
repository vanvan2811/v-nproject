from __future__ import annotations

import calendar
import json
import os
from datetime import date
from decimal import Decimal, ROUND_HALF_UP, InvalidOperation
from typing import Any

import pandas as pd
import requests
import streamlit as st


# ---------------------------------------------------------------------
# App configuration
# ---------------------------------------------------------------------
st.set_page_config(
    page_title="SmartBank | Ngân hàng số & Tư vấn AI",
    page_icon="🏦",
    layout="wide",
    initial_sidebar_state="expanded",
)

D = Decimal
ZERO = D("0")
ONE = D("1")
MONEY_QUANTUM = D("1")

# Đây là bộ lãi suất MÔ PHỎNG để trình diễn. Hãy thay bằng dữ liệu
# đã được xác minh từ ngân hàng trước khi dùng trong tư vấn thực tế.
RATES: dict[int, Decimal] = {
    1: D("3.5"),
    3: D("3.8"),
    6: D("4.8"),
    9: D("5.0"),
    12: D("5.6"),
    18: D("5.8"),
    24: D("6.0"),
    36: D("6.1"),
}

NON_TERM_RATE = D("0.5")
DEFAULT_MODEL = "gemini-2.5-flash"


# ---------------------------------------------------------------------
# Core financial helpers
# ---------------------------------------------------------------------
def q_money(val: Decimal) -> Decimal:
    return val.quantize(MONEY_QUANTUM, rounding=ROUND_HALF_UP)


def fmt_vnd(val: Decimal) -> str:
    return f"{q_money(val):,} VND".replace(",", ".")


def add_months(start_dt: date, months: int) -> date:
    month = start_dt.month - 1 + months
    year = start_dt.year + month // 12
    month = month % 12 + 1
    day = min(start_dt.day, calendar.monthrange(year, month)[1])
    return date(year, month, day)


def get_base_rate(months: int) -> Decimal:
    if months in RATES:
        return RATES[months]
    eligible = [m for m in sorted(RATES.keys()) if m <= months]
    return RATES[eligible[-1]] if eligible else RATES[1]


def build_savings_schedule(
    principal: Decimal,
    months: int,
    payment_mode: str,
    base_rate: Decimal,
    bonus_rate: Decimal,
    monthly_deposit: Decimal,
    inflation: Decimal,
    start_date: date,
) -> tuple[pd.DataFrame, dict[str, Decimal]]:
    annual_rate = (base_rate + bonus_rate) / D("100")
    monthly_rate = annual_rate / D("12")
    monthly_inflation = (inflation / D("100")) / D("12")

    balance = principal
    total_principal = principal
    total_interest = ZERO
    rows: list[dict[str, Any]] = []

    for m in range(1, months + 1):
        due_date = add_months(start_date, m)
        deposit = monthly_deposit if m > 1 else ZERO
        opening = balance
        interest_base = opening + deposit
        interest = interest_base * monthly_rate

        if payment_mode == "Nhập gốc hàng tháng (Lãi kép)":
            closing = interest_base + interest
            accumulated_asset = closing
        else:
            closing = interest_base
            accumulated_asset = closing + total_interest + interest

        total_principal += deposit
        total_interest += interest

        inflation_factor = (ONE + monthly_inflation) ** m
        real_value = accumulated_asset / inflation_factor if inflation_factor > ZERO else accumulated_asset

        rows.append(
            {
                "Kỳ": m,
                "Ngày chốt": due_date.strftime("%d/%m/%Y"),
                "Số dư đầu kỳ": int(q_money(opening)),
                "Gửi thêm": int(q_money(deposit)),
                "Tiền lãi kỳ": int(q_money(interest)),
                "Tổng tài sản cuối kỳ": int(q_money(accumulated_asset)),
                "Giá trị thực (sau lạm phát)": int(q_money(real_value)),
            }
        )
        balance = closing

    final_balance = (
        balance
        if payment_mode == "Nhập gốc hàng tháng (Lãi kép)"
        else balance + total_interest
    )
    real_final = D(str(rows[-1]["Giá trị thực (sau lạm phát)"])) if rows else final_balance

    early_interest = total_principal * (NON_TERM_RATE / D("100")) * (D(months) / D("12"))
    early_withdrawal = total_principal + early_interest

    summary = {
        "total_principal": q_money(total_principal),
        "total_interest": q_money(total_interest),
        "final_balance": q_money(final_balance),
        "real_final": q_money(real_final),
        "early_withdrawal": q_money(early_withdrawal),
    }
    return pd.DataFrame(rows), summary


# ---------------------------------------------------------------------
# Gemini AI helper
# ---------------------------------------------------------------------
def build_ai_context(
    customer_name: str,
    principal: Decimal,
    months: int,
    payment_mode: str,
    base_rate: Decimal,
    bonus_rate: Decimal,
    monthly_deposit: Decimal,
    inflation: Decimal,
    summary: dict[str, Decimal] | None = None,
) -> str:
    name = customer_name.strip() or "Quý khách"
    lines = [
        "Bạn là Chuyên viên Tư vấn Tài chính Cá nhân cao cấp (10 năm kinh nghiệm) tại SmartBank.",
        f"Hãy tư vấn lịch sự, sắc bén, dễ hiểu bằng tiếng Việt cho khách hàng: {name}.",
        "Thông số khoản tiền gửi hiện tại:",
        f"- Tiền gửi ban đầu: {fmt_vnd(principal)}",
        f"- Gửi tích lũy thêm hàng tháng: {fmt_vnd(monthly_deposit)}",
        f"- Kỳ hạn: {months} tháng",
        f"- Phương thức trả lãi: {payment_mode}",
        f"- Lãi suất niêm yết: {base_rate}%/năm | Ưu đãi cộng thêm: {bonus_rate}%/năm",
        f"- Lạm phát dự kiến: {inflation}%/năm",
    ]
    if summary:
        lines.extend(
            [
                f"- Tổng vốn gốc đã nộp: {fmt_vnd(summary['total_principal'])}",
                f"- Tổng tiền lãi dự kiến: {fmt_vnd(summary['total_interest'])}",
                f"- Tổng số dư khi đáo hạn: {fmt_vnd(summary['final_balance'])}",
                f"- Giá trị thực quy đổi sau lạm phát: {fmt_vnd(summary['real_final'])}",
                f"- Giá trị ước tính nếu tất toán trước hạn (lãi KKH {NON_TERM_RATE}%/năm): {fmt_vnd(summary['early_withdrawal'])}",
            ]
        )
    lines.append(
        "Nguyên tắc tư vấn: Bám sát số liệu thực tế của khách hàng, giải thích rõ tác động lạm phát, "
        "rủi ro rút trước hạn và gợi ý chia nhỏ sổ tiết kiệm để tối ưu thanh khoản."
    )
    return "\n".join(lines)


def ask_gemini(
    api_key: str,
    model: str,
    system_context: str,
    history: list[dict[str, str]],
    user_message: str,
) -> str:
    clean_key = api_key.strip()
    if not clean_key:
        raise ValueError("Vui lòng nhập Gemini API Key ở thanh bên trái (Sidebar) để trò chuyện với AI.")

    endpoint = f"https://googleapis.com{model}:generateContent?key={clean_key}"

    contents: list[dict[str, Any]] = []
    for item in history[-10:]:
        role = "user" if item["role"] == "user" else "model"
        contents.append({"role": role, "parts": [{"text": item["content"]}]})
    contents.append({"role": "user", "parts": [{"text": user_message}]})

    payload = {
        "systemInstruction": {"parts": [{"text": system_context}]},
        "contents": contents,
        "generationConfig": {
            "temperature": 0.4,
            "maxOutputTokens": 1024,
        },
    }

    resp = requests.post(endpoint, json=payload, timeout=30)
    if resp.status_code != 200:
        try:
            err_detail = resp.json().get("error", {}).get("message", resp.text)
        except json.JSONDecodeError:
            err_detail = resp.text
        raise RuntimeError(f"Lỗi Gemini API ({resp.status_code}): {err_detail}")

    data = resp.json()
    candidates = data.get("candidates", [])
    if not candidates:
        raise RuntimeError("Gemini không trả về phản hồi. Vui lòng thử lại.")

    parts = candidates[0].get("content", {}).get("parts", [])
    return "".join(p.get("text", "") for p in parts).strip()


# ---------------------------------------------------------------------
# Session state initialization
# ---------------------------------------------------------------------
if "chat_messages" not in st.session_state:
    st.session_state.chat_messages = [
        {
            "role": "assistant",
            "content": (
                "Xin chào! Tôi là **Chuyên viên Tư vấn Tài chính SmartBank AI**. "
                "Tôi đã đồng bộ bảng tính tiền gửi của bạn. Bạn muốn tôi phân tích hiệu quả thực sau lạm phát, "
                "chiến lược chia nhỏ sổ tiết kiệm hay so sánh phương thức lĩnh lãi?"
            ),
        }
    ]


# ---------------------------------------------------------------------
# Sidebar inputs
# ---------------------------------------------------------------------
with st.sidebar:
    st.header("⚙️ Thiết lập khoản gửi")
    customer_name = st.text_input("Tên khách hàng", value="Quý khách")

    principal_str = st.text_input("Số tiền gửi ban đầu (VND)", value="200000000")
    monthly_str = st.text_input("Gửi thêm mỗi tháng (VND)", value="5000000")

    try:
        principal_decimal = max(ZERO, D(principal_str.replace(".", "").replace(",", "").strip() or "0"))
    except InvalidOperation:
        st.error("Số tiền gửi ban đầu không hợp lệ, đã đặt về 0.")
        principal_decimal = ZERO

    try:
        monthly_decimal = max(ZERO, D(monthly_str.replace(".", "").replace(",", "").strip() or "0"))
    except InvalidOperation:
        st.error("Số tiền gửi thêm hàng tháng không hợp lệ, đã đặt về 0.")
        monthly_decimal = ZERO

    months = st.selectbox("Kỳ hạn gửi (tháng)", options=[1, 3, 6, 9, 12, 18, 24, 36], index=4)
    start_date = st.date_input("Ngày mở sổ", value=date.today())

    payment_mode = st.selectbox(
        "Phương thức trả lãi",
        options=[
            "Nhập gốc hàng tháng (Lãi kép)",
            "Lĩnh lãi cuối kỳ (Lãi đơn)",
            "Lĩnh lãi hàng tháng",
        ],
    )

    suggested_rate = float(get_base_rate(int(months)))
    base_rate_val = st.number_input("Lãi suất niêm yết (%/năm)", min_value=0.0, max_value=25.0, value=suggested_rate, step=0.1)
    bonus_rate_val = st.number_input("Lãi suất ưu đãi cộng thêm (%/năm)", min_value=0.0, max_value=5.0, value=0.3, step=0.1)
