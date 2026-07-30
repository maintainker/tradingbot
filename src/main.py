# main.py
import os
import json
import asyncio
import websockets
import ssl
import requests
import numpy as np
import threading

from collections import deque
from datetime import datetime


from gui import TradingDashboard
from config import (
    HOST, SOCKET_URL, DEFAULT_WATCH_TARGETS, BUY_FEE_RATE, 
    SELL_FEE_TAX_RATE, TOTAL_FEE_RATE, TRADE_LOG_FILE, LOG_DIR
)
from kiwoom_api import KiwoomRestAPI
from selector import StockSelector


def save_trade_log_to_json(log_data: dict, file_path: str = TRADE_LOG_FILE):
    os.makedirs(os.path.dirname(file_path), exist_ok=True)
    
    logs = []
    if os.path.exists(file_path):
        try:
            with open(file_path, "r", encoding="utf-8") as f:
                logs = json.load(f)
        except Exception:
            logs = []
            
    logs.append(log_data)
    with open(file_path, "w", encoding="utf-8") as f:
        json.dump(logs, f, ensure_ascii=False, indent=4)

# =========================================================
# 전략 엔진 클래스
# =========================================================
class AdvancedStrategyEngine:
    def __init__(self, max_history=100):
        self.price_history = deque(maxlen=max_history)
        self.highest_price_after_buy = 0

    def add_price(self, price: int):
        self.price_history.append(price)

    def reset_trade_state(self):
        self.highest_price_after_buy = 0

    def calculate_expected_net_profit_pct(self, target_gain_pct: float) -> float:
        return round(target_gain_pct - (TOTAL_FEE_RATE * 100), 2)

    def check_trailing_stop_sell(self, current_price: int, buy_price: int, stop_loss_pct: float = -1.5, pullback_pct: float = 1.0) -> str:
        if buy_price <= 0:
            return "HOLD"

        if current_price > self.highest_price_after_buy:
            self.highest_price_after_buy = current_price

        profit_from_buy = ((current_price - buy_price) / buy_price) * 100
        pullback_from_high = ((current_price - self.highest_price_after_buy) / self.highest_price_after_buy) * 100

        if profit_from_buy <= stop_loss_pct:
            return "SELL"

        max_profit_reached = ((self.highest_price_after_buy - buy_price) / buy_price) * 100
        if max_profit_reached >= 1.8 and pullback_from_high <= -pullback_pct:
            return "SELL"

        return "HOLD"

    def check_ma_cross(self, current_price=0, buy_price=0) -> str:
        if buy_price > 0:
            return self.check_trailing_stop_sell(current_price, buy_price)

        prices = list(self.price_history)
        if len(prices) < 40:
            return "HOLD"

        curr_short = np.mean(prices[-5:])
        curr_long = np.mean(prices[-20:])
        prev_short = np.mean(prices[-6:-1])
        prev_long = np.mean(prices[-21:-1])
        filter_ma = np.mean(prices[-40:])

        if current_price <= filter_ma:
            return "HOLD"

        if prev_short <= prev_long and curr_short > curr_long:
            if self.calculate_expected_net_profit_pct(2.5) >= 0.5:
                self.highest_price_after_buy = current_price
                return "BUY"

        return "HOLD"

    def check_rsi(self, current_price=0, buy_price=0) -> str:
        if buy_price > 0:
            return self.check_trailing_stop_sell(current_price, buy_price)

        prices = list(self.price_history)
        if len(prices) < 30:
            return "HOLD"

        trend_ma = np.mean(prices[-30:])
        if current_price < trend_ma:
            return "HOLD"

        deltas = np.diff(prices[-16:])
        gains = np.maximum(deltas, 0)
        losses = np.maximum(-deltas, 0)

        avg_gain = np.mean(gains[-14:])
        avg_loss = np.mean(losses[-14:])
        rsi = 100 if avg_loss == 0 else 100 - (100 / (1 + (avg_gain / avg_loss)))

        if rsi <= 32:
            if self.calculate_expected_net_profit_pct(2.5) >= 0.5:
                self.highest_price_after_buy = current_price
                return "BUY"

        return "HOLD"

    def check_volatility(self, current_price=0, buy_price=0) -> str:
        if buy_price > 0:
            return self.check_trailing_stop_sell(current_price, buy_price, pullback_pct=1.2)

        prices = list(self.price_history)
        if len(prices) < 15:
            return "HOLD"

        window_prices = prices[-10:]
        high, low = max(window_prices), min(window_prices)
        ma15 = np.mean(prices[-15:])

        if current_price < ma15:
            return "HOLD"

        target_breakout = prices[-1] + (high - low) * 0.5
        if current_price >= target_breakout:
            if self.calculate_expected_net_profit_pct(2.5) >= 0.5:
                self.highest_price_after_buy = current_price
                return "BUY"

        return "HOLD"


# =========================================================
# 가상 계좌 관리 클래스
# =========================================================
class KiwoomVirtualAccount:
    def __init__(self, strategy_name: str, initial_balance: float = 1000000.0, save_file="portfolio.json"):
        self.strategy_name = strategy_name
        self.save_file = save_file
        self.initial_balance = initial_balance
        self.trade_logs = []
        self.load_account()

    def load_account(self):
        if os.path.exists(self.save_file):
            with open(self.save_file, "r", encoding="utf-8") as f:
                data = json.load(f)
                self.balance = data.get("balance", self.initial_balance)
                self.portfolio = data.get("portfolio", {})
                self.trade_history = data.get("trade_history", [])
        else:
            self.balance = self.initial_balance
            self.portfolio = {}
            self.trade_history = []
            self.save_account()

    def save_account(self, current_prices: dict = None):
        total_eval = self.balance
        if current_prices:
            for code, info in self.portfolio.items():
                price = current_prices.get(code, info["avg_price"])
                total_eval += info["qty"] * price
        else:
            for code, info in self.portfolio.items():
                total_eval += info["qty"] * info["avg_price"]

        profit_rate = ((total_eval - self.initial_balance) / self.initial_balance) * 100

        data = {
            "strategy": self.strategy_name,
            "updated_at": datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
            "initial_balance": self.initial_balance,
            "balance": self.balance,
            "total_evaluation": total_eval,
            "profit_rate_pct": round(profit_rate, 2),
            "portfolio": self.portfolio,
            "trade_history": self.trade_history
        }
        with open(self.save_file, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=4)

    def buy_stock(self, stk_code: str, stk_name: str, price: float, qty: int):
        total_cost = price * qty
        fee = total_cost * BUY_FEE_RATE
        required_money = total_cost + fee

        if self.balance < required_money or qty <= 0:
            return False

        self.balance -= required_money

        if stk_code in self.portfolio:
            curr_qty = self.portfolio[stk_code]["qty"]
            curr_avg = self.portfolio[stk_code]["avg_price"]
            new_qty = curr_qty + qty
            new_avg = ((curr_qty * curr_avg) + (qty * price) + fee) / new_qty
            self.portfolio[stk_code] = {"name": stk_name, "qty": new_qty, "avg_price": new_avg}
        else:
            self.portfolio[stk_code] = {"name": stk_name, "qty": qty, "avg_price": price}

        time_str = datetime.now().strftime('%H:%M:%S')
        log_msg = f"🔴 [{time_str}] [{self.strategy_name}] [{stk_name}({stk_code})] 매수: {qty}주 @ {price:,.0f}원"
        self.trade_logs.append(log_msg)

        log = {
            "time": datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
            "strategy": self.strategy_name,
            "type": "BUY",
            "code": stk_code,
            "name": stk_name,
            "price": price,
            "qty": qty,
            "total_amount": total_cost,
            "kiwoom_fee": round(fee, 2)
        }
        self.trade_history.append(log)
        self.save_account({stk_code: price})
        save_trade_log_to_json(log)
        return True

    def sell_stock(self, stk_code: str, price: float, qty: int):
        if stk_code not in self.portfolio or self.portfolio[stk_code]["qty"] < qty:
            return False

        stk_name = self.portfolio[stk_code]["name"]
        total_sales = price * qty
        tax_and_fee = total_sales * SELL_FEE_TAX_RATE
        net_sales = total_sales - tax_and_fee

        self.balance += net_sales
        avg_price = self.portfolio[stk_code]["avg_price"]
        net_profit_rate = ((net_sales - (avg_price * qty)) / (avg_price * qty)) * 100

        self.portfolio[stk_code]["qty"] -= qty
        if self.portfolio[stk_code]["qty"] == 0:
            del self.portfolio[stk_code]

        time_str = datetime.now().strftime('%H:%M:%S')
        log_msg = f"🔵 [{time_str}] [{self.strategy_name}] [{stk_name}({stk_code})] 매도: {qty}주 @ {price:,.0f}원 (수익률: {net_profit_rate:+.2f}%)"
        self.trade_logs.append(log_msg)

        log = {
            "time": datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
            "strategy": self.strategy_name,
            "type": "SELL",
            "code": stk_code,
            "name": stk_name,
            "price": price,
            "qty": qty,
            "total_amount": total_sales,
            "net_profit_rate_pct": round(net_profit_rate, 2),
            "kiwoom_tax_and_fee": round(tax_and_fee, 2)
        }
        self.trade_history.append(log)
        self.save_account({stk_code: price})
        save_trade_log_to_json(log)
        return True


# =========================================================
# 실시간 WebSocket 클라이언트
# =========================================================
class KiwoomMultiSimulationClient:
    def __init__(self, uri: str, token: str, watch_targets: dict, initial_balance: float = 1000000.0):
        self.uri = uri
        self.token = token
        self.watch_targets = watch_targets
        self.websocket = None
        self.connected = False
        self.keep_running = True
        self.latest_prices = {}

        self.strategies_config = {
            "MA_CROSS": {
                "account": KiwoomVirtualAccount(
                    "MA_CROSS", 
                    initial_balance, 
                    os.path.join(LOG_DIR, "portfolio_multi_ma.json")
                ),
                "engines": {code: AdvancedStrategyEngine() for code in self.watch_targets.keys()}
            },
            "RSI": {
                "account": KiwoomVirtualAccount(
                    "RSI", 
                    initial_balance, 
                    os.path.join(LOG_DIR, "portfolio_multi_rsi.json")
                ),
                "engines": {code: AdvancedStrategyEngine() for code in self.watch_targets.keys()}
            },
            "VOLATILITY": {
                "account": KiwoomVirtualAccount(
                    "VOLATILITY", 
                    initial_balance, 
                    os.path.join(LOG_DIR, "portfolio_multi_volatility.json")
                ),
                "engines": {code: AdvancedStrategyEngine() for code in self.watch_targets.keys()}
            }
        }

    async def connect(self):
        try:
            ssl_ctx = ssl.create_default_context()
            ssl_ctx.check_hostname = False
            ssl_ctx.verify_mode = ssl.CERT_NONE

            self.websocket = await websockets.connect(
                self.uri, ssl=ssl_ctx, ping_interval=20, ping_timeout=10
            )
            self.connected = True
            print("🌐 WebSocket 서버 연결 성공.")

            login_packet = {"trnm": "LOGIN", "token": self.token}
            await self.send_message(login_packet)
            return True
        except Exception as e:
            print(f"❌ Connection error: {e}")
            return False

    async def send_message(self, message):
        if not self.connected or not self.websocket:
            return
        if not isinstance(message, str):
            message = json.dumps(message)
        await self.websocket.send(message)

    async def subscribe_stocks(self, stk_codes: list):
        await asyncio.sleep(1)
        reg_packet = {
            "trnm": "REG",
            "grp_no": "1",
            "refresh": "1",
            "data": [{"item": stk_codes, "type": ["0B"]}]
        }
        print(f"\n📌 총 {len(stk_codes)}개 종목 실시간 시세 구독 시작")
        await self.send_message(reg_packet)

    async def render_monitoring_report_loop(self):
        """Tkinter GUI 화면 생성 및 실시간 갱신 루프"""
        app = TradingDashboard(self.watch_targets, self.strategies_config)

        # 사용자가 창을 X 버튼으로 닫을 때 안전하게 종료하는 콜백
        def on_closing():
            self.keep_running = False
            app.destroy()

        app.protocol("WM_DELETE_WINDOW", on_closing)

        while self.keep_running:
            try:
                # 1. Tkinter 이벤트 업데이트
                app.update_idletasks()
                app.update()

                # 2. 수신된 시세 데이터가 있으면 GUI 갱신
                if self.latest_prices:
                    app.update_dashboard(self.latest_prices)

                # 3. CPU 점유율을 줄이기 위한 짧은 대기 (0.05초)
                await asyncio.sleep(0.05)
            except Exception:
                # 사용자가 창을 닫았을 때 예외가 발생하면 루프 종료
                break

    async def receive_messages(self):
        while self.keep_running and self.connected and self.websocket:
            try:
                raw_response = await self.websocket.recv()
                response = json.loads(raw_response)
                trnm = response.get("trnm")

                if trnm == "LOGIN":
                    if response.get("return_code") == 0:
                        print("🔑 WebSocket 로그인 성공!")
                        await self.subscribe_stocks(list(self.watch_targets.keys()))

                elif trnm == "PING":
                    await self.send_message(response)

                elif trnm == "REAL":
                    data_list = response.get("data", [])
                    for data in data_list:
                        stk_code = data.get("item")
                        values = data.get("values", {})
                        raw_price = values.get("10")

                        if raw_price and stk_code in self.watch_targets:
                            current_price = abs(int(str(raw_price).replace(",", "")))
                            stk_name = self.watch_targets[stk_code]
                            self.latest_prices[stk_code] = current_price

                            for strat_key, config in self.strategies_config.items():
                                account = config["account"]
                                engine = config["engines"][stk_code]
                                engine.add_price(current_price)

                                buy_price = account.portfolio.get(stk_code, {}).get("avg_price", 0)
                                signal = "HOLD"

                                if strat_key == "MA_CROSS":
                                    signal = engine.check_ma_cross(current_price=current_price, buy_price=buy_price)
                                elif strat_key == "RSI":
                                    signal = engine.check_rsi(current_price=current_price, buy_price=buy_price)
                                elif strat_key == "VOLATILITY":
                                    signal = engine.check_volatility(current_price=current_price, buy_price=buy_price)

                                if signal == "BUY" and account.balance >= current_price and stk_code not in account.portfolio:
                                    invest_amount = account.initial_balance * 0.20
                                    buy_qty = int(invest_amount // (current_price * (1 + BUY_FEE_RATE)))
                                    if buy_qty > 0:
                                        account.buy_stock(stk_code, stk_name, current_price, buy_qty)

                                elif signal == "SELL" and stk_code in account.portfolio:
                                    sell_qty = account.portfolio[stk_code]["qty"]
                                    if account.sell_stock(stk_code, current_price, sell_qty):
                                        engine.reset_trade_state()

                                account.save_account({stk_code: current_price})

            except websockets.ConnectionClosed:
                print("⚠️ WebSocket 연결이 종료되었습니다.")
                break
            except Exception:
                await asyncio.sleep(1)
    async def run(self):
        if await self.connect():
            # GUI 루프 호출을 제거하고 웹소켓 수신만 단독으로 실행
            print("🌐 실시간 데이터 수신 대기 중...")
            await self.receive_messages()
# =========================================================
# 메인 실행 루틴
# =========================================================
async def main():
    requests.packages.urllib3.disable_warnings()

    # 1. 키움 API 통신 모듈 및 토큰 발급
    api_client = KiwoomRestAPI()
    token = api_client.issue_access_token()

    if token:
        # 2. 다중 TR 기반 추천 종목 추출 모듈 실행
        selector = StockSelector(api_client)
        recommended_stocks = selector.extract_recommended_stocks(top_n=10)

        # 3. 기본 관심 종목 + 알고리즘 추천 종목 병합
        all_watch_targets = {**DEFAULT_WATCH_TARGETS, **recommended_stocks}
        print(f"\n✅ 최종 통합 감시 대상: 총 {len(all_watch_targets)}개 종목 준비 완료\n")

        # 4. 실시간 웹소켓 시뮬레이션 클라이언트 실행
        sim_client = KiwoomMultiSimulationClient(
            SOCKET_URL, token, watch_targets=all_watch_targets, initial_balance=1000000.0
        )
        await sim_client.run()

def run_async_loop(client):
    """비동기 웹소켓/트레이딩 루프를 별도 백그라운드 스레드에서 실행"""
    loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)
    loop.run_until_complete(client.run())

if __name__ == "__main__":
    requests.packages.urllib3.disable_warnings()

    # 1. 키움 API 통신 모듈 및 토큰 발급
    api_client = KiwoomRestAPI()
    token = api_client.issue_access_token()

    if token:
        # 2. 추천 종목 추출
        selector = StockSelector(api_client)
        recommended_stocks = selector.extract_recommended_stocks(top_n=10)

        # 3. 통합 감시 대상 병합
        all_watch_targets = {**DEFAULT_WATCH_TARGETS, **recommended_stocks}
        print(f"\n✅ 최종 통합 감시 대상: 총 {len(all_watch_targets)}개 종목 준비 완료\n")

        # 4. 웹소켓 클라이언트 생성
        sim_client = KiwoomMultiSimulationClient(
            SOCKET_URL, token, watch_targets=all_watch_targets, initial_balance=1000000.0
        )

        # 5. 백그라운드 스레드에서 비동기 웹소켓 및 트레이딩 엔진 구동
        t = threading.Thread(target=lambda: asyncio.run(sim_client.run()), daemon=True)
        t.start()

        # 6. 메인 스레드에서 안전하게 Tkinter GUI 대시보드 실행
        app = TradingDashboard(sim_client.watch_targets, sim_client.strategies_config)
        
        def on_closing():
            sim_client.keep_running = False
            app.destroy()

        app.protocol("WM_DELETE_WINDOW", on_closing)

        def gui_loop():
            if sim_client.keep_running:
                if sim_client.latest_prices:
                    app.update_dashboard(sim_client.latest_prices)
                app.after(100, gui_loop)
            else:
                app.destroy()

        app.after(100, gui_loop)
        app.mainloop()