"""쿼터 배정 (DB 무관 순수 함수).

규칙: 4쿼터 x 11명, 선발 GK는 출전 가능한 쿼터를 맡고 나머지는 2~3쿼터 배정.
1쿼터는 현장 도착순 or 수동 지정, 2쿼터~ 는 누적 출전 적은 순 + 포지션 목표치.
"""
from dataclasses import dataclass
from functools import lru_cache
from itertools import combinations

QUARTERS, PER_Q = 4, 11
MIN_N, MAX_N = 15, 20
TARGET = {"GK": 1, "DF": 4, "MF": 4, "FW": 2}


class AssignError(ValueError):
    pass


@dataclass
class Player:
    id: int
    position: str  # GK/DF/MF/FW
    order: int = 0  # 도착 순번(작을수록 먼저)
    prefs: tuple = ()  # 선호 포지션 2·3순위
    leave: int = 0  # 조퇴: 이 쿼터부터 못 뜀 (2/3/4, 0=끝까지)
    attendance: int = 0
    name: str = ""
    late: bool = False

    def plays_in(self, q):
        return (q != 1 or not self.late) and (not self.leave or q < self.leave)

    @property
    def choices(self):
        """선호 순서대로 포지션 (1순위 = position)."""
        return (self.position,) + tuple(c for c in self.prefs if c and c != self.position)


def _slots(players, target, *, keep_vacant=False, preserve_order=False):
    """선발된 11명에 포지션 슬롯 부여. 1순위 → 2순위 → 3순위 선호 포지션 차례로, 남으면 빈 슬롯으로."""
    left = dict(target)
    out = {}
    ps = list(players) if keep_vacant or preserve_order else sorted(players, key=lambda p: p.order)
    if left.get("GK") and not any(p.position == "GK" for p in ps):  # 주 GK가 없으면 GK 선호자 먼저
        gk = min((p for p in ps if "GK" in p.choices), key=lambda p: (p.choices.index("GK"), p.order), default=None)
        if gk:
            out[gk.id] = "GK"
            left["GK"] -= 1
    for rank in range(3):
        for p in ps:
            if p.id in out or len(p.choices) <= rank:
                continue
            c = p.choices[rank]
            if left.get(c, 0) > 0:
                out[p.id] = c
                left[c] -= 1
    if keep_vacant:
        return out
    extra = [p for p in ps if p.id not in out]
    open_slots = [pos for pos in ("GK", "DF", "MF", "FW") for _ in range(left[pos])]
    for p, pos in zip(extra, open_slots):
        out[p.id] = pos
    return out


def _pick(cands, n, played, target, base=()):
    """누적 출전 적은 순, 동점이면 포지션 부족분 큰 순으로 n명 선택. base: 이미 뽑힌 선수."""
    chosen, cnt = [], {k: 0 for k in target}
    for p in base:
        cnt[p.position] += 1
    pool = list(cands)
    while len(chosen) < n:
        if not pool:
            raise AssignError("조퇴·출전 조건 때문에 쿼터를 채울 수 없어요. 1쿼터 체크나 조퇴 표시를 바꿔 주세요")
        low = min(played[p.id] for p in pool)
        tier = [p for p in pool if played[p.id] == low]
        def need(p):  # 선호 포지션 중 가장 부족한 자리 (순위가 높을수록 우선)
            return max(((target[c] - cnt[c]) * 10 - r, c) for r, c in enumerate(p.choices))
        best = max(tier, key=lambda p: (-(p.leave or 9), need(p)[0], p.attendance, -p.order))
        chosen.append(best)
        cnt[need(best)[1]] += 1
        pool.remove(best)
    return chosen


def partial_lineup(players):
    return len(players) < MIN_N or any(
        sum(p.plays_in(q) for p in players) < PER_Q for q in range(1, QUARTERS + 1)
    )


def starting_keeper(players):
    return min((p for p in players if p.position == "GK" and p.plays_in(1)),
               key=lambda p: (-(p.leave or QUARTERS + 1), p.order), default=None)


def _assign_with_totals(players, q1_ids, target, pinned, totals, *, preferred_q1):
    quarters = tuple(range(1, QUARTERS + 1))
    first = set(q1_ids) if q1_ids is not None else None
    available = {p.id: tuple(q for q in quarters if p.plays_in(q)) for p in players}
    by_id = {p.id: p for p in players}
    for q, fixed in pinned.items():
        if any(pid not in by_id or q not in available[pid] for pid in fixed):
            raise AssignError(f"{q}쿼터에 출전할 수 없는 선수가 고정돼 있어요.")
        if any(list(fixed.values()).count(group) > capacity for group, capacity in target.items()):
            raise AssignError(f"{q}쿼터 고정 인원이 포메이션 자리를 초과해요.")
    choices = {}
    for p in players:
        allowed = available[p.id]
        fixed = {q for q, slots in pinned.items() if p.id in slots}
        ceiling = 2 if p.late else 3
        counts = (totals[p.id],) if p.id in totals else range(min(ceiling, len(allowed)), min(2, len(allowed)) - 1, -1)
        choices[p.id] = [combo for count in counts for combo in combinations(allowed, count)
                         if fixed.issubset(combo) and (first is None or (p.id in first) == (1 in combo))]
        if not choices[p.id]:
            name = p.name or f"선수 #{p.id}"
            raise AssignError(f"{name} 선수의 출전 횟수가 조퇴, 1쿼터 선택 또는 고정 배정과 충돌해요.")
        if first is None:
            choices[p.id].sort(key=lambda combo: (p.id in preferred_q1) != (1 in combo))
    ordered = sorted(players, key=lambda p: (len(choices[p.id]), p.id not in preferred_q1, -p.attendance, p.order))

    @lru_cache(maxsize=None)
    def solve(index, remaining, lock_preferred):
        if index == len(ordered):
            return () if not any(remaining) else None
        if max(remaining) > len(ordered) - index:
            return None
        pid = ordered[index].id
        for combo in choices[pid]:
            if lock_preferred and (pid in preferred_q1) != (1 in combo):
                continue
            if all(remaining[q - 1] for q in combo):
                tail = solve(index + 1, tuple(count - (q in combo) for q, count in enumerate(remaining, 1)),
                             lock_preferred)
                if tail is not None:
                    return (combo, *tail)
        return None

    capacities = (PER_Q,) * QUARTERS
    schedule = solve(0, capacities, True) if first is None else None
    if schedule is None:
        schedule = solve(0, capacities, False)
    if schedule is None:
        raise AssignError("지정한 출전 횟수로는 4쿼터를 채울 수 없어요. 출전 횟수, 1쿼터 선택 또는 고정 자리를 확인해 주세요.")
    result = {}
    for q in quarters:
        fixed = pinned.get(q, {})
        remaining = {group: limit - list(fixed.values()).count(group) for group, limit in target.items()}
        selected = [p for p, combo in zip(ordered, schedule) if q in combo and p.id not in fixed]
        result[q] = {**fixed, **_slots(selected, remaining)}
    return result


def assign(players, q1_ids=None, target=None, *, pinned=None, totals=None):
    """반환: {quarter: {player_id: 그룹 슬롯}}.  q1_ids: 1쿼터 수동 지정(11명).
    target: 포메이션 그룹 인원 (기본 4-4-2)."""
    target = target or TARGET
    n = len(players)
    if not n:
        raise AssignError("참석한 선수가 있어야 배정할 수 있어요")
    if n > MAX_N:
        raise AssignError(f"참석 {n}명: 최대 {MAX_N}명까지 가능해요")
    partial = partial_lineup(players)
    pinned = {q: dict(slots) for q, slots in (pinned or {}).items()}
    mn = {p.id: min(2, sum(p.plays_in(q) for q in range(1, QUARTERS + 1))) for p in players}  # 최소 출전
    by_id = {p.id: p for p in players}
    played = {p.id: 0 for p in players}
    late_players = any(p.late for p in players)
    first_available = sorted((p for p in players if p.plays_in(1)), key=lambda p: p.order)
    for p in players:
        if p.late and (p.id in pinned.get(1, {}) or sum(p.id in slots for slots in pinned.values()) > 2):
            raise AssignError(f"{p.name or '지각 선수'}의 고정 배정이 지각 기준과 충돌해요. 고정을 해제해 주세요.")
        if p.late and (totals or {}).get(p.id) == 3:
            raise AssignError(f"{p.name or '지각 선수'}는 최대 2쿼터까지 배정할 수 있어요.")

    if q1_ids is not None:
        if len(set(q1_ids)) != len(q1_ids) or not set(q1_ids) <= by_id.keys() or len(q1_ids) > PER_Q:
            raise AssignError("1쿼터는 참석자 중 최대 11명을 선택해 주세요")
        if any(by_id[pid].late for pid in q1_ids):
            raise AssignError("1쿼터에서 지각 선수를 제외한 뒤 다시 배정해 주세요.")
        if not partial and len(q1_ids) < PER_Q:
            q1_ids = list(dict.fromkeys([*q1_ids, *(pid for pid in pinned.get(1, {}) if pid in by_id)]))
            if len(q1_ids) > PER_Q:
                raise AssignError("1쿼터 지정 선수와 고정 자리를 합쳐 11명을 넘었어요.")
            q1_ids += [p.id for p in first_available if p.id not in q1_ids][:PER_Q - len(q1_ids)]
        q1 = [by_id[i] for i in q1_ids]
    else:
        ordered = first_available
        q1 = ordered if partial else ordered[:PER_Q]
        gks = [p for p in ordered[PER_Q:] if p.position == "GK"]
        if not gks:
            gks = [p for p in ordered[PER_Q:] if "GK" in p.choices]
        if not any("GK" in p.choices for p in q1) and gks:
            q1[-1] = gks[0]  # GK 필수 포함: 마지막 도착자와 교체

    keeper = starting_keeper(players) if target.get("GK") == 1 else None
    if keeper:
        for q in range(1, QUARTERS + 1):
            if not keeper.plays_in(q):
                continue
            fixed = pinned.setdefault(q, {})
            if any(group == "GK" and pid != keeper.id or pid == keeper.id and group != "GK"
                   for pid, group in fixed.items()):
                raise AssignError(f"{q}쿼터의 골키퍼 자리 또는 골키퍼 선수의 고정을 해제해 주세요.")
            fixed[keeper.id] = "GK"
        if keeper not in q1:
            replace = next((p for p in reversed(q1) if p.id not in pinned[1]), None)
            if len(q1) >= PER_Q:
                if replace is None:
                    raise AssignError("1쿼터에 골키퍼가 들어갈 자리가 없어요. 고정 자리를 확인해 주세요.")
                q1.remove(replace)
            q1.append(keeper)
            if q1_ids is not None:
                q1_ids = [p.id for p in q1]

    totals = totals or {}
    explicit_totals = bool(totals)
    if totals:
        if not totals.keys() <= by_id.keys() or any(count not in (2, 3) for count in totals.values()):
            raise AssignError("참석 선수의 출전 횟수는 2쿼터 또는 3쿼터로 지정해 주세요.")
        if partial:
            raise AssignError("쿼터당 11명을 채우기 어려운 경기에서는 출전 횟수를 자동으로 두고 배정해 주세요.")
    if keeper and not keeper.leave:
        if keeper.id in totals:
            raise AssignError("선발 골키퍼는 4쿼터 출전으로 배정돼요. 출전 횟수를 자동으로 바꿔 주세요.")
        if not partial:
            totals = {**totals, keeper.id: QUARTERS}
    if totals or (late_players and not partial):
        try:
            return _assign_with_totals(players, q1_ids, target, pinned, totals, preferred_q1={p.id for p in q1})
        except AssignError:
            if explicit_totals or not late_players:
                raise
            partial = True

    result = {}
    for q in range(1, QUARTERS + 1):
        fixed = pinned.get(q, {})
        if fixed or (pinned and q > 1):
            remaining = dict(target)
            for pid, position in fixed.items():
                if pid not in by_id or not by_id[pid].plays_in(q):
                    raise AssignError(f"{q}쿼터에 출전할 수 없는 선수가 고정돼 있어요. 고정을 해제한 뒤 다시 배정해 주세요.")
                remaining[position] -= 1
            preferred = {p.id for p in q1} if q == 1 else set()
            candidates = q1 if q == 1 and partial and q1_ids is not None else players
            sel = sorted((p for p in candidates if p.id not in fixed and p.plays_in(q)
                          and (not p.late or played[p.id] + sum(p.id in pinned.get(later, {}) for later in range(q + 1, QUARTERS + 1)) < 2)),
                         key=lambda p: (p.id not in preferred, played[p.id], p.leave or 9,
                                        -p.attendance if q > 1 else 0, p.order))
            result[q] = {**fixed, **_slots(sel, remaining, keep_vacant=partial, preserve_order=True)}
        elif q == 1:
            sel = q1
            result[q] = _slots(sel, target, keep_vacant=partial)
        elif partial:
            sel = sorted((p for p in players if p.plays_in(q) and (not p.late or played[p.id] < 2)),
                         key=lambda p: (played[p.id], p.leave or 9, -p.attendance, p.order))
            result[q] = _slots(sel, target, keep_vacant=True)
        else:
            avail = lambda p: sum(p.plays_in(x) for x in range(q, QUARTERS + 1))  # 남은 출전 가능 쿼터
            ok = [p for p in players if p.plays_in(q)]
            # 남은 쿼터를 다 뛰어야 최소 출전(보통 2쿼터) 채우는 사람은 필수
            must = [p for p in ok if mn[p.id] - played[p.id] >= avail(p)]
            if len(must) > PER_Q:
                raise AssignError("1쿼터 구성(또는 조퇴 인원) 때문에 전원 2쿼터 출전이 불가능해요")
            cands = [p for p in ok if p not in must and played[p.id] < 3]
            sel = must + _pick(cands, PER_Q - len(must), played, target, must)
            result[q] = _slots(sel, target)
        for pid in result[q]:
            played[pid] += 1
    return result


def summary(result):
    """{player_id: 출전 쿼터 수}"""
    c = {}
    for q in result.values():
        for pid in q:
            c[pid] = c.get(pid, 0) + 1
    return c
