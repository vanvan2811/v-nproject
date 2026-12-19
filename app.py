from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal, ROUND_HALF_UP
from typing import Any
import json
import os
import uuid
import requests
import streamlit as st

st.set_page_config(
    page_title="SpeedyBite | Đặt Thức Ăn Nhanh Trực Tuyến",
    page_icon="🍔",
    layout="wide",
    initial_sidebar_state="expanded",
)

D = Decimal
ZERO = D("0")
MONEY_UNIT = D("1")
VAT_RATE = D("0.08")
FREE_SHIP_THRESHOLD = D("150000")
SHIPPING_FEE = D("20000")
DEFAULT_GEMINI_MODEL = "gemini-2.5-flash"
GEMINI_API_BASE = "https://googleapis.com"


@dataclass(frozen=True)
class MenuItem:
    item_id: str
    name: str
    category: str
    price: Decimal
    calories: int
    description: str
    badge: str = ""
    image_emoji: str = "🍔"


@dataclass
class OrderSummary:
    subtotal: Decimal
    discount: Decimal
    vat_amount: Decimal
    shipping_fee: Decimal
    grand_total: Decimal
    total_items: int
    total_calories: int


MENU_ITEMS: tuple[MenuItem, ...] = (
    MenuItem(
        item_id="FF01",
        name="Burger Bò Phô Mai Đặc Biệt",
        category="Món chính",
        price=D("65000"),
        calories=580,
        description="Thịt bò Úc nướng lửa hồng 150g, phô mai Cheddar tan chảy và sốt bí truyền.",
        badge="Bán chạy nhất",
        image_emoji="🍔",
    ),
    MenuItem(
        item_id="FF02",
        name="Gà Rán Giòn Cay (2 Miếng)",
        category="Món chính",
        price=D("72000"),
        calories=640,
        description="Gà tươi tẩm bột gia vị cay nồng chiên giòn rụm bên ngoài, mọng nước bên trong.",
        badge="Cay nồng",
        image_emoji="🍗",
    ),
    MenuItem(
        item_id="FF03",
        name="Pizza Hải Sản Pesto (Cỡ Vừa)",
        category="Món chính",
        price=D("129000"),
        calories=890,
        description="Tôm sú, mực khoanh tươi kết hợp sốt húng quế Pesto và phô mai Mozzarella.",
        badge="Mới",
        image_emoji="🍕",
    ),
    MenuItem(
        item_id="FF04",
        name="Gà Cuộn Tortilla Sốt Tiêu Đen",
        category="Món chính",
        price=D("55000"),
        calories=430,
        description="Ức gà nướng áp chảo cuộn bánh Tortilla mềm cùng rau củ tươi và sốt tiêu đen.",
        badge="Ít dầu mỡ",
        image_emoji="🌯",
    ),
    MenuItem(
        item_id="FF05",
        name="Khoai Tây Chiên Lắc Phô Mai (Lớn)",
        category="Món ăn kèm",
        price=D("35000"),
        calories=380,
        description="Khoai tây cắt múi chiên vàng giòn, phủ lớp bột phô mai béo ngậy thơm lừng.",
        badge="Gợi ý kèm",
        image_emoji="🍟",
    ),
    MenuItem(
        item_id="FF06",
        name="Trà Đào Cam Sả Giải Nhiệt",
        category="Đồ uống",
        price=D("32000"),
        calories=140,
        description="Trà đen ủ lạnh thanh mát kết hợp đào giòn ngọt, cam vàng và hương sả tự nhiên.",
        badge="Giải ngấy",
        image_emoji="🍹",
    ),
    MenuItem(
        item_id="FF07",
        name="Coca-Cola Tươi Mát Lạnh (Ly Lớn)",
        category="Đồ uống",
        price=D("22000"),
        calories=160,
        description="Nước ngọt có gas mát lạnh sảng khoái giúp cân bằng vị béo của đồ chiên rán.",
        badge="",
        image_emoji="🥤",
    ),
    MenuItem(
        item_id="FF08",
        name="Sữa Lắc Socola Bỉ Kem Tươi",
        category="Đồ uống",
        price=D("45000"),
        calories=410,
        description="Socola đen nguyên chất xay mịn cùng sữa tươi thanh trùng và kem whipping.",
        badge="Yêu thích",
        image_emoji="🧋",
    ),
)

MENU_BY_ID: dict[str, MenuItem] = {item.item_id: item for item in MENU_ITEMS}


def round_vnd(amount: Decimal) -> Decimal:
    return amount.quantize(MONEY_UNIT, rounding=ROUND_HALF_UP)


def format_vnd(amount: Decimal) -> str:
    return f"{round_vnd(amount):,}đ".replace(",", ".")


def calculate_order(
    cart: dict[str, int],
    promo_code: str,
    delivery_type: str,
) -> OrderSummary:
    subtotal = ZERO
    total_items = 0
    total_calories = 0

    for item_id, qty in cart.items():
        if qty > 0 and item_id in MENU_BY_ID:
            item = MENU_BY_ID[item_id]
            subtotal += item.price * D(qty)
            total_items += qty
            total_calories += item.calories * qty

    if subtotal == ZERO:
        return OrderSummary(ZERO, ZERO, ZERO, ZERO, ZERO, 0, 0)

    code = promo_code.strip().upper()
    discount = ZERO
    free_ship_promo = False

    if code == "SPEEDY10":
        discount = round_vnd(subtotal * D("0.10"))
    elif code == "COMBO20" and subtotal >= D("120000"):
        discount = D("20000")
    elif code == "FREESHIP":
        free_ship_promo = True

    taxable_amount = max(ZERO, subtotal - discount)
    vat_amount = round_vnd(taxable_amount * VAT_RATE)

    if delivery_type == "Nhận tại cửa hàng" or free_ship_promo or subtotal >= FREE_SHIP_THRESHOLD:
        shipping = ZERO
    else:
        shipping = SHIPPING_FEE

    grand_total = taxable_amount + vat_amount + shipping

    return OrderSummary(
        subtotal=round_vnd(subtotal),
        discount=round_vnd(discount),
        vat_amount=vat_amount,
        shipping_fee=shipping,
        grand_total=round_vnd(grand_total),
        total_items=total_items,
        total_calories=total_calories,
    )


def build_bot_system_prompt(cart: dict[str, int], summary: OrderSummary) -> str:
    menu_lines = [
        f"- [{m.item_id}] {m.name} ({m.category}): {format_vnd(m.price)} | {m.calories} kcal - {m.description}"
        for m in MENU_ITEMS
    ]
    cart_lines = []
    for item_id, qty in cart.items():
        if qty > 0 and item_id in MENU_BY_ID:
            m = MENU_BY_ID[item_id]
            cart_lines.append(f"- {m.name} x{qty} = {format_vnd(m.price * D(qty))}")

    cart_text = "\n".join(cart_lines) if cart_lines else "Khách hàng chưa chọn món nào."

    return (
        "Bạn là Trợ lý Tư vấn Đặt món của chuỗi thức ăn nhanh SpeedyBite.\n"
        "Phong cách giao tiếp: Thân thiện, nhiệt tình, ngắn gọn, gợi ý combo tiết kiệm và đồ uống giải ngấy.\n"
        "Danh sách thực đơn hiện có của cửa hàng (chỉ tư vấn đúng các món trong danh sách này):\n"
        + "\n".join(menu_lines)
        + "\n\nThông tin khuyến mãi đang áp dụng:\n"
        "- Nhập mã SPEEDY10: Giảm 10% đơn hàng.\n"
        "- Nhập mã COMBO20: Giảm 20.000đ cho đơn từ 120.000đ.\n"
        "- Miễn phí giao hàng cho đơn từ 150.000đ hoặc dùng mã FREESHIP.\n"
        f"\nGiỏ hàng hiện tại của khách:\n{cart_text}\n"
        f"Tổng tạm tính: {format_vnd(summary.subtotal)} | Tổng thanh toán dự kiến: {format_vnd(summary.grand_total)} | Tổng calo: {summary.total_calories} kcal.\n"
        "Quy tắc: Luôn báo rõ giá tiền và lượng calo nếu khách hỏi tư vấn ăn uống, gợi ý thêm món nếu khách sắp đạt mốc Freeship 150.000đ."
    )


def ask_food_assistant(
    api_key: str,
    model: str,
    system_prompt: str,
    history: list[dict[str, str]],
    user_message: str,
) -> str:
    clean_key = api_key.strip()
    if not clean_key:
        raise ValueError("Vui lòng nhập Gemini API Key ở thanh bên trái để kích hoạt Chatbot tư vấn.")

    url = f"{GEMINI_API_BASE}/{model}:generateContent?key={clean_key}"

    contents: list[dict[str, Any]] = []
    for msg in history[-8:]:
        role = "user" if msg["role"] == "user" else "model"
        contents.append({"role": role, "parts": [{"text": msg["content"]}]})
    contents.append({"role": "user", "parts": [{"text": user_message}]})

    payload = {
        "systemInstruction": {"parts": [{"text": system_prompt}]},
        "contents": contents,
        "generationConfig": {
            "temperature": 0.5,
            "maxOutputTokens": 800,
        },
    }

    resp = requests.post(url, json=payload, timeout=25)
    if resp.status_code != 200:
        try:
            err = resp.json().get("error", {}).get("message", resp.text)
        except json.JSONDecodeError:
            err = resp.text
        raise RuntimeError(f"Lỗi kết nối AI ({resp.status_code}): {err}")

    data = resp.json()
    candidates = data.get("candidates", [])
    if not candidates:
        raise RuntimeError("Trợ lý AI không phản hồi. Vui lòng thử lại.")

    parts = candidates[0].get("content", {}).get("parts", [])
    return "".join(p.get("text", "") for p in parts).strip()


WELCOME_MSG = (
    "Chào bạn đến với **SpeedyBite**! 🍔🥤 Bạn đang muốn ăn no bụng, tìm combo tiết kiệm "
    "hay cần tôi gợi ý đồ uống giải ngấy đi kèm? Hãy nhắn cho tôi biết nhé!"
)


def init_session_state() -> None:
    if "cart" not in st.session_state:
        st.session_state.cart = {item.item_id: 0 for item in MENU_ITEMS}
    if "order_history" not in st.session_state:
        st.session_state.order_history = []
    if "food_chat" not in st.session_state:
        st.session_state.food_chat = [{"role": "assistant", "content": WELCOME_MSG}]


init_session_state()

st.title("🍔 SpeedyBite — Hệ Thống Đặt Thức Ăn Nhanh & Tư Vấn AI")
st.caption("Giao nóng giòn trong 30 phút • Miễn phí vận chuyển cho đơn từ 150.000đ")

with st.sidebar:
    st.header("🎁 Ưu Đãi Hôm Nay")
    st.success(
        "**SPEEDY10**: Giảm 10% toàn đơn\n\n"
        "**COMBO20**: Giảm 20.000đ đơn từ 120k\n\n"
        "**FREESHIP**: Miễn phí giao hàng"
    )

    st.divider()
    st.header("🤖 Cấu Hình Chatbot AI")
    api_key = st.text_input(
        "Gemini API Key",
        value=os.getenv("GEMINI_API_KEY", ""),
        type="password",
        placeholder="Dán khóa AIza... tại đây",
    )
    model_name = st.text_input("Model AI", value=DEFAULT_GEMINI_MODEL)

    if st.button("🗑️ Làm mới giỏ hàng", use_container_width=True):
        st.session_state.cart = {item.item_id: 0 for item in MENU_ITEMS}
        st.rerun()

col_left, col_right = st.columns([1.65, 1.0], gap="large")

with col_left:
    tab_menu, tab_bot, tab_orders = st.tabs(
        ["🍽️ Thực Đơn Đặt Món", "💬 Chatbot Tư Vấn Chọn Món", "🧾 Lịch Sử Đơn Hàng"]
    )

    with tab_menu:
