"""포메이션: 공격 → 수비 순 줄 단위 세부 포지션."""
FORMATIONS = {
    "4-4-2": [["LS", "RS"], ["LM", "LCM", "RCM", "RM"], ["LB", "LCB", "RCB", "RB"], ["GK"]],
    "4-3-3": [["LW", "ST", "RW"], ["LCM", "CM", "RCM"], ["LB", "LCB", "RCB", "RB"], ["GK"]],
    "4-2-3-1": [["ST"], ["LAM", "CAM", "RAM"], ["LDM", "RDM"], ["LB", "LCB", "RCB", "RB"], ["GK"]],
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


def place(group_slots, name, order=None):
    """{pid: 그룹} → {pid: 세부 포지션}. order: pid 우선순위(작을수록 앞/왼쪽)."""
    free = {g: [s for row in FORMATIONS.get(name, FORMATIONS[DEFAULT]) for s in row if GROUP[s] == g]
            for g in ("GK", "DF", "MF", "FW")}
    out = {}
    for pid in sorted(group_slots, key=lambda p: (order or {}).get(p, 0)):
        g = group_slots[pid]
        out[pid] = free[g].pop(0) if free[g] else g
    return out
