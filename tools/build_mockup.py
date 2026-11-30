"""실제 템플릿/CSS/JS를 샘플 데이터로 렌더링해 한 장짜리 목업 HTML 생성.
사용: python tools/build_mockup.py 출력경로.html
"""
import re, sys, os
from datetime import datetime, timedelta
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ["DEV_LOGIN"] = "1"
from config import TestConfig
from soccer import create_app
from soccer.models import *
from soccer.assign import Player, assign

TestConfig.DEV_LOGIN = True
app = create_app(TestConfig)
ROOT = os.path.join(os.path.dirname(__file__), "..", "soccer", "static")
NAMES = [("이도윤","GK"),("박서준","GK"),("김민준","DF"),("최우진","DF"),("정하준","DF"),("강지호","DF"),
         ("윤건우","DF"),("장현우","MF"),("임준서","MF"),("한도현","MF"),("오시우","MF"),("서지훈","MF"),
         ("신유찬","FW"),("권태윤","FW"),("황민재","FW"),("송이안","FW"),("조승현","MF"),("배은호","DF")]

with app.app_context():
    t = Team.query.first(); t.name = "FC 토요일"
    ms = [Member(team_id=t.id, kakao_id=str(i), nickname=n, position=p, age=30 + i % 12)
          for i, (n, p) in enumerate(NAMES)]
    db.session.add_all(ms); db.session.flush()
    me = ms[2]
    now = datetime(2026, 12, 5, 8, 0)

    def make(dt, n_att, done, arrived=0):
        m = Match(team_id=t.id, date_time=dt, place="탄천 종합운동장 B구장", status="done" if done else "open")
        db.session.add(m); db.session.flush()
        for i, x in enumerate(ms):
            v = "attend" if i < n_att else "absent"
            a = Attendance(match_id=m.id, member_id=x.id, vote=v, voted_at=dt - timedelta(days=3, minutes=-i * 7))
            if v == "attend" and i < arrived:
                a.arrived_at = dt - timedelta(minutes=40 - (i * 5 + 3) % 37)
            db.session.add(a)
        return m

    # 지난 경기 2개 (시즌 기록용)
    import random; rnd = random.Random(7)
    for k in (21, 14):
        pm = make(now - timedelta(days=k), 16, True)
        for x in ms[:16]:
            db.session.add(MatchStat(match_id=pm.id, member_id=x.id,
                                     goals=rnd.choice([0,0,0,1,1,2]) if x.position in ("FW","MF") else rnd.choice([0,0,0,0,1]),
                                     assists=rnd.choice([0,0,1])))
        for x in ms[:16]:
            c = ms[12 + rnd.randrange(4)]
            if c is not x: db.session.add(MvpVote(match_id=pm.id, voter_id=x.id, candidate_id=c.id))
    # 이번 경기: 16명 참석, 14명 도착, 배정 완료, 종료
    m = make(now, 16, True, arrived=14)
    db.session.flush()
    from soccer.views import _attendees
    att = _attendees(m)
    res = assign([Player(a.member_id, a.member.position, i) for i, a in enumerate(att)])
    for q, sl in res.items():
        for pid, s in sl.items():
            db.session.add(QuarterAssignment(match_id=m.id, quarter=q, member_id=pid, position_slot=s))
    for x, g_, a_ in [(ms[12],2,0),(ms[13],1,1),(ms[7],0,2),(ms[9],1,0)]:
        db.session.add(MatchStat(match_id=m.id, member_id=x.id, goals=g_, assists=a_))
    for i, x in enumerate(ms[:11]):
        c = ms[12] if i % 3 else ms[7]
        if c is not x: db.session.add(MvpVote(match_id=m.id, voter_id=x.id, candidate_id=c.id))
    # 다음 경기: 참석 13명 → 용병 필요 상태
    m2 = make(now + timedelta(days=7), 13, False)
    db.session.commit()
    mid, mid2, me_id = m.id, m2.id, me.id

c = app.test_client()
login = c.get("/login").get_data(as_text=True)
c.get(f"/auth/dev/{me_id}")
pages = {"login": login,
         "profile": c.get("/profile").get_data(as_text=True),
         "vote": c.get(f"/m/{mid}").get_data(as_text=True),
         "short": c.get(f"/m/{mid2}").get_data(as_text=True),
         "quarters": c.get(f"/m/{mid}/quarters").get_data(as_text=True),
         "record": c.get(f"/m/{mid}/record").get_data(as_text=True)}
LABEL = {"login": "로그인", "profile": "프로필", "vote": "투표", "short": "투표 (인원 부족)",
         "quarters": "쿼터 배정", "record": "기록 · MVP"}
ROUTE = {f"/m/{mid}/quarters": "#quarters", f"/m/{mid}/record": "#record", f"/m/{mid}": "#vote",
         f"/m/{mid2}/quarters": "#quarters", f"/m/{mid2}/record": "#record", f"/m/{mid2}": "#short"}


def body(h, key):
    h = h.split("<body>", 1)[1].split('<script src="/static/app.js">')[0]
    for k, v in ROUTE.items():
        h = h.replace(f'href="{k}"', f'href="{v}"')
    return f'<section class="screen" data-s="{key}" hidden>{h}</section>'


css = open(os.path.join(ROOT, "app.css")).read()
js = open(os.path.join(ROOT, "app.js")).read()
chips = "".join(f'<a href="#{k}">{v}</a>' for k, v in LABEL.items())
out = f"""<title>축구팀 앱 목업</title>
<meta name="claude:viewport-fit-sides" content="cover">
<link href="https://fonts.googleapis.com/css2?family=Black+Han+Sans&family=Noto+Sans+KR:wght@400;500;700&display=swap" rel="stylesheet">
<style>{css}
/* ---- 목업 프레임 (앱 CSS와 별개) ---- */
body{{padding:0 max(16px,env(safe-area-inset-right,0px)) 24px max(16px,env(safe-area-inset-left,0px))}}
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
</style>
<div class="mk">
  <nav class="mk-nav">{chips}</nav>
  <p class="mk-note">실제 앱 템플릿을 샘플 데이터로 그린 화면이에요. 아래 탭으로도 이동돼요. 저장 버튼은 동작하지 않아요.</p>
  <div class="phone" id="phone">{"".join(body(h, k) for k, h in pages.items())}</div>
</div>
<script>{js}</script>
<script>{{
  const show = () => {{
    const k = (location.hash || "#vote").slice(1);
    const id = document.querySelector(`.screen[data-s="${{k}}"]`) ? k : "vote";
    document.querySelectorAll(".screen").forEach(s => s.hidden = s.dataset.s !== id);
    document.querySelectorAll(".mk-nav a").forEach(a => a.classList.toggle("on", a.getAttribute("href") === "#" + id));
    document.getElementById("phone").scrollTop = 0;
  }};
  addEventListener("hashchange", show); show();
  document.addEventListener("submit", e => e.preventDefault());
  document.querySelectorAll(".screen a[href^='/']").forEach(a => a.addEventListener("click", e => e.preventDefault()));
}}</script>
"""
open(sys.argv[1], "w").write(out)
print("ok", len(out))
