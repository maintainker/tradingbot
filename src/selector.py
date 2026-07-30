# selector.py
from collections import defaultdict
from kiwoom_api import KiwoomRestAPI

class StockSelector:
    def __init__(self, api_client: KiwoomRestAPI):
        self.api = api_client

    def extract_recommended_stocks(self, top_n: int = 10) -> dict:
        """
        다중 TR 조합 스코어링 알고리즘
        1. 거래대금 상위 (ka10032): 시장 관심도 및 체급 (가중치 x3)
        2. 거래량 급증 (ka10023): 실시간 수급 유입 모멘텀 (가중치 x2)
        """
        score_board = defaultdict(int)
        name_map = {}

        print("🔍 [추천 종목 발굴 엔진] TR 데이터 수집 및 분석 시작...")

        # 1. 거래대금 상위 수집 (ka10032)
        amount_params = {
            'mrkt_tp': '000',        # 전체 시장
            'mang_stk_incls': '0',   # 관리종목 미포함
            'stex_tp': '3'           # 통합
        }
        amount_items = self.api.get_trade_amount_top(amount_params)[:30]
        
        for rank, item in enumerate(amount_items):
            code = str(item.get('stk_cd') or item.get('code', '')).zfill(6)
            name = item.get('stk_nm') or item.get('name', '미상').strip()
            if code and len(code) == 6:
                score_board[code] += (30 - rank) * 3  # 거래대금 우선 가중치 3
                name_map[code] = name

        # 2. 거래량 급증 수집 (ka10023)
        surge_params = {
            'mrkt_tp': '000',        # 전체 시장
            'sort_tp': '2',          # 급증률 순
            'tm_tp': '2',            # 전일 대비
            'trde_qty_tp': '10',     # 1만주 이상
            'stk_cnd': '1',          # 관리종목 제외
            'pric_tp': '0',          # 가격전체
            'stex_tp': '3'           # 통합
        }
        surge_items = self.api.get_volume_surge_top(surge_params)[:30]

        for rank, item in enumerate(surge_items):
            code = str(item.get('stk_cd') or item.get('code', '')).zfill(6)
            name = item.get('stk_nm') or item.get('name', '미상').strip()
            if code and len(code) == 6:
                score_board[code] += (30 - rank) * 2  # 거래량 급증 가중치 2
                name_map[code] = name

        # 점수 합산 기준 정렬 후 상위 top_n개 추출
        sorted_codes = sorted(score_board.keys(), key=lambda x: score_board[x], reverse=True)[:top_n]
        recommended_stocks = {code: name_map[code] for code in sorted_codes if code in name_map}

        print(f"🔥 [알고리즘 추천 종목 {len(recommended_stocks)}개 포착 완료]")
        for c, n in recommended_stocks.items():
            print(f"   👉 [{c}] {n} (통합 점수: {score_board[c]}점)")

        return recommended_stocks