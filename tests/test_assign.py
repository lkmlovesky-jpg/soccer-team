import pytest
from soccer.assign import Player, assign, summary, AssignError

MIX = ["GK", "GK"] + ["DF"] * 6 + ["MF"] * 6 + ["FW"] * 6


def roster(n, positions=MIX):
    return [Player(i, positions[i % len(positions)] if n > len(positions) else positions[i], i)
            for i in range(n)]


def check(players, res):
    n = len(players)
    assert all(len(q) == 11 for q in res.values())
    cnt = summary(res)
    assert len(cnt) == n and all(c in (2, 3) for c in cnt.values())
    assert sum(1 for c in cnt.values() if c == 3) == 44 - 2 * n
    for q in res.values():
        assert list(q.values()).count("GK") == 1


@pytest.mark.parametrize("n", [15, 16, 17, 18, 19, 20])
def test_counts(n):
    ps = roster(n)
    check(ps, assign(ps))


def test_q1_arrival_order_includes_gk():
    # GK가 늦게 도착해도 1쿼터에 포함
    pos = ["DF"] * 6 + ["MF"] * 6 + ["FW"] * 3 + ["GK"]
    ps = [Player(i, p, i) for i, p in enumerate(pos)]
    res = assign(ps)
    assert 15 in res[1] and res[1][15] == "GK"
    check(ps, res)


def test_q1_manual():
    ps = roster(16)
    q1 = [0, 3, 4, 5, 6, 9, 10, 11, 14, 15, 13]
    res = assign(ps, q1_ids=q1)
    assert set(res[1]) == set(q1)
    check(ps, res)


def test_q1_manual_invalid():
    with pytest.raises(AssignError):
        assign(roster(16), q1_ids=[0, 1, 2])


def test_too_few_needs_guest():
    with pytest.raises(AssignError, match="용병 1명"):
        assign(roster(14))


def test_too_many():
    with pytest.raises(AssignError):
        assign(roster(21))


def test_single_gk_field_player_covers():
    # GK 1명뿐이면 그 GK는 최대 3쿼터, 나머지 쿼터는 필드 선수가 GK 슬롯
    pos = ["GK"] + ["DF"] * 6 + ["MF"] * 6 + ["FW"] * 3
    ps = [Player(i, p, i) for i, p in enumerate(pos)]
    res = assign(ps)
    assert summary(res)[0] <= 3
    check(ps, res)


@pytest.mark.parametrize("fm", ["4-3-3", "4-2-3-1", "3-5-2", "4-1-4-1"])
@pytest.mark.parametrize("n", [15, 18, 20])
def test_formations(fm, n):
    from soccer.formations import target, place
    t = target(fm)
    assert sum(t.values()) == 11
    ps = roster(n)
    res = assign(ps, target=t)
    check(ps, res)
    for q in res.values():
        groups = list(q.values())
        assert {g: groups.count(g) for g in t} == t
        det = place(q, fm)
        assert len(set(det.values())) == 11  # 세부 포지션 중복 없음
