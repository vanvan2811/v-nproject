import streamlit as st
import pandas as pd
import calendar
from decimal import Decimal, ROUND_HALF_UP
from datetime import datetime, date

# ==========================================
# 1. CẤU HÌNH TRANG & GIAO DIỆN (UI/UX)
# ==========================================
st.set_page_config(
    page_title="SmartBank - Tính Tiền Gửi Tiết Kiệm",
    page_icon="🏦",
    layout="wide",
    initial_sidebar_state="expanded"
)

st.markdown("""
    <style>
    .main-header {
        font-size: 2rem;
        font-weight: 700;
        color: #1E3A8A;
        margin-bottom: 0.2rem;
    }
    .sub-header {
        font-size: 1rem;
        color: #64748B;
        margin-bottom: 1.5rem;
    }
    </style>
""", unsafe_allow_html=True)


# ==========================================
# 2. TẦNG NGHIỆP VỤ TÀI CHÍNH (CORE LOGIC)
# ==========================================
class SavingsEngine:
    """Xử lý tính toán tài chính chuẩn ngân hàng, không phụ thuộc thư viện ngoài."""

    @staticmethod
    def add_months(source_date: date, months: int) -> date:
        month = source_date.month - 1 + months
        year = source_date.year + month // 12
        month = month % 12 + 1
        day = min(source_date.day, calendar.monthrange(year, month)[1])
        return date(year, month, day)

    @staticmethod
    def round_vnd(amount: Decimal) -> Decimal:
        return amount.quantize(Decimal("1"), rounding=ROUND_HALF_UP)

    @classmethod
    def calculate_forward(
        cls,
        principal: Decimal,
        annual_rate: Decimal,
        bonus_rate: Decimal,
        months: int,
        compounding_type: str,
        monthly_addition: Decimal = Decimal("0"),
        inflation_rate: Decimal = Decimal("0"),
        start_date: date = date.today()
    ) -> dict:
        effective_rate = (annual_rate + bonus_rate) / Decimal("100")
        monthly_rate = effective_rate / Decimal("12")
        inf_monthly = (inflation_rate / Decimal("100")) / Decimal("12")

        schedule = []
        current_balance = principal
        total_deposited = principal
        total_interest = Decimal("0")

        for m in range(1, months + 1):
            current_date = cls.add_months(start_date, m)

            deposit_this_month = monthly_addition if m > 1 else Decimal("0")
            current_balance += deposit_this_month
            total_deposited += deposit_this_month

            if compounding_type == "Lãi nhập gốc hàng tháng (Lãi kép)":
                interest_this_month = current_balance * monthly_rate
                current_balance += interest_this_month
                nominal_total = current_balance
            else:
                interest_this_month = current_balance * monthly_rate
                nominal_total = total_deposited + total_interest + interest_this_month

            total_interest += interest_this_month
            real_value = nominal_total / ((Decimal("1") + inf_monthly) ** m)

            schedule.append({
                "Kỳ (Tháng)": m,
                "Ngày dự kiến": current_date.strftime("%d/%m/%Y"),
                "Tiền gốc tích lũy (đ)": float(cls.round_vnd(total_deposited)),
                "Tiền lãi kỳ này (đ)": float(cls.round_vnd(interest_this_month)),
                "Tổng lãi cộng dồn (đ)": float(cls.round_vnd(total_interest)),
                "Tổng giá trị nhận (đ)": float(cls.round_vnd(nominal_total)),
                "Giá trị thực (Trừ lạm phát)": float(cls.round_vnd(real_value))
            })

        final_nominal = cls.round_vnd(
            current_balance if compounding_type == "Lãi nhập gốc hàng tháng (Lãi kép)"
            else total_deposited + total_interest
        )
        final_interest = cls.round_vnd(total_interest)
        maturity_date = cls.add_months(start_date, months)
        total_days = (maturity_date - start_date).days

        non_term_rate = Decimal("0.001")
        early_withdrawal_interest = cls.round_vnd(
            principal * non_term_rate * Decimal(total_days) / Decimal("365")
        )

        return {
            "total_deposited": cls.round_vnd(total_deposited),
            "total_interest": final_interest,
            "final_amount": final_nominal,
            "real_value": cls.round_vnd(Decimal(str(schedule[-1]["Giá trị thực (Trừ lạm phát)"]))),
            "maturity_date": maturity_date,
            "total_days": total_days,
            "effective_rate": annual_rate + bonus_rate,
            "early_interest": early_withdrawal_interest,
            "schedule_df": pd.DataFrame(schedule)
        }

    @classmethod
    def calculate_reverse_goal(
        cls,
        target_amount: Decimal,
        annual_rate: Decimal,
        bonus_rate: Decimal,
        months: int,
        compounding_type: str
    ) -> Decimal:
        effective_rate = (annual_rate + bonus_rate) / Decimal("100")
        monthly_rate = effective_rate / Decimal("12")

        if compounding_type == "Lãi nhập gốc hàng tháng (Lãi kép)":
            factor = (Decimal("1") + monthly_rate) ** months
        else:
            factor = Decimal("1") + (monthly_rate * Decimal(months))

        required_principal = target_amount / factor
        return cls.round_vnd(required_principal)


# ==========================================
# 3. DỮ LIỆU THAM CHIẾU LÃI SUẤT NGÂN HÀNG
# ==========================================
BANK_RATES = {
    1: 3.5,
    3: 3.8,
    6: 5.0,
    9: 5.2,
    12: 5.8,
    18: 6.0,
    24: 6.1,
    36: 6.1
}

CUSTOMER_TIERS = {
    "Khách hàng Phổ thông (+0.0%)": 0.0,
    "Gửi Online qua App (+0.3%)": 0.3,
    "Khách hàng Ưu tiên / VIP (+0.5%)": 0.5,
    "Khách hàng Cao tuổi / Hưu trí (+0.4%)": 0.4
}


# ==========================================
# 4. GIAO DIỆN NGƯỜI DÙNG (STREAMLIT UI)
# ==========================================
def main():
    st.markdown('<div class="main-header">🏦 SmartBank - Hệ Thống Hoạch Định & Tính Tiền Gửi</div>', unsafe_allow_html=True)
    st.markdown('<div class="sub-header">Công cụ hỗ trợ Giao dịch viên tư vấn & Khách hàng tối ưu hóa dòng tiền nhàn rỗi</div>', unsafe_allow_html=True)

    with st.sidebar:
        st.header("⚙️ Thiết Lập Khoản Gửi")

        mode = st.radio(
            "Chọn chế độ tính toán:",
            ["💰 Tính lãi tiền gửi (Tính xuôi)", "🎯 Hoạch định mục tiêu (Tính ngược)"]
        )

        st.divider()

        term_mode = st.selectbox("Chọn kỳ hạn gửi:", ["Kỳ hạn tiêu chuẩn", "Tùy chỉnh số tháng"])
        if term_mode == "Kỳ hạn tiêu chuẩn":
            months = st.selectbox(
                "Kỳ hạn (Tháng):",
                options=list(BANK_RATES.keys()),
                index=4,
                format_func=lambda x: f"{x} tháng (Lãi niêm yết: {BANK_RATES[x]}%/năm)"
            )
            default_rate = BANK_RATES[months]
        else:
            months = st.number_input("Nhập số tháng gửi:", min_value=1, max_value=120, value=12, step=1)
            default_rate = 5.5

        if mode == "💰 Tính lãi tiền gửi (Tính xuôi)":
            principal_input = st.number_input(
                "Số tiền gửi ban đầu (VNĐ):",
                min_value=1_000_000,
                max_value=100_000_000_000,
                value=100_000_000,
                step=5_000_000,
                format="%d"
            )
            st.caption(f"Bằng số: **{principal_input:,.0f} VNĐ**")

            monthly_add_input = st.number_input(
                "Gửi góp thêm mỗi tháng (VNĐ):",
                min_value=0,
                max_value=10_000_000_000,
                value=0,
                step=1_000_000
            )
        else:
            target_input = st.number_input(
                "Số tiền mục tiêu muốn có (VNĐ):",
                min_value=5_000_000,
                max_value=500_000_000_000,
                value=500_000_000,
                step=10_000_000,
                format="%d"
            )
            st.caption(f"Mục tiêu: **{target_input:,.0f} VNĐ**")
            monthly_add_input = 0

        st.subheader("📈 Lãi Suất & Hình Thức")
        annual_rate = st.number_input(
            "Lãi suất niêm yết (%/năm):",
            min_value=0.1,
            max_value=25.0,
            value=float(default_rate),
            step=0.1
        )

        tier = st.selectbox("Chính sách ưu đãi cộng thêm:", options=list(CUSTOMER_TIERS.keys()))
        bonus_rate = CUSTOMER_TIERS[tier]

        compounding_type = st.selectbox(
            "Phương thức trả lãi:",
            [
                "Lãi nhập gốc hàng tháng (Lãi kép)",
                "Lĩnh lãi cuối kỳ (Lãi đơn)",
                "Lĩnh lãi hàng tháng về tài khoản"
            ]
        )

        with st.expander("🛠️ Tùy chọn nâng cao (Ngày gửi & Lạm phát)"):
            start_date = st.date_input("Ngày bắt đầu gửi:", value=date.today())
            inflation_rate = st.slider(
                "Dự báo lạm phát/trượt giá (%/năm):",
                min_value=0.0,
                max_value=15.0,
                value=3.5,
                step=0.5
            )
            customer_name = st.text_input("Tên khách hàng (In phiếu tư vấn):", value="Quý khách hàng")

    # --- XỬ LÝ TÍNH TOÁN ---
    if mode == "🎯 Hoạch định mục tiêu (Tính ngược)":
        calculated_principal = SavingsEngine.calculate_reverse_goal(
            target_amount=Decimal(str(target_input)),
            annual_rate=Decimal(str(annual_rate)),
            bonus_rate=Decimal(str(bonus_rate)),
            months=int(months),
            compounding_type=compounding_type
        )
        msg = (
            f"💡 **Kết quả hoạch định:** Để có được **{target_input:,.0f} VNĐ** sau **{months} tháng** "
            f"(với tổng lãi suất **{annual_rate + bonus_rate:.2f}%/năm**), bạn cần gửi ban đầu số tiền là: "
            f"**{calculated_principal:,.0f} VNĐ**."
        )
        st.info(msg)
        principal_to_run = calculated_principal
    else:
        principal_to_run = Decimal(str(principal_input))

    result = SavingsEngine.calculate_forward(
        principal=principal_to_run,
