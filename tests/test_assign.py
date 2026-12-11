import pytest
from soccer.assign import Player, assign, summary, AssignError

MIX = ["GK", "GK"] + ["DF"] * 6 + ["MF"] * 6 + ["FW"] * 6


def roster(n, positions=MIX):
    return [Player(i, positions[i % len(positions)] if n > len(positions) else positions[i], i)
            for i in range(n)]


def test_late_player_sits_first_quarter_and_plays_two_when_lineup_is_full():
    players = roster(16)
    players[0].late = players[2].late = True
    result = assign(players)
    assert all(len(slots) == 11 for slots in result.values())
    assert summary(result)[0] == summary(result)[2] == 2
    assert {0, 2}.isdisjoint(result[1])
    assert all(slots[1] == "GK" for slots in result.values())


def test_late_players_do_not_fill_first_quarter_vacancies_or_play_a_third():
    players = roster(15)
    for player in players[3:]:
        player.late = True
    result = assign(players, pinned={4: {3: "DF"}})
    assert set(result[1]) == {0, 2}
    assert result[4][3] == "DF"
    assert all(summary(result).get(p.id, 0) <= 2 for p in players if p.late)


def check(players, res):
    n = len(players)
    assert all(len(q) == 11 for q in res.values())
    cnt = summary(res)
    keeper = next((p.id for p in sorted(players, key=lambda p: p.order) if p.position == "GK" and not p.leave), None)
    if keeper is not None:
        assert cnt[keeper] == 4 and all(q[keeper] == "GK" for q in res.values())
    assert len(cnt) == n and all(c in (2, 3) for pid, c in cnt.items() if pid != keeper)
    assert sum(1 for c in cnt.values() if c == 3) == 44 - 2 * n - (2 if keeper is not None else 0)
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
        assign(roster(16), q1_ids=[0, 1, 1])


def test_q1_fills_remaining_positions():
    players = roster(18)
    result = assign(players, q1_ids=[16, 17], totals={16: 2})
    assert {0, 16, 17} <= result[1].keys()
    assert summary(result)[16] == 2
    check(players, result)


def test_partial_lineup_keeps_unavailable_positions_empty():
    players = [Player(1, "DF"), Player(2, "MF"), Player(3, "FW", leave=3)]
    res = assign(players)
    assert res[1] == res[2] == {1: "DF", 2: "MF", 3: "FW"}
    assert res[3] == res[4] == {1: "DF", 2: "MF"}


def test_fourteen_players_use_only_actual_attendees():
    players = roster(14)
    players[1].position = "DF"
    res = assign(players, q1_ids=[0, 2, 8])
    assert set(res[1]) == {0, 2, 8}
    assert set(summary(res)) == {p.id for p in players}


def test_partial_lineup_when_players_leave_early():
    players = roster(15)
    for player in players[:5]:
        player.leave = 4
    res = assign(players)
    assert len(res[4]) <= 10
    assert not set(res[4]) & {p.id for p in players[:5]}


def test_too_many():
    with pytest.raises(AssignError):
        assign(roster(21))


def test_single_gk_plays_every_quarter():
    pos = ["GK"] + ["DF"] * 6 + ["MF"] * 6 + ["FW"] * 3
    ps = [Player(i, p, i) for i, p in enumerate(pos)]
    res = assign(ps)
    assert summary(res)[0] == 4
    check(ps, res)


def test_goalkeeper_with_early_departure():
    players = roster(16)
    players[0].leave = 3
    result = assign(players)
    assert all(slots[1] == "GK" for slots in result.values())
    assert 0 not in result[3] and 0 not in result[4]


@pytest.mark.parametrize("fm", ["4-3-3", "4-2-3-1", "4-2-1-3", "3-5-2", "4-1-4-1"])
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


def test_prefs_second_choice_fills_gk():
    """주 포지션 GK가 없으면 2순위 GK인 선수가 골키퍼로."""
    pos = ["DF"] * 6 + ["MF"] * 6 + ["FW"] * 4
    ps = [Player(i, p, i, ("GK",) if i == 3 else ()) for i, p in enumerate(pos)]
    res = assign(ps)
    for q, slots in res.items():
        if 3 in slots:
            assert slots[3] == "GK"
    assert any(slots.get(3) == "GK" for slots in res.values())


def test_prefs_used_before_random_slot():
    """1순위 자리가 꽉 차면 2순위 포지션으로."""
    from soccer.assign import _slots
    ps = [Player(0, "GK", 0)] + [Player(i, "DF", i) for i in range(1, 7)] + \
         [Player(7, "MF", 7), Player(8, "MF", 8), Player(9, "FW", 9, ("MF",)), Player(10, "DF", 10, ("FW", "MF"))]
    s = _slots(ps, {"GK": 1, "DF": 4, "MF": 4, "FW": 2})
    assert s[9] == "FW" and s[10] == "FW"
    assert sum(1 for v in s.values() if v == "MF") == 4


def test_foot_side():
    """왼발은 왼쪽, 오른발은 오른쪽 자리로."""
    from soccer.formations import place
    s = place({1: "DF", 2: "DF", 3: "DF", 4: "DF"}, "4-4-2", {1: 0, 2: 1, 3: 2, 4: 3}, {1: "R", 4: "L"})
    assert s[4] == "LB" and s[1] == "RB"


def test_leave_skips_q4():
    ps = [Player(i, ["GK", "DF", "DF", "MF", "MF", "FW"][i % 6], i, leave=4 if i in (3, 7) else 0) for i in range(16)]
    res = assign(ps)
    assert 3 not in res[4] and 7 not in res[4]
    assert summary(res)[0] == 4
    assert all(2 <= c <= 3 for pid, c in summary(res).items() if pid != 0)


@pytest.mark.parametrize("n", range(16, 21))
def test_leave_early(n):
    ps = [Player(i, ["GK", "DF", "DF", "MF", "MF", "FW"][i % 6], i, leave={1: 2, 4: 3, 6: 4}.get(i, 0)) for i in range(n)]
    res = assign(ps)
    assert 1 not in res[2] | res[3] | res[4] and 4 not in res[3] | res[4] and 6 not in res[4]
    c = summary(res)
    assert c[0] == 4 and c[1] == 1 and c[4] == 2
    assert all(2 <= c[p.id] <= 3 for p in ps if p.id not in (0, 1))
