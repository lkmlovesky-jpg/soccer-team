from types import SimpleNamespace as N
from soccer import emblem
from soccer.themes import THEMES


def test_initial_skips_fc():
    assert emblem.initial("FC 토요일") == "토"
    assert emblem.initial("seoul fc") == "S"
    assert emblem.initial("") == "F"


def test_every_theme_draws_an_emblem():
    for key, *_ in THEMES:
        team = N(skin=key, color1="#112233", color2="#ddeeff", name="FC <b>")
        assert emblem.png(team, 64)[:4] == b"\x89PNG"
        s = str(emblem.svg(team, 28, "엠블럼"))
        assert s.startswith("<svg") and "<b>" not in s


def test_every_mascot_draws():
    from soccer.mascots import MASCOTS
    for key, _ in MASCOTS:
        team = N(skin="k", color1=None, color2=None, name="FC", mascot=key)
        assert emblem.png(team, 48)[:4] == b"\x89PNG"
        assert "<polygon" in str(emblem.svg(team))


def test_owner_uploads_crest_and_it_is_served(tmp_path):
    import io
    from PIL import Image
    from config import TestConfig
    from soccer import create_app
    from soccer.models import db, Member, Team

    class C(TestConfig):
        DEV_LOGIN = True
    app = create_app(C)
    with app.app_context():
        t = Team.query.first()
        db.session.add(Member(team_id=t.id, kakao_id="1", nickname="구단주", position="DF", age=30, role="owner"))
        db.session.commit()
        mid, tid = Member.query.first().id, t.id
    c = app.test_client()
    c.get(f"/auth/dev/{mid}")
    buf = io.BytesIO()
    Image.new("RGB", (900, 600), "red").save(buf, "JPEG")
    buf.seek(0)
    assert c.post("/team/crest", data={"action": "upload", "crest": (buf, "x.jpg")},
                  content_type="multipart/form-data").status_code == 302
    r = c.get(f"/t/{tid}/crest.png")
    assert r.status_code == 200 and Image.open(io.BytesIO(r.data)).size == (512, 512)
    assert f"/t/{tid}/crest.png?v=" in c.get("/team").get_data(as_text=True)
    bad = c.post("/team/crest", data={"action": "upload", "crest": (io.BytesIO(b"<svg>"), "x.png")},
                 content_type="multipart/form-data")
    assert bad.status_code == 302
    c.post("/team/crest", data={"action": "remove"})
    assert c.get(f"/t/{tid}/crest.png").status_code == 404
