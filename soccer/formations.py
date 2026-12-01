"""포메이션: 공격 → 수비 순 줄 단위 세부 포지션."""
FORMATIONS = {
    "4-4-2": [["LS", "RS"], ["LM", "LCM", "RCM", "RM"], ["LB", "LCB", "RCB", "RB"], ["GK"]],
    "4-3-3": [["LW", "ST", "RW"], ["LCM", "CM", "RCM"], ["LB", "LCB", "RCB", "RB"], ["GK"]],
    "4-2-3-1": [["ST"], ["LAM", "CAM", "RAM"], ["LDM", "RDM"], ["LB", "LCB", "RCB", "RB"], ["GK"]],
    "4-2-1-3": [["LW", "ST", "RW"], ["CAM"], ["LDM", "RDM"], ["LB", "LCB", "RCB", "RB"], ["GK"]],
    "4-1-4-1": [["ST"], ["LM", "LCM", "RCM", "RM"], ["CDM"], ["LB", "LCB", "RCB", "RB"], ["GK"]],
    "3-5-2": [["LS", "RS"], ["LM", "LCM", "CM", "RCM", "RM"], ["LCB", "CB", "RCB"], ["GK"]],
}
DEFAULT = "4-4-2"
GROUP = {"GK": "GK"}
GROUP.update({s: "DF" for s in ("LB", "LCB", "CB", "RCB", "RB")})
GROUP.update({s: "MF" for s in ("LM", "LCM", "CM", "RCM", "RM", "LAM", "CAM", "RAM", "LDM", "RDM", "CDM")})
GROUP.update({s: "FW" for s in ("LS", "RS", "ST", "LW", "RW")})


def target(name):
    """포메이션의 그룹별 인원 {GK:1, DF:4, MF:4, FW:2}"""
    t = {"GK": 0, "DF": 0, "MF": 0, "FW": 0}
    for row in FORMATIONS.get(name, FORMATIONS[DEFAULT]):
        for s in row:
            t[GROUP[s]] += 1
    return t


def place(group_slots, name, order=None, foot=None, pinned=None):
    """{pid: 그룹} → {pid: 세부 포지션}. order: pid 우선순위(작을수록 앞/왼쪽).
    foot: {pid: "L"/"R"/"B"} 주발. 왼발은 왼쪽 자리, 오른발은 오른쪽 자리부터."""
    free = {g: [s for row in FORMATIONS.get(name, FORMATIONS[DEFAULT]) for s in row if GROUP[s] == g]
            for g in ("GK", "DF", "MF", "FW")}
    foot = foot or {}
    ps = sorted(group_slots, key=lambda p: (order or {}).get(p, 0))
    out = dict(pinned or {})
    for slot in out.values():
        free[GROUP[slot]].remove(slot)
    for side in ("L", "R", None):
        for pid in ps:
            if pid in out or (side and foot.get(pid) != side):
                continue
            fl = free[group_slots[pid]]
            out[pid] = (fl.pop() if side == "R" else fl.pop(0)) if fl else group_slots[pid]
    return out
