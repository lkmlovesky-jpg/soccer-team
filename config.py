import os
import re
from dotenv import load_dotenv

load_dotenv()


class Config:
    SECRET_KEY = os.getenv("SECRET_KEY", "dev")
    # Render는 postgres:// 또는 postgresql:// 로 줌 → psycopg(v3) 드라이버로 통일
    SQLALCHEMY_DATABASE_URI = re.sub(r"^postgres(ql)?://", "postgresql+psycopg://",
                                     os.getenv("DATABASE_URL", "sqlite:///soccer.db"))
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    KAKAO_REST_API_KEY = os.getenv("KAKAO_REST_API_KEY", "")
    WEATHER_PROXY = os.getenv("WEATHER_PROXY", "")  # Cloudflare Worker 날씨 주소 (…/weather)
    WEATHER_PROXY_TOKEN = os.getenv("WEATHER_PROXY_TOKEN", "")
    KAKAO_CLIENT_SECRET = os.getenv("KAKAO_CLIENT_SECRET", "")
    KAKAO_JS_KEY = os.getenv("KAKAO_JS_KEY", "")
    KAKAO_REDIRECT_URI = os.getenv("KAKAO_REDIRECT_URI", "")


class TestConfig(Config):
    TESTING = True
    SQLALCHEMY_DATABASE_URI = "sqlite:///:memory:"
