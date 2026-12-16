import streamlit as st
import pandas as pd
import calendar, json, urllib.request, urllib.error
from decimal import Decimal, ROUND_HALF_UP
from datetime import date

st.set_page_config(page_title="SmartBank - Tính Tiền Gửi & Tư Vấn AI", page_icon="🏦", layout="wide")
GEMINI_MODEL = "gemini-3.5-flash-lite"
APP_PASSWORD = "28282828"

st.markdown("""
<style>
.stMetric {background-color:#f8fafc;padding:15px;border-radius:10px;border-left:5px solid #1e3a8a;box-shadow:0 2px 4px rgba(0,0,0,0.05);}
.stMetric label, .stMetric [data-testid="stMetricValue"] {color:#0f172a !important;}
</style>
""", unsafe_allow_html=True)

def ask_ai(api_key: str, context: str, history: list, user_text: str) -> str:
    url = f"https://googleapis.com{GEMINI_MODEL}:generateContent?key={api_key}"
    recent = "\n".join([f"{'Khách' if m['role']=='user' else 'Tư vấn viên'}: {m['content']}" for m in history[-4:]])
    full_prompt = f"{context}\n\nLịch sử trò chuyện gần đây:\n{recent}\n\nKhách hàng vừa nhắn: {user_text}\nHãy trả lời thân thiện, chuyên nghiệp, đi thẳng vào trọng tâm và gợi mở thêm dịch vụ phù hợp."
    req = urllib.request.Request(url, data=json.dumps({"contents": [{"parts": [{"text": full_prompt}]}]}).encode("utf-8"), headers={"Content-Type": "application/json"}, method="POST")
    with urllib.request.urlopen(req, timeout=30) as resp:
        return json.loads(resp.read().decode("utf-8"))["candidates"][0]["content"]["parts"][0]["text"]

def render_chatbot(is_unlocked: bool, api_key: str, cus_name: str, res: dict, months: int, pay_mode: str):
    c1, c2 = st.columns([4, 1])
    c1.subheader("💬 Chuyên Viên Tư Vấn Dịch Vụ Ngân Hàng AI")
    if c2.button("🗑️ Làm mới chat"):
        st.session_state.messages = []
        st.rerun()

    if not is_unlocked:
        st.info("🔒 Vui lòng nhập mật khẩu **`28282828`** ở thanh bên trái để trò chuyện cùng Chuyên viên AI.")
        return
    if not api_key:
        st.warning("👈 Vui lòng dán **Gemini API Key** ở thanh bên trái để kích hoạt trợ lý.")
        return

    if "messages" not in st.session_state or not st.session_state.messages:
        st.session_state.messages = [{"role": "assistant", "content": f"Chào **{cus_name}**! 👋 Tôi là Trợ lý Tư vấn Tài chính của **SmartBank**. Tôi đã xem qua gói gửi **{res['dep']:,.0f} VNĐ** ({months} tháng) của bạn. Bạn cần tôi tư vấn cách tối ưu lãi suất, chia nhỏ sổ, hay tìm hiểu thêm các dịch vụ thẻ & vay cầm cố sổ không?"}]

    st.caption("💡 **Gợi ý hỏi nhanh:**")
    q_cols = st.columns(3)
    quick_q = None
    if q_cols[0].button("📊 Tư vấn cách chia nhỏ sổ"): quick_q = "Với số tiền này tôi nên chia thành mấy sổ tiết kiệm để linh hoạt rút vốn?"
    if q_cols[1].button("💳 Vay cầm cố sổ khi cần gấp"): quick_q = "Nếu đang gửi mà tôi cần tiền gấp thì SmartBank có dịch vụ gì để không bị mất lãi?"
    if q_cols[2].button("🌟 Đặc quyền Khách VIP & Thẻ"): quick_q = "Gửi tiết kiệm tại SmartBank có được ưu đãi mở thẻ tín dụng hoặc nâng hạng VIP không?"

    for msg in st.session_state.messages:
        with st.chat_message(msg["role"]):
            st.markdown(msg["content"])

    user_input = st.chat_input("Nhắn tin cho chuyên viên tư vấn SmartBank...")
    prompt = quick_q or user_input

    if prompt:
        st.session_state.messages.append({"role": "user", "content": prompt})
        with st.chat_message("user"):
            st.markdown(prompt)

        context = (
            f"Bạn là Chuyên viên Tư vấn Khách hàng Cá nhân của ngân hàng SmartBank, giao tiếp lịch sự, ấm áp, xưng 'tôi' và gọi khách là '{cus_name}'. "
            f"Thông số khoản gửi khách đang tính: Gốc {res['dep']:,.0f} VNĐ, kỳ hạn {months} tháng, tổng lãi suất {res['eff']:.2f}%/năm, "
            f"hình thức '{pay_mode}', lãi dự kiến {res['int']:,.0f} VNĐ, tổng nhận đáo hạn {res['final']:,.0f} VNĐ (ngày {res['end_d'].strftime('%d/%m/%Y')}), "
            f"lãi rút trước hạn {res['early']:,.0f} VNĐ. "
            f"Danh mục dịch vụ SmartBank để bạn chủ động tư vấn khi phù hợp: "
            f"1) Tiết kiệm Online (+0.3%/năm so với tại quầy); "
            f"2) Tiết kiệm Tích lũy gửi góp hàng tháng; "
            f"3) Vay cầm cố sổ tiết kiệm (hạn mức tới 95% giá trị sổ, giải ngân 5 phút, giúp khách có tiền gấp mà vẫn giữ nguyên lãi suất sổ); "
            f"4) Mở thẻ tín dụng hạn mức tự động dựa trên sổ tiết kiệm (miễn chứng minh thu nhập); "
            f"5) Đặc quyền SmartBank Priority/VIP (+0.5%/năm, miễn phí chuyển tiền, phòng chờ sân bay) cho khách gửi từ 500 triệu VNĐ."
        )
        with st.chat_message("assistant"):
            with st.spinner("Chuyên viên đang soạn tư vấn..."):
                try:
                    reply = ask_ai(api_key, context, st.session_state.messages[:-1], prompt)
                    st.markdown(reply)
                    st.session_state.messages.append({"role": "assistant", "content": reply})
                except urllib.error.HTTPError as e:
                    st.error(f"Lỗi API ({e.code}): Vui lòng kiểm tra lại API Key.")
                except Exception as e:
                    st.error(f"Lỗi kết nối: {e}")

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

st.title("🏦 SmartBank - Hệ Thống Hoạch Định & Trợ Lý AI Tiền Gửi")
st.caption("Công cụ hỗ trợ Giao dịch viên tư vấn & Khách hàng tối ưu hóa dòng tiền")

with st.sidebar:
    st.header("🔐 Mở Khóa Trợ Lý AI")
    user_pass = st.text_input("Nhập mật khẩu:", type="password", placeholder="Nhập mật khẩu...")
    is_unlocked = (user_pass == APP_PASSWORD)
    if user_pass and not is_unlocked: st.error("❌ Sai mật khẩu!")
    elif is_unlocked: st.success("✅ Đã mở khóa Chatbot")

    secret_key = st.secrets.get("GEMINI_API_KEY", "") if hasattr(st, "secrets") else ""
    api_key = secret_key if secret_key else (st.text_input("Dán Gemini API Key:", type="password") if is_unlocked else "")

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

