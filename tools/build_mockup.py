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

from soccer import weather
weather.geocode = lambda q: (37.3895, 126.6443)
weather.forecast = lambda la, lo, d: {"text": "맑음", "icon": "sun", "tmin": 3, "tmax": 12, "tnow": 7, "rain": 0, "rain_txt": "비 0%",
                                      "tip": "아침 기온이 낮아요. 보온에 신경써주세요."}
ADDR, PLACE = "인천 연수구 송도동 195-1", "송도 문화4지구 축구장"

with app.app_context():
    t = Team.query.first(); t.name = "FC 토요일"
    ms = [Member(team_id=t.id, kakao_id=str(i), nickname=n, position=p, age=30 + i % 12,
                 role={2: "owner", 0: "coach", 7: "treasurer"}.get(i, "member")) for i, (n, p) in enumerate(NAMES)]
    db.session.add_all(ms); db.session.flush()
    for i, x in enumerate(ms):
        x.foot = "L" if i % 5 == 1 else ("B" if i % 7 == 3 else "R")
        x.position2 = {"DF": "MF", "MF": "FW", "FW": "MF", "GK": "DF"}[x.position] if i % 2 else None
    ms[-1].status, ms[-3].status = "away", "injured"
    me = ms[2]
    now = datetime.now().replace(hour=10, minute=0, second=0, microsecond=0) + timedelta(days=1)

    def make(dt, n_att, done, arrived=0, fm="4-4-2"):
        m = Match(team_id=t.id, date_time=dt, place=PLACE, address=ADDR, lat=37.3895, lon=126.6443,
                  status="done" if done else "open", formation=fm, max_attend=20)
        db.session.add(m); db.session.flush()
        for i, x in enumerate(ms):
            v = "attend" if i < n_att else ("absent" if i < 17 else None)
            if not v: continue
            a = Attendance(match_id=m.id, member_id=x.id, vote=v, voted_at=dt - timedelta(days=3, minutes=-i * 7))
            if v == "attend" and arrived:
                a.note = {1: "early", 4: "early", 14: "late"}.get(i)
                a.leave = {4: 4, 9: 3, 11: 4}.get(i)
            db.session.add(a)
        return m

    db.session.add(FavPlace(team_id=t.id, name="송도 달빛축제공원 축구장", address="인천 연수구 송도동 20-1", lat=37.4083, lon=126.6273))
    import random; rnd = random.Random(7)
    for k in (21, 14, 7):  # 지난 경기 (시즌 기록용)
        pm = make(now - timedelta(days=k), 16, True)
        for _ in range(rnd.randint(2, 5)):
            sc = rnd.choice(ms[7:16]); asg = rnd.choice([None] + ms[2:16])
            db.session.add(Goal(match_id=pm.id, quarter=rnd.randint(1, 4), kind="goal", scorer_id=sc.id,
                                assist_id=asg.id if asg and asg is not sc else None))
        for x in ms[:16]:
            c = ms[12 + rnd.randrange(4)]
            if c is not x: db.session.add(MvpVote(match_id=pm.id, voter_id=x.id, candidate_id=c.id))
    # 이번 경기: 16명 참석, 14명 도착, 배정·공개, 기록, 종료
    m = make(now, 16, True, arrived=14)
    db.session.flush()
    from soccer.views import _attendees, _save_assignment
    from soccer.formations import target
    att = _attendees(m)
    _save_assignment(m, assign([Player(a.member_id, a.member.position, i, a.member.prefs) for i, a in enumerate(att)],
                               target=target(m.formation)))
    m.lineup_published = True
    for q, k, sc, asg, mi in [(1, "goal", 12, 7, 8), (1, "conceded", None, None, 15), (2, "goal", 13, 9, 4),
                              (3, "own_goal", 4, None, 11), (4, "goal", 12, None, 20)]:
        db.session.add(Goal(match_id=m.id, quarter=q, kind=k, minute=mi,
                            scorer_id=ms[sc].id if sc is not None else None,
                            assist_id=ms[asg].id if asg is not None else None))
    for i, x in enumerate(ms[:11]):
        c = ms[12] if i % 3 else ms[7]
        if c is not x: db.session.add(MvpVote(match_id=m.id, voter_id=x.id, candidate_id=c.id))
    # 다음 경기: 참석 13명 → 용병 필요, 미투표 있음, 라인업 비공개
    m2 = make(now + timedelta(days=7), 13, False, fm="4-3-3")
    gu = Member(team_id=t.id, nickname="김용병", position="FW", is_guest=True, invited_by_id=me.id)
    db.session.add(gu); db.session.flush(); Attendance.cast(m2.id, gu.id, "attend")
    for i, x in enumerate(Match.query.order_by(Match.date_time)):  # 상대팀 (전적 계산용)
        x.opponent = ["FC적폐", "송도유나이티드", "FC적폐", "FC적폐", "청라FC"][i % 5]
    db.session.commit()
    mid, mid2, me_id, other_id = m.id, m2.id, me.id, ms[5].id
    pmid = Match.query.filter(Match.date_time < now - timedelta(days=1)).order_by(Match.date_time.desc()).first().id

c = app.test_client()
login = c.get("/login").get_data(as_text=True)
c.get(f"/auth/dev/{me_id}")
o = app.test_client(); o.get(f"/auth/dev/{other_id}")
with app.app_context():
    db.session.get(Match, mid2).lineup_published = False; db.session.commit()
pages = {"home": c.get("/calendar").get_data(as_text=True),
         "vote": c.get(f"/m/{mid}").get_data(as_text=True),
         "short": c.get(f"/m/{mid2}").get_data(as_text=True),
         "quarters": c.get(f"/m/{mid}/quarters").get_data(as_text=True),
         "record": c.get(f"/m/{mid}/record").get_data(as_text=True),
         "records": c.get("/records").get_data(as_text=True),
         "mvpres": c.get(f"/m/{pmid}/record").get_data(as_text=True),
         "pre": c.get(f"/m/{mid2}/quarters").get_data(as_text=True),
         "mvote": o.get(f"/m/{mid}").get_data(as_text=True),
         "hidden": o.get(f"/m/{mid2}/quarters").get_data(as_text=True),
         "team": c.get("/team").get_data(as_text=True),
         "profile": c.get("/profile").get_data(as_text=True),
         "login": login,
         "card": "<body><main class=\"wrap\" style=\"align-content:start\"><h2 class=\"sec\">카톡 공유 미리보기</h2><div class=\"card\" style=\"padding:0;overflow:hidden\">"
                 f"<img src=\"data:image/png;base64,{__import__('base64').b64encode(c.get(f'/m/{mid}/card.png').data).decode()}\" style=\"width:100%;display:block\" alt=\"경기 카드\">"
                 "<div style=\"padding:12px 14px\"><b>12월 1일 (화) 10:00 경기 투표</b><p class=\"muted small\" style=\"margin:4px 0 10px\">송도 문화4지구 축구장</p>"
                 "<span class=\"btn sm\" style=\"display:block;text-align:center\">투표하기</span></div></div>"
                 "<div class=\"card\" style=\"padding:0;overflow:hidden\">"
                 f"<img src=\"data:image/png;base64,{__import__('base64').b64encode(c.get(f'/m/{pmid}/mvp.png').data).decode()}\" style=\"width:100%;display:block\" alt=\"MVP 카드\">"
                 "<div style=\"padding:12px 14px\"><b>🏆 오늘의 MVP</b><span class=\"btn sm\" style=\"display:block;text-align:center;margin-top:10px\">기록 보기</span></div></div>"
                 "<p class=\"muted small\">투표 링크 보내기·참석 독려를 누르면 이 카드가 카톡으로 가요. 링크만 붙여 넣어도 같은 이미지가 미리보기로 떠요.</p></main>"
                 "<script src=\"/static/app.js\"></script>"}
LABEL = {"home": "일정", "vote": "투표·날씨", "short": "투표 (인원 부족·독려)", "quarters": "스쿼드 (운영자)", "pre": "스쿼드 (배정 전)", "records": "경기 기록 목록",
         "record": "기록·MVP", "mvpres": "MVP 결과 (마감)", "mvote": "투표 (팀원 화면)", "hidden": "스쿼드 (팀원, 비공개)", "team": "팀 · 권한", "profile": "첫 프로필 입력", "login": "로그인", "card": "카톡 공유 카드"}
ROUTE = {"/calendar": "#home", "/": "#vote", "/team": "#team", "/records": "#records", f"/m/{mid}/quarters": "#quarters", f"/m/{mid}/record": "#record", f"/m/{mid}": "#vote",
         f"/m/{mid2}/quarters": "#quarters", f"/m/{mid2}/record": "#record", f"/m/{pmid}/record": "#mvpres", f"/m/{mid2}": "#short"}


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
.sheet{{max-width:404px;margin:auto auto 0;border-radius:18px 18px 0 0}}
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
  const PL = [["송도 문화4지구 축구장","인천 연수구 송도문화로 47",37.3895,126.6443],["송도 달빛축제공원 축구장","인천 연수구 송도동 20-1",37.4083,126.6273],["송도LNG종합스포츠타운 축구장","인천 연수구 송도동 3-1",37.3626,126.6155]];
  let fv = {{}};
  window.fetch = async (u, o) => o ? ({{json: async () => {{ const n = o.body.get("name"); fv[n] = !(fv[n] ?? [...document.querySelectorAll(".vchip.fav")].some(c => c.dataset.name === n)); return {{fav: fv[n]}}; }}}}) : ({{json: async () => PL.filter(p => p[0].includes(decodeURIComponent(u.split("q=")[1]).slice(0, 2))).map(([name, addr, lat, lon]) => ({{name, addr, lat, lon}}))}});
  document.querySelectorAll(".screen a[href^='/']").forEach(a => a.addEventListener("click", e => e.preventDefault()));
}}</script>
"""
open(sys.argv[1], "w").write(out)
print("ok", len(out))
