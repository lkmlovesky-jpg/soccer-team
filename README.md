# 축구팀 운영 앱

## 로컬 실행
    pip install -r requirements.txt
    cp .env.example .env   # 키 입력
    python run.py          # http://localhost:5000

## 테스트
    python -m pytest -q

## 목업 생성
    python tools/build_mockup.py mockup.html

## 배포 (Render)
render.yaml Blueprint 사용. 환경변수(카카오 키, KAKAO_REDIRECT_URI)는 Render 대시보드에서 입력.
