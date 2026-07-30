# kiwoom_api.py
import requests
from config import HOST, APP_KEY, APP_SECRET

class KiwoomRestAPI:
    def __init__(self, host=HOST, app_key=APP_KEY, app_secret=APP_SECRET):
        self.host = host
        self.app_key = app_key
        self.app_secret = app_secret
        self.token = None

    def issue_access_token(self) -> str:
        """키움 접근 토큰 발급 (fn_au10001)"""
        url = self.host + "/oauth2/token"
        headers = {"Content-Type": "application/json;charset=UTF-8"}
        params = {
            "grant_type": "client_credentials",
            "appkey": self.app_key,
            "secretkey": self.app_secret
        }

        try:
            res = requests.post(url, headers=headers, json=params, verify=False)
            if res.status_code == 200:
                res_data = res.json()
                token = res_data.get("access_token") or res_data.get("token")
                if token:
                    self.token = token
                    print("🔑 [인증 성공] 키움 실전 API 접근 토큰 발급 완료")
                    return token
            print(f"❌ [인증 실패] Code: {res.status_code}")
        except Exception as e:
            print(f"❌ API 요청 중 오류 발생: {e}")
        return None

    def post_tr(self, endpoint: str, tr_id: str, data: dict) -> list:
        """공통 POST TR 요청 메서드"""
        if not self.token:
            print("⚠️ [오류] Access Token이 존재하지 않습니다.")
            return []

        url = self.host + endpoint
        headers = {
            'Content-Type': 'application/json;charset=UTF-8',
            'authorization': f'Bearer {self.token}',
            'api-id': tr_id,
            'cont-yn': 'N'
        }

        try:
            res = requests.post(url, headers=headers, json=data, verify=False, timeout=5)
            if res.status_code == 200:
                return res.json().get('output', []) or res.json().get('data', [])
            print(f"⚠️ [{tr_id}] TR 요청 응답 오류: Status Code {res.status_code}")
        except Exception as e:
            print(f"⚠️ [{tr_id}] 요청 처리 예외 발생: {e}")
        return []

    def get_trade_amount_top(self, params: dict) -> list:
        """ka10032: 거래대금 상위 요청"""
        return self.post_tr('/api/dostk/rkinfo', 'ka10032', params)

    def get_volume_surge_top(self, params: dict) -> list:
        """ka10023: 거래량 급증 요청"""
        return self.post_tr('/api/dostk/rkinfo', 'ka10023', params)