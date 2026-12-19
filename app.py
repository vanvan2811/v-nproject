from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal, ROUND_HALF_UP
from typing import Any
import csv
import io
import os
import requests
import streamlit as st

# ==============================================================================
# CẤU HÌNH TRANG & HẰNG SỐ HỆ THỐNG
# ==============================================================================
st.set_page_config(
    page_title="SmartBank | Hệ Thống Tư Vấn & Tính Lãi Tiền Gửi",
    page_icon="🏦",
    layout="wide",
    initial_sidebar_state="expanded",
)

MONEY_UNIT = Decimal("1")
RATE_UNIT = Decimal("0.01")
DEFAULT_GEMINI_MODEL = "gemini-2.5-flash"
GEMINI_BASE_URL = "https://googleapis.com"


# ==============================================================================
# TẦNG NGHIỆP VỤ TÀI CHÍNH (CORE BANKING ENGINE)
# ==============================================================================
@dataclass(frozen=True)
class ScheduleRow:
    month: int
    opening_balance: Decimal
    monthly_deposit: Decimal
    interest_earned: Decimal
    closing_balance: Decimal
    real_value: Decimal


@dataclass(frozen=True)
class SavingsResult:
    principal: Decimal
    total_deposited: Decimal
    total_interest: Decimal
    final_balance: Decimal
    real_final_balance: Decimal
    effective_annual_rate: Decimal
    early_withdrawal_balance: Decimal
    schedule: list[ScheduleRow]


def round_vnd(amount: Decimal) -> Decimal:
    return amount.quantize(MONEY_UNIT, rounding=ROUND_HALF_UP)


def format_vnd(amount: Decimal) -> str:
    return f"{round_vnd(amount):,} VND".replace(",", ".")


def calculate_savings(
    principal: Decimal,
    months: int,
    payment_mode: str,
    base_rate: Decimal,
    bonus_rate: Decimal,
    monthly_deposit: Decimal,
    inflation: Decimal,
    non_term_rate: Decimal = Decimal("0.5"),
) -> SavingsResult:
    """Tính toán dòng tiền tiết kiệm chuẩn xác bằng Decimal (tránh sai số dấu phẩy động)."""
    if months <= 0:
        raise ValueError("Kỳ hạn gửi phải lớn hơn 0 tháng.")
    if principal < 0 or monthly_deposit < 0:
        raise ValueError("Số tiền gửi không được âm.")

    total_annual_rate = (base_rate + bonus_rate) / Decimal("100")
    monthly_rate = total_annual_rate / Decimal("12")
    monthly_inflation = (inflation / Decimal("100")) / Decimal("12")

    balance = principal
    total_deposited = principal
    accumulated_interest = Decimal("0")
    schedule: list[ScheduleRow] = []

    for m in range(1, months + 1):
        opening = balance
        deposit = monthly_deposit if m > 1 else Decimal("0")
        interest_base = opening + deposit
        interest = interest_base * monthly_rate

        if payment_mode == "Nhập gốc hàng tháng (Lãi kép)":
            closing = interest_base + interest
        elif payment_mode == "Lĩnh lãi hàng tháng":
            closing = interest_base
        else:  # Lĩnh lãi cuối kỳ (Lãi đơn)
            closing = interest_base

        accumulated_interest += interest
        total_deposited += deposit

        # Quy đổi sức mua thực tế sau lạm phát
        inflation_factor = (Decimal("1") + monthly_inflation) ** m
        effective_total = (
            closing
            if payment_mode == "Nhập gốc hàng tháng (Lãi kép)"
            else closing + accumulated_interest
        )
        real_val = effective_total / inflation_factor if inflation_factor > 0 else effective_total

        schedule.append(
            ScheduleRow(
                month=m,
                opening_balance=round_vnd(opening),
                monthly_deposit=round_vnd(deposit),
                interest_earned=round_vnd(interest),
                closing_balance=round_vnd(effective_total),
                real_value=round_vnd(real_val),
            )
        )
        balance = closing

    final_balance = (
        balance
        if payment_mode == "Nhập gốc hàng tháng (Lãi kép)"
        else balance + accumulated_interest
    )
    real_final_balance = schedule[-1].real_value if schedule else final_balance

    # Ước tính rút trước hạn toàn bộ (hưởng lãi không kỳ hạn)
    early_interest = total_deposited * (non_term_rate / Decimal("100")) * (Decimal(months) / Decimal("12"))
    early_withdrawal_balance = total_deposited + early_interest

    # Lãi suất thực hưởng (EAR)
    if total_deposited > 0:
        total_return_ratio = (final_balance - total_deposited) / total_deposited
        ear = (total_return_ratio / (Decimal(months) / Decimal("12"))) * Decimal("100")
    else:
        ear = Decimal("0")

    return SavingsResult(
        principal=round_vnd(principal),
        total_deposited=round_vnd(total_deposited),
        total_interest=round_vnd(accumulated_interest),
        final_balance=round_vnd(final_balance),
        real_final_balance=round_vnd(real_final_balance),
        effective_annual_rate=ear.quantize(RATE_UNIT, rounding=ROUND_HALF_UP),
        early_withdrawal_balance=round_vnd(early_withdrawal_balance),
        schedule=schedule,
    )


def export_schedule_csv(schedule: list[ScheduleRow]) -> str:
    buffer = io.StringIO()
    writer = csv.writer(buffer)
    writer.writerow([
        "Thang",
        "So du dau ky (VND)",
        "Gui them (VND)",
        "Tien lai ky nay (VND)",
        "Tong tai san cuoi ky (VND)",
        "Gia tri thuc sau lam phat (VND)",
    ])
    for row in schedule:
        writer.writerow([
            row.month,
            row.opening_balance,
            row.monthly_deposit,
            row.interest_earned,
            row.closing_balance,
            row.real_value,
        ])
    return buffer.getvalue()


# ==============================================================================
# TẦNG TÍCH HỢP TRỢ LÝ AI (GEMINI API CLIENT)
# ==============================================================================
def build_consultation_context(
    customer_name: str,
    principal: Decimal,
    months: int,
    payment_mode: str,
    base_rate: Decimal,
    bonus_rate: Decimal,
    monthly_deposit: Decimal,
    inflation: Decimal,
    result: SavingsResult,
) -> str:
    name = customer_name.strip() or "Quý khách"
    return (
        f"Bạn là Chuyên viên Tư vấn Tài chính Cá nhân cao cấp (10 năm kinh nghiệm) của SmartBank.\n"
        f"Hãy tư vấn lịch sự, sắc bén, thực tế bằng tiếng Việt cho khách hàng: {name}.\n"
        f"Dữ liệu hồ sơ tiết kiệm hiện tại của khách hàng:\n"
        f"- Số tiền gửi ban đầu: {format_vnd(principal)}\n"
        f"- Gửi tích lũy thêm mỗi tháng: {format_vnd(monthly_deposit)}\n"
        f"- Kỳ hạn gửi: {months} tháng\n"
        f"- Phương thức lĩnh lãi: {payment_mode}\n"
        f"- Lãi suất niêm yết: {base_rate}%/năm | Ưu đãi cộng thêm: {bonus_rate}%/năm\n"
        f"- Lạm phát dự kiến: {inflation}%/năm\n"
        f"- Tổng vốn gốc đã nộp: {format_vnd(result.total_deposited)}\n"
        f"- Tổng tiền lãi nhận được: {format_vnd(result.total_interest)}\n"
        f"- Tổng số dư khi đáo hạn: {format_vnd(result.final_balance)}\n"
        f"- Giá trị thực tế quy đổi (đã trừ lạm phát): {format_vnd(result.real_final_balance)}\n"
        f"- Nếu rút trước hạn (lãi không kỳ hạn 0.5%/năm): {format_vnd(result.early_withdrawal_balance)}\n"
        f"Quy tắc trả lời: Phân tích trực diện vào con số của khách hàng, cảnh báo rủi ro rút trước hạn, "
        f"gợi ý cách chia nhỏ sổ tiết kiệm để tối ưu thanh khoản, không bịa đặt chính sách ngoài dữ liệu."
    )


def ask_gemini(
    api_key: str,
    model: str,
    system_context: str,
    history: list[dict[str, str]],
    user_message: str,
) -> str:
    clean_key = api_key.strip()
    if not clean_key:
        raise ValueError("Vui lòng nhập Gemini API Key ở thanh bên trái (Sidebar) để kích hoạt trợ lý AI.")

    url = f"{GEMINI_BASE_URL}/{model}:generateContent?key={clean_key}"

    contents: list[dict[str, Any]] = []
    for msg in history[-8:]:  # Giới hạn 8 tin nhắn gần nhất để tối ưu tốc độ và token
        role = "user" if msg["role"] == "user" else "model"
        contents.append({"role": role, "parts": [{"text": msg["content"]}]})

    contents.append({"role": "user", "parts": [{"text": user_message}]})

    payload = {
        "systemInstruction": {"parts": [{"text": system_context}]},
        "contents": contents,
        "generationConfig": {
            "temperature": 0.4,
            "maxOutputTokens": 1024,
        },
    }

    response = requests.post(url, json=payload, timeout=30)
    if response.status_code != 200:
        try:
            err_msg = response.json().get("error", {}).get("message", response.text)
        except Exception:
            err_msg = response.text
        raise RuntimeError(f"Lỗi Gemini API ({response.status_code}): {err_msg}")

    data = response.json()
    candidates = data.get("candidates", [])
    if not candidates:
        raise RuntimeError("AI không trả về nội dung phản hồi. Vui lòng thử lại.")

    parts = candidates[0].get("content", {}).get("parts", [])
    return "".join(part.get("text", "") for part in parts).strip()


# ==============================================================================
# KHỞI TẠO SESSION STATE
# ==============================================================================
if "chat_messages" not in st.session_state:
    st.session_state.chat_messages = [
        {
            "role": "assistant",
            "content": (
                "Xin chào! Tôi là **Chuyên viên Tư vấn Tài chính SmartBank AI**. "
                "Tôi đã nắm được bảng tính tiền gửi của bạn. Bạn cần tôi phân tích điểm hòa vốn lạm phát, "
                "chiến lược chia nhỏ sổ tiết kiệm hay so sánh phương án lĩnh lãi?"
            ),
        }
    ]


# ==============================================================================
# GIAO DIỆN NGƯỜI DÙNG (UI / UX)
# ==============================================================================
st.title("🏦 SmartBank — Hệ Thống Hoạch Định & Tư Vấn Tiền Gửi")
