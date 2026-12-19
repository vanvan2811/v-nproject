from __future__ import annotations
from dataclasses import dataclass
from decimal import Decimal, ROUND_HALF_UP
from typing import Any
import json, os, uuid, requests
import streamlit as st

st.set_page_config(page_title="SpeedyBite | Fast Food & AI", page_icon="🍔", layout="wide")

D = Decimal
ZERO, MONEY_UNIT, VAT_RATE = D("0"), D("1"), D("0.08")
FREE_SHIP_LIMIT, SHIP_FEE = D("150000"), D("20000")
GEMINI_URL = "https://googleapis.com"

@dataclass(frozen=True)
class MenuItem:
    id: str
    name: str
    cat: str
    price: Decimal
    kcal: int
    desc: str
    emoji: str

MENU: tuple[MenuItem, ...] = (
    MenuItem("FF01", "Burger Bò Phô Mai Đặc Biệt", "Món chính", D("65000"), 580, "Bò Úc nướng 150g, phô mai Cheddar, rau giòn.", "🍔"),
    MenuItem("FF02", "Gà Rán Giòn Cay (2 Miếng)", "Món chính", D("72000"), 640, "Gà tươi tẩm gia vị cay giòn rụm bên ngoài.", "🍗"),
    MenuItem("FF03", "Pizza Hải Sản Pesto (Cỡ Vừa)", "Món chính", D("129000"), 890, "Tôm mực tươi, sốt Pesto và phô mai Mozzarella.", "🍕"),
    MenuItem("FF04", "Gà Cuộn Tortilla Tiêu Đen", "Món chính", D("55000"), 430, "Ức gà áp chảo cuộn bánh mềm, ít dầu mỡ.", "🌯"),
    MenuItem("FF05", "Khoai Tây Chiên Lắc Phô Mai", "Món kèm", D("35000"), 380, "Khoai tây chiên giòn phủ bột phô mai béo ngậy.", "🍟"),
    MenuItem("FF06", "Trà Đào Cam Sả Giải Nhiệt", "Đồ uống", D("32000"), 140, "Trà đen ủ lạnh thanh mát, đào giòn và cam sả.", "🍹"),
    MenuItem("FF07", "Coca-Cola Tươi Mát Lạnh", "Đồ uống", D("22000"), 160, "Nước ngọt có gas mát lạnh giải ngấy đồ chiên.", "🥤"),
    MenuItem("FF08", "Sữa Lắc Socola Bỉ Kem Tươi", "Đồ uống", D("45000"), 410, "Socola đen xay mịn cùng sữa tươi và kem béo.", "🧋"),
)
MENU_MAP = {m.id: m for m in MENU}

def fmt_vnd(val: Decimal) -> str:
    return f"{val.quantize(MONEY_UNIT, rounding=ROUND_HALF_UP):,}đ".replace(",", ".")

def calc_bill(cart: dict[str, int], promo: str, ship_mode: str) -> dict[str, Any]:
    sub = sum((MENU_MAP[k].price * D(q) for k, q in cart.items() if q > 0), ZERO)
    items = sum(q for q in cart.values() if q > 0)
    kcal = sum(MENU_MAP[k].kcal * q for k, q in cart.items() if q > 0)
    if sub == ZERO:
        return {"sub": ZERO, "disc": ZERO, "vat": ZERO, "ship": ZERO, "total": ZERO, "items": 0, "kcal": 0}
    code = promo.strip().upper()
    disc = (sub * D("0.10")).quantize(MONEY_UNIT, rounding=ROUND_HALF_UP) if code == "SPEEDY10" else (D("20000") if code == "COMBO20" and sub >= D("120000") else ZERO)
    taxable = max(ZERO, sub - disc)
    vat = (taxable * VAT_RATE).quantize(MONEY_UNIT, rounding=ROUND_HALF_UP)
    ship = ZERO if (ship_mode == "Nhận tại quầy" or code == "FREESHIP" or sub >= FREE_SHIP_LIMIT) else SHIP_FEE
    return {"sub": sub, "disc": disc, "vat": vat, "ship": ship, "total": taxable + vat + ship, "items": items, "kcal": kcal}

def ask_ai(api_key: str, model: str, cart: dict[str, int], bill: dict[str, Any], history: list[dict[str, str]], prompt: str) -> str:
    if not api_key.strip():
        raise ValueError("Vui lòng nhập Gemini API Key ở thanh bên trái để dùng Chatbot.")
    menu_txt = "\n".join(f"- {m.name} ({m.cat}): {fmt_vnd(m.price)}, {m.kcal} kcal" for m in MENU)
    cart_txt = ", ".join(f"{MENU_MAP[k].name} x{q}" for k, q in cart.items() if q > 0) or "Trống"
    sys_prompt = (
        f"Bạn là nhân viên tư vấn của quán thức ăn nhanh SpeedyBite. Trả lời ngắn gọn, thân thiện.\n"
        f"Thực đơn:\n{menu_txt}\nMã giảm giá: SPEEDY10 (giảm 10%), COMBO20 (giảm 20k đơn từ 120k), FREESHIP (miễn ship đơn từ 150k).\n"
        f"Giỏ hàng hiện tại: {cart_txt} | Tạm tính: {fmt_vnd(bill['sub'])} | Tổng calo: {bill['kcal']} kcal."
    )
    contents = [{"role": "user" if m["role"] == "user" else "model", "parts": [{"text": m["content"]}]} for m in history[-6:]]
    contents.append({"role": "user", "parts": [{"text": prompt}]})
    res = requests.post(
        f"{GEMINI_URL}/{model}:generateContent?key={api_key.strip()}",
        json={"systemInstruction": {"parts": [{"text": sys_prompt}]}, "contents": contents},
        timeout=25,
    )
    if res.status_code != 200:
        raise RuntimeError(f"Lỗi AI ({res.status_code}): {res.text}")
    return res.json()["candidates"][0]["content"]["parts"][0]["text"].strip()

if "cart" not in st.session_state:
    st.session_state.cart = {m.id: 0 for m in MENU}
if "orders" not in st.session_state:
    st.session_state.orders = []
if "chat" not in st.session_state:
    st.session_state.chat = [{"role": "assistant", "content": "Chào bạn đến với **SpeedyBite**! 🍔 Bạn cần tư vấn combo tiết kiệm hay món ít calo?"}]

st.title("🍔 SpeedyBite — Đặt Thức Ăn Nhanh & Tư Vấn AI")
st.caption("Giao nhanh 30 phút • Miễn phí vận chuyển cho đơn từ 150.000đ")

with st.sidebar:
    st.header("🎁 Mã Khuyến Mãi")
    st.info("**SPEEDY10**: Giảm 10%\n\n**COMBO20**: Giảm 20k đơn ≥ 120k\n\n**FREESHIP**: Miễn phí ship")
    st.divider()
    st.header("🤖 Trợ Lý AI")
    api_key = st.text_input("Gemini API Key", value=os.getenv("GEMINI_API_KEY", ""), type="password")
    model_name = st.text_input("Model", value="gemini-2.5-flash")
    if st.button("🗑️ Xóa giỏ hàng", use_container_width=True):
        st.session_state.cart = {m.id: 0 for m in MENU}
        st.rerun()

col_main, col_cart = st.columns([1.7, 1.0], gap="large")

with col_main:
    tab1, tab2, tab3 = st.tabs(["🍽️ Thực Đơn", "💬 Chatbot Tư Vấn", "🧾 Đơn Đã Đặt"])

    with tab1:
        cat = st.radio("Danh mục", ["Tất cả", "Món chính", "Món kèm", "Đồ uống"], horizontal=True, label_visibility="collapsed")
        items = [m for m in MENU if cat == "Tất cả" or m.cat == cat]
        cols = st.columns(2)
        for i, m in enumerate(items):
            with cols[i % 2]:
                with st.container(border=True):
                    st.markdown(f"### {m.emoji} {m.name}")
                    st.caption(f"{m.cat} • {m.kcal} kcal")
                    st.write(m.desc)
                    c1, c2 = st.columns([1.2, 1.0])
                    c1.markdown(f"**Giá:** :orange[{fmt_vnd(m.price)}]")
                    qty = c2.number_input("SL", 0, 50, st.session_state.cart[m.id], key=f"q_{m.id}", label_visibility="collapsed")
                    if qty != st.session_state.cart[m.id]:
                        st.session_state.cart[m.id] = int(qty)
                        st.rerun()

    with tab2:
        b1, b2 = st.columns(2)
        q_btn = None
        if b1.button("🍱 Gợi ý Combo dưới 120k", use_container_width=True):
            q_btn = "Gợi ý giúp tôi 1 combo gồm món chính và nước uống dưới 120.000đ."
        if b2.button("🥗 Thực đơn ít Calo nhất", use_container_width=True):
            q_btn = "Tôi muốn ăn ít calo thì nên chọn món ăn và nước nào?"
        for msg in st.session_state.chat:
            with st.chat_message(msg["role"]):
                st.markdown(msg["content"])
        user_txt = q_btn or st.chat_input("Hỏi nhân viên tư vấn SpeedyBite...")
        if user_txt:
            st.session_state.chat.append({"role": "user", "content": user_txt})
            with st.chat_message("user"):
                st.markdown(user_txt)
            with st.chat_message("assistant"):
                with st.spinner("Đang tư vấn..."):
                    try:
                        bill_now = calc_bill(st.session_state.cart, "", "Giao tận nơi")
                        ans = ask_ai(api_key, model_name.strip(), st.session_state.cart, bill_now, st.session_state.chat[:-1], user_txt)
                        st.markdown(ans)
                        st.session_state.chat.append({"role": "assistant", "content": ans})
                    except Exception as e:
                        st.error(str(e))

    with tab3:
        if not st.session_state.orders:
            st.info("Chưa có đơn hàng nào.")
        for o in reversed(st.session_state.orders):
            with st.container(border=True):
                st.markdown(f"**Mã đơn `{o['id']}`** — {o['name']} ({o['phone']}) • :green[**{o['total']}**]")
                st.caption(o["detail"])

with col_cart:
    with st.container(border=True):
        st.subheader("🛒 Giỏ Hàng")
        ship_mode = st.radio("Nhận món", ["Giao tận nơi", "Nhận tại quầy"], horizontal=True)
        promo = st.text_input("Mã giảm giá", placeholder="SPEEDY10, COMBO20, FREESHIP")
        bill = calc_bill(st.session_state.cart, promo, ship_mode)

        if bill["items"] == 0:
            st.info("Giỏ hàng trống. Hãy chọn món bên trái!")
        else:
            if ship_mode == "Giao tận nơi" and bill["ship"] > ZERO:
                st.progress(min(1.0, float(bill["sub"] / FREE_SHIP_LIMIT)))
                st.caption(f"Mua thêm **{fmt_vnd(FREE_SHIP_LIMIT - bill['sub'])}** để được **Freeship**!")
            st.divider()
            for k, q in st.session_state.cart.items():
                if q > 0:
                    m = MENU_MAP[k]
                    r1, r2, r3 = st.columns([2.2, 1.1, 0.5])
                    r1.markdown(f"**{m.name}** (`x{q}`)")
                    r2.write(fmt_vnd(m.price * D(q)))
                    if r3.button("❌", key=f"d_{k}"):
                        st.session_state.cart[k] = 0
                        st.rerun()
            st.divider()
            st.write(f"Tạm tính ({bill['items']} món • {bill['kcal']} kcal): **{fmt_vnd(bill['sub'])}**")
            if bill["disc"] > ZERO:
                st.write(f"Giảm giá: :green[**-{fmt_vnd(bill['disc'])}**]")
            st.write(f"VAT (8%): **{fmt_vnd(bill['vat'])}**")
            st.write(f"Phí ship: **{'Miễn phí' if bill['ship'] == ZERO else fmt_vnd(bill['ship'])}**")
            st.markdown(f"### Tổng cộng: :orange[{fmt_vnd(bill['total'])}]")

            with st.form("order_form", clear_on_submit=True):
                c_name = st.text_input("Họ tên *")
                c_phone = st.text_input("Số điện thoại *")
                c_addr = st.text_input("Địa chỉ giao hàng")
                if st.form_submit_button("✅ ĐẶT MÓN NGAY", type="primary", use_container_width=True):
