"""가입 승인 화면 목업: 실제 템플릿/CSS를 샘플 데이터로 렌더링.
사용: python tools/build_join_mockup.py 출력경로.html
"""
import os, sys
from datetime import datetime, timedelta
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ["DEV_LOGIN"] = "1"
from config import TestConfig
from soccer import create_app
from soccer.models import db, Team, Member, Match, Attendance

TestConfig.DEV_LOGIN = True
app = create_app(TestConfig)
ROOT = os.path.join(os.path.dirname(__file__), "..", "soccer", "static")
NAMES = [("김민준", "DF", "owner"), ("이도윤", "GK", "coach"), ("장현우", "MF", "treasurer"), ("신유찬", "FW", "member"),
         ("정하준", "DF", "member"), ("한도현", "MF", "member")]
with app.app_context():
    t = Team.query.first(); t.name = "FC 토요일"
    ms = [Member(team_id=t.id, kakao_id=str(i), nickname=n, position=p, age=30 + i, role=r, foot="R")
          for i, (n, p, r) in enumerate(NAMES)]
    pend = [Member(team_id=t.id, kakao_id="90", nickname="박서진", position="FW", age=27, foot="L", pending=True, is_active=False),
            Member(team_id=t.id, kakao_id="91", nickname="오태양", position="MF", pending=True, is_active=False)]
    db.session.add_all(ms + pend); db.session.flush()
    m = Match(team_id=t.id, date_time=datetime.now().replace(hour=8, minute=0, second=0, microsecond=0) + timedelta(days=2),
              place="송도 문화4지구 축구장", address="인천 연수구 송도동 195-1", max_attend=20)
    db.session.add(m); db.session.flush()
    for x in ms[:4]:
        Attendance.cast(m.id, x.id, "attend")
    db.session.commit()
    owner_id, new_id = ms[0].id, pend[0].id

c = app.test_client(); c.get(f"/auth/dev/{owner_id}")
p = app.test_client(); p.get(f"/auth/dev/{new_id}")
f = app.test_client(); f.get("/auth/kakao")
with f.session_transaction() as s:
    state = s["kakao_state"]
f.get(f"/auth/kakao/callback?error=access_denied&state={state}")
pages = {"pending": p.get("/").get_data(as_text=True),
         "home": c.get("/calendar").get_data(as_text=True),
         "team": c.get("/team").get_data(as_text=True),
         "cancel": f.get("/login").get_data(as_text=True)}
LABEL = {"pending": "새 사람: 승인 대기", "home": "운영진: 알림", "team": "운영진: 승인·거절", "cancel": "로그인 취소/실패"}


def body(h, key):
    h = h.split("<body>", 1)[1].split('<script src="/static/app.js">')[0]
    h = h.replace('href="/team#join-requests"', 'href="#team"')
    import re
    h = re.sub(r'<details class="card"><summary>개발용 로그인</summary>.*?</details>', '', h, flags=re.S)
    return f'<section class="screen" data-s="{key}" hidden>{h}</section>'


css = open(os.path.join(ROOT, "app.css")).read()
chips = "".join(f'<a href="#{k}">{v}</a>' for k, v in LABEL.items())
out = f"""<!DOCTYPE html><html lang="ko"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>가입 승인 목업</title>
<meta name="claude:search" content="축구팀 앱의 가입 승인 기능 모바일 목업. 새로 로그인한 사람의 승인 대기 화면, 운영진에게 보이는 가입 신청 알림과 승인·거절 목록, 카카오 로그인 취소 안내를 휴대폰 프레임 안에서 탭으로 넘겨 볼 수 있다.">
<link href="https://fonts.googleapis.com/css2?family=Black+Han+Sans&family=Noto+Sans+KR:wght@400;500;700&display=swap" rel="stylesheet">
<style>{css}
body{{padding:0 16px 24px}}
.mk{{max-width:420px;margin:0 auto;padding-top:16px;display:grid;gap:12px}}
.mk-nav{{display:flex;flex-wrap:wrap;gap:6px}}
.mk-nav a{{padding:7px 12px;border-radius:999px;border:1px solid var(--line);color:var(--ink);text-decoration:none;font-size:13px;font-weight:700;background:var(--card)}}
.mk-nav a.on{{background:var(--ink);color:var(--bg);border-color:var(--ink)}}
.mk-note{{font-size:13px;color:var(--mute);margin:0}}
.phone{{height:min(800px,calc(100svh - 140px));min-height:560px;overflow:auto;border:8px solid #13201a;border-radius:36px;background:var(--bg);position:relative}}
.phone .tabs{{position:sticky}}
.phone .screen{{min-height:100%;display:flex;flex-direction:column}}
.phone .screen[hidden]{{display:none}}
.phone .wrap{{flex:1;width:100%}}
</style></head><body>
<div class="mk">
  <nav class="mk-nav">{chips}</nav>
  <p class="mk-note">실제 앱 템플릿을 샘플 데이터로 그린 화면이에요. 버튼은 동작하지 않아요.</p>
  <div class="phone" id="phone">{"".join(body(h, k) for k, h in pages.items())}</div>
</div>
<script>{{
  const show = () => {{
    const k = (location.hash || "#pending").slice(1);
    const id = document.querySelector(`.screen[data-s="${{k}}"]`) ? k : "pending";
    document.querySelectorAll(".screen").forEach(s => s.hidden = s.dataset.s !== id);
    document.querySelectorAll(".mk-nav a").forEach(a => a.classList.toggle("on", a.getAttribute("href") === "#" + id));
    document.getElementById("phone").scrollTop = 0;
  }};
  addEventListener("hashchange", show); show();
  document.addEventListener("submit", e => e.preventDefault());
  document.querySelectorAll(".screen a[href^='/']").forEach(a => a.addEventListener("click", e => e.preventDefault()));
  document.querySelectorAll(".screen [onclick]").forEach(b => b.removeAttribute("onclick"));
}}</script></body></html>
"""
open(sys.argv[1], "w").write(out)
print("ok", len(out))
