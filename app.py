from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal, ROUND_HALF_UP
from typing import Any
import os
import uuid
import requests
import streamlit as st

# ==============================================================================
# 1. CẤU HÌNH HỆ THỐNG & HẰNG SỐ
# ==============================================================================
st.set_page_config(
    page_title="SpeedyBite | Đặt Thức Ăn Nhanh & Tư Vấn AI",
    page_icon="🍔",
    layout="wide",
    initial_sidebar_state="expanded",
)

D = Decimal
ZERO = D("0")
MONEY_UNIT = D("1")
VAT_RATE = D("0.08")
FREE_SHIP_LIMIT = D("150000")
SHIP_FEE = D("20000")
GEMINI_BASE_URL = "https://googleapis.com"

# ==============================================================================
# 2. TẦNG DỮ LIỆU THỰC ĐƠN (DOMAIN MODELS)
# ==============================================================================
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
MENU_MAP: dict[str, MenuItem] = {m.id: m for m in MENU}

# ==============================================================================
# 3. TẦNG NGHIỆP VỤ TÍNH TIỀN & AI SERVICE
# ==============================================================================
def fmt_vnd(val: Decimal) -> str:
    return f"{val.quantize(MONEY_UNIT, rounding=ROUND_HALF_UP):,}đ".replace(",", ".")

def calc_bill(cart: dict[str, int], promo: str, ship_mode: str) -> dict[str, Any]:
    sub = sum((MENU_MAP[k].price * D(q) for k, q in cart.items() if q > 0), ZERO)
    items = sum(q for q in cart.values() if q > 0)
    kcal = sum(MENU_MAP[k].kcal * q for k, q in cart.items() if q > 0)
    if sub == ZERO:
        return {"sub": ZERO, "disc": ZERO, "vat": ZERO, "ship": ZERO, "total": ZERO, "items": 0, "kcal": 0}

    code = promo.strip().upper()
    if code == "SPEEDY10":
        disc = (sub * D("0.10")).quantize(MONEY_UNIT, rounding=ROUND_HALF_UP)
    elif code == "COMBO20" and sub >= D("120000"):
        disc = D("20000")
    else:
        disc = ZERO

    taxable = max(ZERO, sub - disc)
    vat = (taxable * VAT_RATE).quantize(MONEY_UNIT, rounding=ROUND_HALF_UP)
    is_free_ship = (ship_mode == "Nhận tại quầy") or (code == "FREESHIP") or (sub >= FREE_SHIP_LIMIT)
    ship = ZERO if is_free_ship else SHIP_FEE

    return {
        "sub": sub,
        "disc": disc,
        "vat": vat,
        "ship": ship,
        "total": taxable + vat + ship,
        "items": items,
        "kcal": kcal,
    }

def ask_ai(
    api_key: str,
    model: str,
    cart: dict[str, int],
    bill: dict[str, Any],
    history: list[dict[str, str]],
    prompt: str,
) -> str:
    clean_key = api_key.strip()
    if not clean_key:
        raise ValueError("Vui lòng mở thanh bên trái (>>) và dán Gemini API Key để kích hoạt Chatbot.")

    menu_txt = "\n".join(f"- {m.name} ({m.cat}): {fmt_vnd(m.price)}, {m.kcal} kcal" for m in MENU)
    cart_txt = ", ".join(f"{MENU_MAP[k].name} x{q}" for k, q in cart.items() if q > 0) or "Chưa chọn món"
    sys_prompt = (
        "Bạn là nhân viên tư vấn đặt món của chuỗi thức ăn nhanh SpeedyBite. "
        "Trả lời thân thiện, súc tích bằng tiếng Việt.\n"
        f"Thực đơn hiện có:\n{menu_txt}\n"
        "Mã ưu đãi: SPEEDY10 (giảm 10%), COMBO20 (giảm 20.000đ đơn từ 120.000đ), FREESHIP (miễn ship đơn từ 150.000đ).\n"
        f"Giỏ hàng hiện tại của khách: {cart_txt} | Tạm tính: {fmt_vnd(bill['sub'])} | Tổng calo: {bill['kcal']} kcal."
    )

    contents: list[dict[str, Any]] = []
    for msg in history[-6:]:
        role = "user" if msg["role"] == "user" else "model"
        contents.append({"role": role, "parts": [{"text": msg["content"]}]})
    contents.append({"role": "user", "parts": [{"text": prompt}]})

    payload = {
        "systemInstruction": {"parts": [{"text": sys_prompt}]},
        "contents": contents,
        "generationConfig": {"temperature": 0.5, "maxOutputTokens": 800},
    }

    clean_model = model.strip().removeprefix("models/")
    candidate_models = [clean_model]
    for fallback in ("gemini-2.5-flash", "gemini-2.5-flash-lite", "gemini-2.0-flash"):
        if fallback not in candidate_models:
            candidate_models.append(fallback)

    last_error = ""
    for m_name in candidate_models:
        url = f"{GEMINI_BASE_URL}/{m_name}:generateContent?key={clean_key}"
        res = requests.post(url, json=payload, timeout=25)
        if res.status_code == 200:
            data = res.json()
            candidates = data.get("candidates", [])
            if candidates:
                parts = candidates[0].get("content", {}).get("parts", [])
                return "".join(p.get("text", "") for p in parts).strip()
        try:
            err_msg = res.json().get("error", {}).get("message", res.text)
        except Exception:
            err_msg = res.text
        last_error = f"Lỗi AI ({res.status_code} - {m_name}): {err_msg}"
        if res.status_code != 404:
            break

    raise RuntimeError(last_error)

# ==============================================================================
# 4. KHỞI TẠO SESSION STATE
# ==============================================================================
def init_state() -> None:
    if "cart" not in st.session_state:
        st.session_state.cart = {m.id: 0 for m in MENU}
    if "orders" not in st.session_state:
        st.session_state.orders = []
    if "last_order_msg" not in st.session_state:
        st.session_state.last_order_msg = ""
    if "chat" not in st.session_state:
        st.session_state.chat = [
            {
                "role": "assistant",
                "content": "Chào bạn đến với **SpeedyBite**! 🍔 Bạn cần tư vấn combo tiết kiệm hay món ít calo?",
            }
        ]

init_state()

# ==============================================================================
# 5. CÁC THÀNH PHẦN GIAO DIỆN (UI COMPONENTS)
# ==============================================================================
def render_menu_tab() -> None:
    cat = st.radio(
        "Danh mục",
        ["Tất cả", "Món chính", "Món kèm", "Đồ uống"],
        horizontal=True,
        label_visibility="collapsed",
    )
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
                qty = c2.number_input(
                    "SL",
                    min_value=0,
                    max_value=50,
                    value=st.session_state.cart[m.id],
                    step=1,
                    key=f"q_{m.id}",
                    label_visibility="collapsed",
                )
                if qty != st.session_state.cart[m.id]:
                    st.session_state.cart[m.id] = int(qty)
                    st.rerun()

def render_chat_tab(api_key: str, model_name: str) -> None:
    b1, b2 = st.columns(2)
    q_btn = None
    if b1.button("🍱 Gợi ý Combo dưới 120k", use_container_width=True):
        q_btn = "Gợi ý giúp tôi 1 combo gồm món chính và đồ uống ngon nhất dưới 120.000đ."
    if b2.button("🥗 Thực đơn ít Calo nhất", use_container_width=True):
        q_btn = "Tôi đang kiểm soát cân nặng, nên chọn món ăn và nước nào ít calo nhất?"

    for msg in st.session_state.chat:
        with st.chat_message(msg["role"]):
            st.markdown(msg["content"])

    user_txt = q_btn or st.chat_input("Hỏi nhân viên tư vấn SpeedyBite...")
    if user_txt:
        st.session_state.chat.append({"role": "user", "content": user_txt})
        with st.chat_message("user"):
            st.markdown(user_txt)

        with st.chat_message("assistant"):
            with st.spinner("Nhân viên tư vấn đang kiểm tra thực đơn..."):
                try:
                    current_bill = calc_bill(st.session_state.cart, "", "Giao tận nơi")
                    ans = ask_ai(
                        api_key=api_key,
                        model=model_name,
                        cart=st.session_state.cart,
                        bill=current_bill,
                        history=st.session_state.chat[:-1],
                        prompt=user_txt,
                    )
                    st.markdown(ans)
                    st.session_state.chat.append({"role": "assistant", "content": ans})
                except Exception as exc:
                    st.error(str(exc))

def render_orders_tab() -> None:
    if not st.session_state.orders:
