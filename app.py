            with st.form("order_form", clear_on_submit=True):
                c_name = st.text_input("Họ tên *")
                c_phone = st.text_input("Số điện thoại *")
                c_addr = st.text_input("Địa chỉ giao hàng")
                submitted = st.form_submit_button("✅ ĐẶT MÓN NGAY", type="primary", use_container_width=True)
                if submitted:
                    if not c_name.strip() or not c_phone.strip():
                        st.error("Vui lòng nhập Họ tên và Số điện thoại.")
                    else:
                        oid = f"SB-{uuid.uuid4().hex[:5].upper()}"
                        detail = ", ".join(f"{MENU_MAP[k].name} x{q}" for k, q in st.session_state.cart.items() if q > 0)
                        st.session_state.orders.append({"id": oid, "name": c_name, "phone": c_phone, "total": fmt_vnd(bill["total"]), "detail": detail})
                        st.session_state.cart = {m.id: 0 for m in MENU}
                        st.success(f"Đặt hàng thành công! Mã đơn: **{oid}**")
                        st.balloons()
