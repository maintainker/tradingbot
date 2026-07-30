# config.py
# config.py
import os

# 현재 파일(config.py) 위치 기준 상위 폴더의 Log 디렉터리 설정
BASE_DIR = os.path.dirname(os.path.abspath(__file__))  # src 폴더 경로
LOG_DIR = os.path.join(BASE_DIR, "..", "log")          # 상위/Log 경로

# Log 폴더가 없으면 자동으로 생성
os.makedirs(LOG_DIR, exist_ok=True)

# 최종 저장될 JSON 파일 경로
TRADE_LOG_FILE = os.path.join(LOG_DIR, "trade_logs.json")
# 키움 REST API 및 Socket 설정
HOST = "https://api.kiwoom.com"
SOCKET_URL = "wss://api.kiwoom.com:10000/api/dostk/websocket"

APP_KEY = "JpEoHrHz3L3h0BSOF0fVoxSpe3vDrJyQNWTT7hn3Ac0"
APP_SECRET = "mt7KS6iTKw_-D6bTXQ02LAy1Bdaqs7-xxNTqi4a1BIM"

# 기본 감시 우량주 (추천 종목과 합쳐서 모니터링됨)
DEFAULT_WATCH_TARGETS = {
    "005930": "삼성전자",
    "000660": "SK하이닉스",
    "035420": "NAVER",
    "005380": "현대차",
    "035720": "카카오"
}

# 수수료 및 세금
BUY_FEE_RATE = 0.00015
SELL_FEE_TAX_RATE = 0.00195
TOTAL_FEE_RATE = BUY_FEE_RATE + SELL_FEE_TAX_RATE

# 로그 파일 설정
TRADE_LOG_FILE = "trade_logs.json"