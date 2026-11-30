import os
from dotenv import load_dotenv

load_dotenv()


class Config:
    SECRET_KEY = os.getenv("SECRET_KEY", "dev")
    # Render/Railway는 postgres:// 로 주는 경우가 있어 보정
    SQLALCHEMY_DATABASE_URI = os.getenv("DATABASE_URL", "sqlite:///soccer.db").replace(
        "postgres://", "postgresql://", 1)
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    KAKAO_REST_API_KEY = os.getenv("KAKAO_REST_API_KEY", "")
    KAKAO_CLIENT_SECRET = os.getenv("KAKAO_CLIENT_SECRET", "")
    KAKAO_JS_KEY = os.getenv("KAKAO_JS_KEY", "")
    KAKAO_REDIRECT_URI = os.getenv("KAKAO_REDIRECT_URI", "")


class TestConfig(Config):
    TESTING = True
    SQLALCHEMY_DATABASE_URI = "sqlite:///:memory:"
