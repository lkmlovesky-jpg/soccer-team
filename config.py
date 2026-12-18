import os
import re
from dotenv import load_dotenv

load_dotenv()


class Config:
    MAX_CONTENT_LENGTH = 4 * 1024 * 1024
    SECRET_KEY = os.getenv("SECRET_KEY", "")  # 비어 있으면 로컬(sqlite)·개발 로그인에서만 "dev" 사용
    SESSION_COOKIE_SAMESITE = "Lax"  # 다른 사이트에서 보낸 POST에는 로그인 쿠키를 싣지 않음
    SESSION_COOKIE_HTTPONLY = True
    # Render는 postgres:// 또는 postgresql:// 로 줌 → psycopg(v3) 드라이버로 통일
    SQLALCHEMY_DATABASE_URI = re.sub(r"^postgres(ql)?://", "postgresql+psycopg://",
                                     os.getenv("DATABASE_URL", "sqlite:///soccer.db"))
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    # 요청에 연결을 넘기기 전에 확인하고, 끊긴 연결은 풀에서 교체한다.
    SQLALCHEMY_ENGINE_OPTIONS = {"pool_pre_ping": True}
    KAKAO_REST_API_KEY = os.getenv("KAKAO_REST_API_KEY", "")
    WEATHER_PROXY = os.getenv("WEATHER_PROXY", "")  # Cloudflare Worker 날씨 주소 (…/weather)
    WEATHER_PROXY_TOKEN = os.getenv("WEATHER_PROXY_TOKEN", "")
    KAKAO_CLIENT_SECRET = os.getenv("KAKAO_CLIENT_SECRET", "")
    KAKAO_JS_KEY = os.getenv("KAKAO_JS_KEY", "")
    KAKAO_REDIRECT_URI = os.getenv("KAKAO_REDIRECT_URI", "")


class TestConfig(Config):
    TESTING = True
    SECRET_KEY = "test"
    SQLALCHEMY_DATABASE_URI = "sqlite:///:memory:"
