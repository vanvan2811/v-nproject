import streamlit as st
import pandas as pd
import calendar, json, urllib.request, urllib.error
from decimal import Decimal, ROUND_HALF_UP
from datetime import date

st.set_page_config(page_title="SmartBank - Tính Tiền Gửi & AI", page_icon="🏦", layout="wide")
GEMINI_MODEL = "gemini-3.5-flash-lite"
st.markdown("<style>.stMetric{background-color:#f8fafc;padding:15px;border-radius:10px;border-left:5px solid #1e3a8a;box-shadow:0 2px 4px rgba(0,0,0,0.05);}</style>", unsafe_allow_html=True)

def ask_gemini(api_key: str, model: str, prompt: str) -> str:
    url = f"https://googleapis.com{model}:generateContent?key={api_key}"
    req = urllib.request.Request(url, data=json.dumps({"contents": [{"parts": [{"text": prompt}]}]}).encode("utf-8"), headers={"Content-Type": "application/json"}, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            return json.loads(resp.read().decode("utf-8"))["candidates"][0]["content"]["parts"][0]["text"]
    except urllib.error.HTTPError as e:
        raise RuntimeError(f"HTTP {e.code}: {e.read().decode('utf-8')}")

class SavingsEngine:
    @staticmethod
    def add_months(d: date, m: int) -> date:
        month = d.month - 1 + m
        year, month = d.year + month // 12, month % 12 + 1
        return date(year, month, min(d.day, calendar.monthrange(year, month)[1]))

    @staticmethod
    def rnd(val: Decimal) -> Decimal:
        return val.quantize(Decimal("1"), rounding=ROUND_HALF_UP)

    @classmethod
    def run(cls, principal: Decimal, rate: Decimal, bonus: Decimal, months: int, mode_pay: str, add_m: Decimal, inf: Decimal, start: date) -> dict:
        m_rate, inf_m = ((rate + bonus) / Decimal("100")) / Decimal("12"), ((inf / Decimal("100")) / Decimal("12"))
        bal, dep, tot_int, rows = principal, principal, Decimal("0"), []
        for m in range(1, months + 1):
            cur_d = cls.add_months(start, m)
            add_now = add_m if m > 1 else Decimal("0")
            bal += add_now
            dep += add_now
            interest = bal * m_rate
            if mode_pay == "Lãi nhập gốc hàng tháng (Lãi kép)":
                bal += interest
                nom = bal
            else:
                nom = dep + tot_int + interest
            tot_int += interest
            real = nom / ((Decimal("1") + inf_m) ** m)
            rows.append({"Kỳ": m, "Ngày dự kiến": cur_d.strftime("%d/%m/%Y"), "Gốc tích lũy (đ)": float(cls.rnd(dep)), "Lãi kỳ này (đ)": float(cls.rnd(interest)), "Tổng lãi (đ)": float(cls.rnd(tot_int)), "Tổng nhận (đ)": float(cls.rnd(nom)), "Giá trị thực (đ)": float(cls.rnd(real))})
        end_d = cls.add_months(start, months)
        days = (end_d - start).days
        final_nom = cls.rnd(bal if mode_pay == "Lãi nhập gốc hàng tháng (Lãi kép)" else dep + tot_int)
        early_int = cls.rnd(principal * Decimal("0.001") * Decimal(days) / Decimal("365"))
        return {"dep": cls.rnd(dep), "int": cls.rnd(tot_int), "final": final_nom, "real": cls.rnd(Decimal(str(rows[-1]["Giá trị thực (đ)"]))), "end_d": end_d, "days": days, "eff": rate + bonus, "early": early_int, "df": pd.DataFrame(rows)}

    @classmethod
    def reverse(cls, target: Decimal, rate: Decimal, bonus: Decimal, months: int, mode_pay: str) -> Decimal:
        m_rate = ((rate + bonus) / Decimal("100")) / Decimal("12")
        factor = (Decimal("1") + m_rate) ** months if mode_pay == "Lãi nhập gốc hàng tháng (Lãi kép)" else Decimal("1") + (m_rate * Decimal(months))
        return cls.rnd(target / factor)

RATES = {1: 3.5, 3: 3.8, 6: 5.0, 9: 5.2, 12: 5.8, 18: 6.0, 24: 6.1, 36: 6.1}
TIERS = {"Phổ thông (+0.0%)": 0.0, "Gửi Online (+0.3%)": 0.3, "Khách VIP (+0.5%)": 0.5, "Hưu trí (+0.4%)": 0.4}

def main():
    st.title("🏦 SmartBank - Hệ Thống Hoạch Định & Trợ Lý AI Tiền Gửi")
    st.caption("Công cụ hỗ trợ Giao dịch viên tư vấn & Khách hàng tối ưu hóa dòng tiền")

    with st.sidebar:
        st.header("🔑 Cấu Hình Trợ Lý AI")
        api_key = st.text_input("Nhập Gemini API Key:", type="password", help="Dán mã API Key từ Google AI Studio")
        st.divider()
        st.header("⚙️ Thiết Lập Khoản Gửi")
        calc_mode = st.radio("Chế độ:", ["💰 Tính lãi tiền gửi (Tính xuôi)", "🎯 Hoạch định mục tiêu (Tính ngược)"])
        term_type = st.selectbox("Loại kỳ hạn:", ["Kỳ hạn tiêu chuẩn", "Tùy chỉnh số tháng"])
        if term_type == "Kỳ hạn tiêu chuẩn":
            months = st.selectbox("Kỳ hạn (Tháng):", list(RATES.keys()), index=4, format_func=lambda x: f"{x} tháng ({RATES[x]}%/năm)")
            def_rate = RATES[months]
        else:
            months, def_rate = st.number_input("Số tháng gửi:", 1, 120, 12), 5.5

        if calc_mode == "💰 Tính lãi tiền gửi (Tính xuôi)":
            p_in = st.number_input("Tiền gửi ban đầu (VNĐ):", 1_000_000, 100_000_000_000, 100_000_000, 5_000_000)
            add_in = st.number_input("Gửi góp mỗi tháng (VNĐ):", 0, 10_000_000_000, 0, 1_000_000)
        else:
            t_in, add_in = st.number_input("Số tiền mục tiêu (VNĐ):", 5_000_000, 500_000_000_000, 500_000_000, 10_000_000), 0

        rate_in = st.number_input("Lãi suất niêm yết (%/năm):", 0.1, 25.0, float(def_rate), 0.1)
        tier = st.selectbox("Ưu đãi cộng thêm:", list(TIERS.keys()))
        bonus_in = TIERS[tier]
        pay_mode = st.selectbox("Phương thức trả lãi:", ["Lãi nhập gốc hàng tháng (Lãi kép)", "Lĩnh lãi cuối kỳ (Lãi đơn)", "Lĩnh lãi hàng tháng về tài khoản"])

        with st.expander("🛠️ Tùy chọn nâng cao"):
            start_d = st.date_input("Ngày bắt đầu gửi:", date.today())
            inf_in = st.slider("Dự báo lạm phát (%/năm):", 0.0, 15.0, 3.5, 0.5)
            cus_name = st.text_input("Tên khách hàng:", "Quý khách hàng")

    if calc_mode == "🎯 Hoạch định mục tiêu (Tính ngược)":
        p_run = SavingsEngine.reverse(Decimal(str(t_in)), Decimal(str(rate_in)), Decimal(str(bonus_in)), int(months), pay_mode)
        st.info(f"💡 Để có **{t_in:,.0f} VNĐ** sau **{months} tháng** (lãi **{rate_in + bonus_in:.2f}%/năm**), bạn cần gửi ban đầu: **{p_run:,.0f} VNĐ**.")
    else:
        p_run = Decimal(str(p_in))

    res = SavingsEngine.run(p_run, Decimal(str(rate_in)), Decimal(str(bonus_in)), int(months), pay_mode, Decimal(str(add_in)), Decimal(str(inf_in)), start_d)

    st.subheader("📊 Tổng Quan Khoản Tiết Kiệm")
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Tổng Tiền Gốc", f"{res['dep']:,.0f} đ", f"Gốc đầu: {p_run:,.0f} đ" if add_in > 0 else "Gửi 1 lần")
    c2.metric("Tổng Tiền Lãi", f"+{res['int']:,.0f} đ", f"Lãi thực: {res['eff']:.2f}%/năm")
    c3.metric("Tổng Nhận Đáo Hạn", f"{res['final']:,.0f} đ", f"{months} tháng ({res['days']} ngày)")
    c4.metric("Sức Mua Thực Tế", f"{res['real']:,.0f} đ", f"-{res['final'] - res['real']:,.0f} đ lạm phát", delta_color="inverse")

    tab1, tab2, tab3, tab4 = st.tabs(["📈 Biểu Đồ Tăng Trưởng", "📅 Bảng Kê Từng Kỳ", "🧾 Phiếu Tư Vấn", "🤖 Trợ Lý AI Tư Vấn"])
    df = res["df"]

    with tab1:
        st.area_chart(df.set_index("Kỳ")[["Gốc tích lũy (đ)", "Tổng nhận (đ)", "Giá trị thực (đ)"]])

    with tab2:
        fmt_df = df.copy()
        for col in ["Gốc tích lũy (đ)", "Lãi kỳ này (đ)", "Tổng lãi (đ)", "Tổng nhận (đ)", "Giá trị thực (đ)"]:
            fmt_df[col] = fmt_df[col].apply(lambda x: f"{x:,.0f}")
        st.dataframe(fmt_df, hide_index=True)
        st.download_button("📥 Tải Bảng Kê (CSV)", df.to_csv(index=False).encode("utf-8-sig"), "Bang_Ke_Tiet_Kiem.csv", "text/csv")

    with tab3:
        col_l, col_r = st.columns(2)
        col_l.markdown(f"**Khách hàng:** {cus_name}\n\n**Ngày gửi:** {start_d.strftime('%d/%m/%Y')}\n\n**Ngày đáo hạn:** **{res['end_d'].strftime('%d/%m/%Y')}** ({res['days']} ngày)\n\n**Hình thức:** {pay_mode}")
        col_r.markdown(f"**Lãi cơ bản:** {rate_in:.2f}%/năm\n\n**Ưu đãi:** +{bonus_in:.2f}%/năm ({tier})\n\n**Tổng lãi suất:** **{res['eff']:.2f}%/năm**\n\n**Lãi TB/tháng:** ~{(res['int']/int(months)):,.0f} đ")
        st.warning(f"⚠️ **Lưu ý:** Rút trước ngày **{res['end_d'].strftime('%d/%m/%Y')}** sẽ hưởng lãi không kỳ hạn (~0.1%/năm), tiền lãi chỉ khoảng **{res['early']:,.0f} VNĐ**. Nên chia nhỏ thành 2-3 sổ nếu cần rút vốn linh hoạt.")

    with tab4:
        col_title, col_clear = st.columns([4, 1])
        col_title.subheader("💬 Chuyên Viên Tư Vấn Tài Chính AI")
        if col_clear.button("🗑️ Xóa lịch sử chat"):
            st.session_state.messages = []
            st.rerun()

        if not api_key:
            st.warning("👈 Vui lòng nhập **Gemini API Key** ở thanh công cụ bên trái để kích hoạt Chatbot.")
        else:
            if "messages" not in st.session_state or not st.session_state.messages:
                st.session_state.messages = [{"role": "assistant", "content": f"Xin chào **{cus_name}**! Tôi đã nắm được thông tin khoản gửi **{res['dep']:,.0f} VNĐ** kỳ hạn **{months} tháng** của bạn. Bạn cần tư vấn thêm gì không?"}]
            for msg in st.session_state.messages:
                with st.chat_message(msg["role"]):
                    st.markdown(msg["content"])
            if prompt := st.chat_input("Nhập câu hỏi của bạn..."):
                st.session_state.messages.append({"role": "user", "content": prompt})
                with st.chat_message("user"):
                    st.markdown(prompt)
                context = f"Chuyên viên ngân hàng SmartBank. Khách {cus_name} gửi gốc {res['dep']:,.0f} đ, {months} tháng, lãi {res['eff']:.2f}%/năm, {pay_mode}, tổng lãi {res['int']:,.0f} đ, đáo hạn {res['end_d'].strftime('%d/%m/%Y')}, lãi rút sớm {res['early']:,.0f} đ. Trả lời ngắn gọn."
                with st.chat_message("assistant"):
                    try:
                        reply = ask_gemini(api_key, GEMINI_MODEL, f"{context}\n\nHỏi: {prompt}")
                        st.markdown(reply)
                        st.session_state.messages.append({"role": "assistant", "content": reply})
                    except Exception as e:
                        st.error(f"Lỗi API: {e}")

