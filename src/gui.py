# src/gui.py
import customtkinter as ctk
import asyncio
from typing import Dict

ctk.set_appearance_mode("Dark")
ctk.set_default_color_theme("blue")

class TradingDashboard(ctk.CTk):
    def __init__(self, watch_targets: dict, strategies_config: dict):
        super().__init__()

        self.watch_targets = watch_targets
        self.strategies_config = strategies_config
        self.price_labels = {}
        self.strat_labels = {}

        self.title("📈 Auto Trading Bot - 실시간 모니터링 대시보드")
        self.geometry("1100x700")

        self.create_widgets()

    def create_widgets(self):
        # -------------------------------------------------------------
        # 1. 상단: 전략별 수익률 카드
        # -------------------------------------------------------------
        top_frame = ctk.CTkFrame(self)
        top_frame.pack(fill="x", padx=15, pady=10)

        title_label = ctk.CTkLabel(top_frame, text="📊 알고리즘 전략별 실시간 수익률", font=("맑은 고딕", 16, "bold"))
        title_label.pack(anchor="w", padx=15, pady=(10, 5))

        cards_frame = ctk.CTkFrame(top_frame, fg_color="transparent")
        cards_frame.pack(fill="x", padx=10, pady=10)

        for name, config in self.strategies_config.items():
            card = ctk.CTkFrame(cards_frame, corner_radius=10)
            card.pack(side="left", expand=True, fill="both", padx=5)

            ctk.CTkLabel(card, text=f"전략: {name}", font=("맑은 고딕", 13, "bold")).pack(pady=(10, 2))
            
            val_label = ctk.CTkLabel(card, text="수익률: +0.00% | 평가금: 1,000,000원", font=("맑은 고딕", 12))
            val_label.pack(pady=(0, 10))
            
            self.strat_labels[name] = val_label

        # -------------------------------------------------------------
        # 2. 하단: 종목별 실시간 시세 테이블
        # -------------------------------------------------------------
        bottom_frame = ctk.CTkFrame(self)
        bottom_frame.pack(fill="both", expand=True, padx=15, pady=10)

        table_title = ctk.CTkLabel(bottom_frame, text="📌 실시간 감시 종목 시세", font=("맑은 고딕", 16, "bold"))
        table_title.pack(anchor="w", padx=15, pady=(10, 5))

        # 헤더
        header_frame = ctk.CTkFrame(bottom_frame, fg_color="#2b2b2b")
        header_frame.pack(fill="x", padx=10, pady=2)
        
        headers = ["종목명(코드)", "현재가", "목표 익절가", "손절가", "상태"]
        widths = [200, 150, 150, 150, 150]

        for text, width in zip(headers, widths):
            lbl = ctk.CTkLabel(header_frame, text=text, width=width, font=("맑은 고딕", 12, "bold"))
            lbl.pack(side="left", padx=5)

        # 스크롤 가능한 종목 리스트 영역
        scroll_frame = ctk.CTkScrollableFrame(bottom_frame)
        scroll_frame.pack(fill="both", expand=True, padx=10, pady=5)

        for code, name in self.watch_targets.items():
            row = ctk.CTkFrame(scroll_frame, fg_color="transparent")
            row.pack(fill="x", pady=2)

            name_lbl = ctk.CTkLabel(row, text=f"{name}({code})", width=200, anchor="w")
            name_lbl.pack(side="left", padx=5)

            curr_lbl = ctk.CTkLabel(row, text="시세 대기중", width=150, text_color="gray")
            curr_lbl.pack(side="left", padx=5)

            target_lbl = ctk.CTkLabel(row, text="-", width=150)
            target_lbl.pack(side="left", padx=5)

            stop_lbl = ctk.CTkLabel(row, text="-", width=150)
            stop_lbl.pack(side="left", padx=5)

            status_lbl = ctk.CTkLabel(row, text="대기", width=150)
            status_lbl.pack(side="left", padx=5)

            # 가격 라벨 보관
            self.price_labels[code] = {
                "curr": curr_lbl,
                "target": target_lbl,
                "stop": stop_lbl,
                "status": status_lbl
            }

    def update_dashboard(self, latest_prices: dict):
        """실시간 시세 및 수익률 화면 반영 함수"""
        # 1. 전략별 수익률 갱신
        for name, config in self.strategies_config.items():
            account = config["account"]
            total_eval = account.balance
            for code, info in account.portfolio.items():
                price = latest_prices.get(code, info["avg_price"])
                total_eval += info["qty"] * price
            
            profit_rate = ((total_eval - account.initial_balance) / account.initial_balance) * 100
            color = "#ff4d4d" if profit_rate > 0 else "#4d94ff" if profit_rate < 0 else "white"
            
            self.strat_labels[name].configure(
                text=f"수익률: {profit_rate:+.2f}% | 평가금: {total_eval:,.0f}원",
                text_color=color
            )

        # 2. 종목별 시세 갱신
        for code, price in latest_prices.items():
            if code in self.price_labels and price > 0:
                target_p = int(price * 1.025)
                stop_p = int(price * 0.985)

                self.price_labels[code]["curr"].configure(text=f"{price:,.0f}원", text_color="#ff4d4d")
                self.price_labels[code]["target"].configure(text=f"{target_p:,.0f}원")
                self.price_labels[code]["stop"].configure(text=f"{stop_p:,.0f}원")
                self.price_labels[code]["status"].configure(text="진입 가능", text_color="#00ff88")