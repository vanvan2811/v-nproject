                months=int(months),
                payment_mode=payment_mode,
                base_rate=rate_decimal,
                bonus_rate=bonus_decimal,
                monthly_deposit=monthly_decimal,
                inflation=inflation_decimal,
            )
            with st.chat_message("assistant"):
                with st.spinner("SmartBank AI đang phân tích..."):
                    try:
                        answer = ask_gemini(
                            api_key=api_key,
                            model=model_name.strip(),
                            system_context=context,
                            history=st.session_state.chat_messages[:-1],
                            user_message=user_prompt,
                        )
                        st.markdown(answer)
                        st.session_state.chat_messages.append(
                            {"role": "assistant", "content": answer}
                        )
                    except requests.Timeout:
                        st.error("Kết nối AI quá thời gian chờ. Vui lòng thử lại.")
                    except requests.RequestException as exc:
                        st.error(f"Không thể kết nối Gemini API: {exc}")
                    except (RuntimeError, ValueError, KeyError) as exc:
                        st.error(str(exc))

st.divider()
st.caption(
    "SmartBank là ứng dụng mô phỏng phục vụ học tập và tham khảo. "
    "Lãi suất, ưu đãi và kết quả không đại diện cho cam kết của bất kỳ ngân hàng nào."
)
