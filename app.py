from dataclasses import dataclass, field
from decimal import Decimal, ROUND_HALF_UP
from datetime import datetime
from typing import Dict, List, Optional
import uuid


@dataclass(frozen=True)
class MenuItem:
    """Đại diện cho một món ăn trong thực đơn (Bất biến - Immutable)."""
    id: str
    name: str
    price: Decimal
    category: str = "Món chính"

    def __post_init__(self):
        if self.price < Decimal("0"):
            raise ValueError(f"Giá món '{self.name}' không thể âm.")


@dataclass
class OrderItem:
    """Đại diện cho một dòng món ăn khách đã gọi."""
    item: MenuItem
    quantity: int

    def __post_init__(self):
        if self.quantity <= 0:
            raise ValueError("Số lượng món phải lớn hơn 0.")

    @property
    def subtotal(self) -> Decimal:
        return self.item.price * Decimal(self.quantity)


class Menu:
    """Quản lý danh sách thực đơn của nhà hàng."""
    def __init__(self):
        self._items: Dict[str, MenuItem] = {}

    def add_item(self, item: MenuItem) -> None:
        if item.id in self._items:
            raise KeyError(f"Mã món '{item.id}' đã tồn tại.")
        self._items[item.id] = item

    def get_item(self, item_id: str) -> MenuItem:
        if item_id not in self._items:
            raise KeyError(f"Không tìm thấy món có mã '{item_id}'.")
        return self._items[item_id]

    def display_menu(self) -> None:
        print("\n" + "=" * 45)
        print(f"{'THỰC ĐƠN NHÀ HÀNG':^45}")
        print("=" * 45)
        for item in self._items.values():
            print(f"[{item.id:<5}] {item.name:<25} {item.price:>10,.0f} đ")
        print("=" * 45 + "\n")


class Order:
    """Xử lý nghiệp vụ giỏ hàng, tính thuế, chiết khấu và xuất hóa đơn."""
    VAT_RATE = Decimal("0.08")  # Thuế VAT 8%

    def __init__(self, table_number: str):
        self.order_id: str = str(uuid.uuid4())[:8].upper()
        self.table_number: str = table_number
        self.created_at: datetime = datetime.now()
        self._items: Dict[str, OrderItem] = {}
        self.discount_percent: Decimal = Decimal("0")

    def add_item(self, menu_item: MenuItem, quantity: int = 1) -> None:
        if quantity <= 0:
            raise ValueError("Số lượng thêm vào phải lớn hơn 0.")
        
        if menu_item.id in self._items:
            self._items[menu_item.id].quantity += quantity
        else:
            self._items[menu_item.id] = OrderItem(item=menu_item, quantity=quantity)

    def remove_item(self, item_id: str, quantity: Optional[int] = None) -> None:
        """Xóa bớt số lượng hoặc xóa hẳn món khỏi đơn."""
        if item_id not in self._items:
            raise KeyError(f"Món '{item_id}' chưa có trong đơn hàng.")

        if quantity is None or self._items[item_id].quantity <= quantity:
            del self._items[item_id]
        else:
            self._items[item_id].quantity -= quantity

    def apply_discount(self, percent: float) -> None:
        if not (0 <= percent <= 100):
            raise ValueError("Phần trăm giảm giá phải từ 0 đến 100.")
        self.discount_percent = Decimal(str(percent))

    @property
    def subtotal(self) -> Decimal:
        """Tổng tiền hàng trước thuế và giảm giá."""
        return sum((oi.subtotal for oi in self._items.values()), Decimal("0"))

    @property
    def discount_amount(self) -> Decimal:
        amount = self.subtotal * (self.discount_percent / Decimal("100"))
        return amount.quantize(Decimal("1"), rounding=ROUND_HALF_UP)

    @property
    def taxable_amount(self) -> Decimal:
        return self.subtotal - self.discount_amount

    @property
    def vat_amount(self) -> Decimal:
        amount = self.taxable_amount * self.VAT_RATE
        return amount.quantize(Decimal("1"), rounding=ROUND_HALF_UP)

    @property
    def grand_total(self) -> Decimal:
        """Tổng tiền khách phải thanh toán cuối cùng."""
        return self.taxable_amount + self.vat_amount

    def print_receipt(self) -> None:
        if not self._items:
            print("Đơn hàng trống. Không thể xuất hóa đơn.")
            return

        width = 52
        print("\n" + "=" * width)
        print(f"{'HÓA ĐƠN THANH TOÁN':^{width}}")
        print(f"Mã HĐ: #{self.order_id:<15} Bàn: {self.table_number}")
        print(f"Thời gian: {self.created_at.strftime('%d/%m/%Y %H:%M:%S')}")
        print("-" * width)
        print(f"{'Tên món':<22} {'SL':>4} {'Đơn giá':>11} {'Thành tiền':>12}")
        print("-" * width)

        for oi in self._items.values():
            print(
                f"{oi.item.name:<22} "
                f"{oi.quantity:>4} "
                f"{oi.item.price:>11,.0f} "
                f"{oi.subtotal:>12,.0f}"
            )

        print("-" * width)
        print(f"{'Tạm tính:':<38} {self.subtotal:>11,.0f} đ")
        if self.discount_percent > 0:
            print(f"{f'Giảm giá ({self.discount_percent}%):':<38} -{self.discount_amount:>10,.0f} đ")
        print(f"{f'Thuế VAT ({int(self.VAT_RATE * 100)}%):':<38} {self.vat_amount:>11,.0f} đ")
        print("=" * width)
        print(f"{'TỔNG THANH TOÁN:':<38} {self.grand_total:>11,.0f} đ")
        print("=" * width + "\n")


# ==========================================
# CHẠY THỬ NGHIỆM HỆ THỐNG (ENTRY POINT)
# ==========================================
if __name__ == "__main__":
    # 1. Khởi tạo thực đơn chuẩn
    restaurant_menu = Menu()
    restaurant_menu.add_item(MenuItem("PHO01", "Phở Bò Đặc Biệt", Decimal("75000")))
    restaurant_menu.add_item(MenuItem("BUN02", "Bún Chả Hà Nội", Decimal("65000")))
    restaurant_menu.add_item(MenuItem("NEM03", "Nem Cua Bể (2 cái)", Decimal("45000"), "Khai vị"))
    restaurant_menu.add_item(MenuItem("DRK01", "Trà Đá", Decimal("5000"), "Đồ uống"))
    restaurant_menu.add_item(MenuItem("DRK02", "Nước Ép Cam", Decimal("35000"), "Đồ uống"))

    # Hiển thị thực đơn
    restaurant_menu.display_menu()

    # 2. Khách ở Bàn 05 bắt đầu gọi món
    order_table_5 = Order(table_number="Bàn 05")
    order_table_5.add_item(restaurant_menu.get_item("PHO01"), quantity=2)
    order_table_5.add_item(restaurant_menu.get_item("NEM03"), quantity=1)
    order_table_5.add_item(restaurant_menu.get_item("DRK02"), quantity=2)

    # Khách đổi ý: gọi thêm 1 Phở, bớt 1 Nước Ép Cam
    order_table_5.add_item(restaurant_menu.get_item("PHO01"), quantity=1)
    order_table_5.remove_item("DRK02", quantity=1)

    # Áp dụng mã giảm giá 10% cho khách thân thiết
    order_table_5.apply_discount(10)

    # 3. Xuất hóa đơn tính tiền
    order_table_5.print_receipt()

