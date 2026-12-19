from __future__ import annotations
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal, ROUND_HALF_UP
from typing import Any
from urllib.parse import quote
import os, uuid, requests
import streamlit as st

st.set_page_config(page_title="Công chúa có cây búa| Đặt Thức Ăn Nhanh & Check Đơn", page_icon="🍔", layout="wide")

D = Decimal
ZERO, MONEY_UNIT, VAT_RATE = D("0"), D("1"), D("0.08")
FREE_SHIP_LIMIT, SHIP_FEE = D("150000"), D("20000")
GEMINI_API = "https://googleapis.com"

def food_img(emoji: str, title: str, bg: str) -> str:
    svg = (
        f'<svg xmlns="http://w3.org" width="600" height="280">'
        f'<rect width="600" height="280" rx="16" fill="{bg}"/>'
        f'<circle cx="300" cy="115" r="68" fill="rgba(255,255,255,0.18)"/>'
        f'<text x="300" y="140" font-size="76" text-anchor="middle">{emoji}</text>'
        f'<text x="300" y="235" font-family="Arial" font-size="24" font-weight="bold" fill="#FFF" text-anchor="middle">{title}</text>'
        f'</svg>'
    )
    return "data:image/svg+xml;utf8," + quote(svg)

@dataclass(frozen=True)
class MenuItem:
    id: str
    name: str
    cat: str
    price: Decimal
    kcal: int
    desc: str
    emoji: str
    img: str

MENU: tuple[MenuItem, ...] = (
    MenuItem("FF01", "Burger Bò Phô Mai Đặc Biệt", "Món chính", D("65000"), 580, "Bò Úc nướng 150g, phô mai Cheddar, rau giòn.", "🍔", food_img("🍔", "BURGER BÒ PHÔ MAI", "#EA580C")),
    MenuItem("FF02", "Gà Rán Giòn Cay (2 Miếng)", "Món chính", D("72000"), 640, "Gà tươi tẩm gia vị cay giòn rụm bên ngoài.", "🍗", food_img("🍗", "GÀ RÁN GIÒN CAY", "#DC2626")),
    MenuItem("FF03", "Pizza Hải Sản Pesto (Cỡ Vừa)", "Món chính", D("129000"), 890, "Tôm mực tươi, sốt Pesto và phô mai Mozzarella.", "🍕", food_img("🍕", "PIZZA HẢI SẢN PESTO", "#D97706")),
    MenuItem("FF04", "Gà Cuộn Tortilla Tiêu Đen", "Món chính", D("55000"), 430, "Ức gà áp chảo cuộn bánh mềm, ít dầu mỡ.", "🌯", food_img("🌯", "GÀ CUỘN TIÊU ĐEN", "#16A34A")),
    MenuItem("FF05", "Khoai Tây Chiên Lắc Phô Mai", "Món kèm", D("35000"), 380, "Khoai tây chiên giòn phủ bột phô mai béo ngậy.", "🍟", food_img("🍟", "KHOAI TÂY PHÔ MAI", "#CA8A04")),
    MenuItem("FF06", "Trà Đào Cam Sả Giải Nhiệt", "Đồ uống", D("32000"), 140, "Trà đen ủ lạnh thanh mát, đào giòn và cam sả.", "🍹", food_img("🍹", "TRÀ ĐÀO CAM SẢ", "#E11D48")),
    MenuItem("FF07", "Coca-Cola Tươi Mát Lạnh", "Đồ uống", D("22000"), 160, "Nước ngọt có gas mát lạnh giải ngấy đồ chiên.", "🥤", food_img("🥤", "COCA-COLA MÁT LẠNH", "#B91C1C")),
    MenuItem("FF08", "Sữa Lắc Socola Bỉ Kem Tươi", "Đồ uống", D("45000"), 410, "Socola đen xay mịn cùng sữa tươi và kem béo.", "🧋", food_img("🧋", "SỮA LẮC SOCOLA BỈ", "#7C2D12")),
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
    clean_key = api_key.strip()
    if not clean_key:
        raise ValueError("Vui lòng mở thanh bên trái (>>) và nhập Gemini API Key để dùng Chatbot.")
    menu_txt = "\n".join(f"- {m.name} ({m.cat}): {fmt_vnd(m.price)}, {m.kcal} kcal" for m in MENU)
    cart_txt = ", ".join(f"{MENU_MAP[k].name} x{q}" for k, q in cart.items() if q > 0) or "Trống"
    sys_prompt = f"Bạn là nhân viên tư vấn quán SpeedyBite. Thực đơn:\n{menu_txt}\nMã: SPEEDY10 (-10%), COMBO20 (-20k đơn >=120k), FREESHIP (miễn ship >=150k).\nGiỏ hàng: {cart_txt} | Tạm tính: {fmt_vnd(bill['sub'])} | Calo: {bill['kcal']} kcal."
    contents = [{"role": "user" if m["role"] == "user" else "model", "parts": [{"text": m["content"]}]} for m in history[-6:]]
    contents.append({"role": "user", "parts": [{"text": prompt}]})
    last_err = ""
    for m_name in list(dict.fromkeys([model.strip(), "gemini-2.5-flash", "gemini-2.5-flash-lite", "gemini-2.0-flash"])):
        res = requests.post(f"{GEMINI_API}/{m_name}:generateContent?key={clean_key}", json={"systemInstruction": {"parts": [{"text": sys_prompt}]}, "contents": contents}, timeout=25)
        if res.status_code == 200:
            return res.json()["candidates"][0]["content"]["parts"][0]["text"].strip()
        last_err = f"Lỗi AI ({res.status_code}): {res.text}"
        if res.status_code != 404:
            break
    raise RuntimeError(last_err)
for key, val in [("cart", {m.id: 0 for m in MENU}), ("orders", []), ("order_ok", ""), ("chat", [{"role": "assistant", "content": "Chào bạn đến với **SpeedyBite**! 🍔 Bạn cần tư vấn combo tiết kiệm hay món ít calo?"}])]:
    if key not in st.session_state:
        st.session_state[key] = val

st.title("🍔 SpeedyBite — Đặt Thức Ăn Nhanh & Check Đơn Trực Tuyến")
if st.session_state.order_ok:
    st.success(st.session_state.order_ok)
    st.balloons()
    st.session_state.order_ok = ""

with st.sidebar:
    st.header("🎁 Mã Khuyến Mãi")
    st.info("**SPEEDY10**: Giảm 10%\n\n**COMBO20**: Giảm 20k đơn ≥ 120k\n\n**FREESHIP**: Miễn phí ship")
    st.divider()
    st.header("🤖 Trợ Lý AI")
    secret_key = st.secrets.get("GEMINI_API_KEY", "") if hasattr(st, "secrets") else ""
    api_key = st.text_input("Gemini API Key", value=os.getenv("GEMINI_API_KEY", secret_key), type="password")
    model_name = st.selectbox("Model AI", ["gemini-2.5-flash", "gemini-2.5-flash-lite", "gemini-2.0-flash"])

col_main, col_cart = st.columns([1.65, 1.0], gap="large")

with col_cart:
    with st.container(border=True):
        st.subheader("🛒 Giỏ Hàng & Tạo Đơn")
        ship_mode = st.radio("Hình thức nhận", ["Giao tận nơi", "Nhận tại quầy"], horizontal=True)
        promo = st.text_input("Mã giảm giá", placeholder="SPEEDY10, COMBO20, FREESHIP")
        bill = calc_bill(st.session_state.cart, promo, ship_mode)
        if bill["items"] == 0:
            st.info("Giỏ hàng trống. Hãy chọn số lượng món ở thực đơn bên trái!")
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
                    if r3.button("❌", key=f"del_{k}"):
                        st.session_state.cart[k] = 0
                        st.rerun()
            st.divider()
            st.write(f"Tạm tính ({bill['items']} món • {bill['kcal']} kcal): **{fmt_vnd(bill['sub'])}**")
            if bill["disc"] > ZERO:
                st.write(f"Giảm giá: :green[**-{fmt_vnd(bill['disc'])}**]")
            st.write(f"VAT (8%): **{fmt_vnd(bill['vat'])}** | Ship: **{'Miễn phí' if bill['ship'] == ZERO else fmt_vnd(bill['ship'])}**")
            st.markdown(f"### Tổng thanh toán: :orange[{fmt_vnd(bill['total'])}]")
            st.divider()
            c_name = st.text_input("Họ tên người nhận *", placeholder="Nguyễn Văn A")
            c_phone = st.text_input("Số điện thoại *", placeholder="0901234567")
            c_addr = st.text_input("Địa chỉ giao hàng *" if ship_mode == "Giao tận nơi" else "Ghi chú nhận tại quầy")
            c_pay = st.selectbox("Thanh toán", ["Tiền mặt (COD)", "Chuyển khoản QR / Ví", "Thẻ ngân hàng"])
            if st.button("✅ XÁC NHẬN ĐẶT HÀNG", type="primary", use_container_width=True):
                if not c_name.strip() or not c_phone.strip():
                    st.error("Vui lòng nhập đầy đủ Họ tên và Số điện thoại.")
                elif ship_mode == "Giao tận nơi" and not c_addr.strip():
                    st.error("Vui lòng nhập địa chỉ giao hàng.")
                else:
                    oid = f"SB-{uuid.uuid4().hex[:5].upper()}"
                    ordered_items = [{"img": MENU_MAP[k].img, "name": MENU_MAP[k].name, "qty": q, "unit_price": fmt_vnd(MENU_MAP[k].price), "line_total": fmt_vnd(MENU_MAP[k].price * D(q))} for k, q in st.session_state.cart.items() if q > 0]
                    st.session_state.orders.append({"id": oid, "time": datetime.now().strftime("%H:%M %d/%m/%Y"), "name": c_name.strip(), "phone": c_phone.strip(), "ship_mode": ship_mode, "addr": c_addr.strip() or "Tại quầy", "pay": c_pay, "sub": fmt_vnd(bill["sub"]), "disc": fmt_vnd(bill["disc"]), "vat": fmt_vnd(bill["vat"]), "ship": "Miễn phí" if bill["ship"] == ZERO else fmt_vnd(bill["ship"]), "total": fmt_vnd(bill["total"]), "items": ordered_items, "status": "Đang chuẩn bị món"})
                    st.session_state.cart = {m.id: 0 for m in MENU}
                    st.session_state.order_ok = f"🎉 Đặt hàng thành công! Mã đơn của bạn là **{oid}**. Mở tab **🧾 Check Đơn** để xem chi tiết!"
                    st.rerun()

with col_main:
    t1, t2, t3 = st.tabs(["🍽️ Thực Đơn", "💬 Chatbot Tư Vấn", f"🧾 Check Đơn ({len(st.session_state.orders)})"])
    with t1:
        cat = st.radio("Danh mục", ["Tất cả", "Món chính", "Món kèm", "Đồ uống"], horizontal=True, label_visibility="collapsed")
        items = [m for m in MENU if cat == "Tất cả" or m.cat == cat]
        cols = st.columns(2)
        for i, m in enumerate(items):
            with cols[i % 2]:
                with st.container(border=True):
                    st.image(m.img, use_container_width=True)
                    st.markdown(f"### {m.emoji} {m.name}")
                    st.caption(f"{m.cat} • {m.kcal} kcal")
                    st.write(m.desc)
                    c1, c2 = st.columns([1.2, 1.0])
                    c1.markdown(f"**Giá:** :orange[{fmt_vnd(m.price)}]")
                    qty = c2.number_input("SL", 0, 50, st.session_state.cart[m.id], key=f"q_{m.id}", label_visibility="collapsed")
                    if qty != st.session_state.cart[m.id]:
                        st.session_state.cart[m.id] = int(qty)
                        st.rerun()
    with t2:
        b1, b2 = st.columns(2)
        q_btn = "Gợi ý combo ngon dưới 120k." if b1.button("🍱 Combo dưới 120k", use_container_width=True) else ("Món nào ít calo nhất?" if b2.button("🥗 Thực đơn ít Calo", use_container_width=True) else None)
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
                        ans = ask_ai(api_key, model_name, st.session_state.cart, calc_bill(st.session_state.cart, "", "Giao tận nơi"), st.session_state.chat[:-1], user_txt)
                        st.markdown(ans)
                        st.session_state.chat.append({"role": "assistant", "content": ans})
                    except Exception as e:
                        st.error(str(e))
    with t3:
        search_q = st.text_input("🔍 Nhập Mã đơn, Tên khách hoặc SĐT để check đơn:", placeholder="Tìm kiếm đơn hàng...")
        filtered = [o for o in reversed(st.session_state.orders) if not search_q.strip() or search_q.strip().lower() in o["id"].lower() or search_q.strip().lower() in o["name"].lower() or search_q.strip() in o["phone"]]
        if not filtered:
            st.info("Chưa có đơn hàng nào.")
        for o in filtered:
            with st.container(border=True):
                st.markdown(f"### 🧾 Mã đơn: `{o['id']}` — Khách: **{o['name']}** ({o['phone']}) • :green[{o['status']}]")
                st.write(f"**Thời gian:** {o['time']} • **Nhận món:** {o['ship_mode']} ({o['addr']}) • **Thanh toán:** {o['pay']}")
                st.divider()
                for it in o["items"]:
                    m1, m2, m3, m4 = st.columns([0.8, 2.0, 1.1, 1.0])
                    m1.image(it["img"], width=60)
                    m2.markdown(f"**{it['name']}**")
                    m3.write(f"SL: **{it['qty']}** x {it['unit_price']}")
                    m4.write(f"**{it['line_total']}**")
                st.divider()
                st.write(f"Tạm tính: **{o['sub']}** | Giảm giá: **-{o['disc']}** | VAT (8%): **{o['vat']}** | Ship: **{o['ship']}** | **Tổng:** :orange[**{o['total']}**]")
                s1, s2, s3 = st.columns(3)
                if s1.button("👨‍🍳 Đang chuẩn bị", key=f"s1_{o['id']}", use_container_width=True):
                    o["status"] = "Đang chuẩn bị món"
                    st.rerun()
                if s2.button("🛵 Đang giao", key=f"s2_{o['id']}", use_container_width=True):
                    o["status"] = "Đang giao hàng"
                    st.rerun()
                if s3.button("✅ Đã giao", key=f"s3_{o['id']}", use_container_width=True):
                    o["status"] = "Đã giao thành công"
                    st.rerun()
