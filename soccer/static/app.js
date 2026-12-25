// 유니폼 색: 밝은 색이면 흰 글자가 읽히는 색을 골라 씀 (서버 themes.team_colors와 같은 규칙)
const rgb = h => [1, 3, 5].map(i => parseInt(h.slice(i, i + 2), 16));
const whiteContrast = h => {
  const [r, g, b] = rgb(h).map(x => x / 255).map(x => x <= .03928 ? x / 12.92 : ((x + .055) / 1.055) ** 2.4);
  return 1.05 / (.2126 * r + .7152 * g + .0722 * b + .05);
};
const readable = h => {
  if (whiteContrast(h) < 2.6) return null;
  while (whiteContrast(h) < 4.5) h = "#" + rgb(h).map(x => Math.floor(x * .96).toString(16).padStart(2, "0")).join("");
  return h;
};
const kitTheme = (a, b) => readable(a) ? [readable(a), b] : [readable(b) || "#1f2937", a];
// 첫 글자 엠블럼 (서버 emblem._letter와 같은 규칙)
const paintShield = (el, a, b, skin) => {
  const lum = h => rgb(h).reduce((s, x, i) => s + x * [.2126, .7152, .0722][i], 0);
  const v = {"--ec1": a, "--ec2": b, "--ect": lum(a) < 140 ? "#fff" : "#16201a", "--eco": lum(b) > 220 ? "#c5cbd3" : "#fff"};
  for (const [k, c] of Object.entries(v)) skin === "c" ? el.style.setProperty(k, c) : el.style.removeProperty(k);
};
{
  const $ = (s, r = document) => r.querySelector(s), $$ = (s, r = document) => [...r.querySelectorAll(s)];
  $("#team-member-search")?.addEventListener("input", event => {
    const query = event.target.value.trim().normalize().toLocaleLowerCase("ko");
    let found = false;
    $$("[data-roster-name]").forEach(row => {
      row.hidden = !row.dataset.rosterName.normalize().toLocaleLowerCase("ko").includes(query);
      found ||= !row.hidden;
    });
    $("#team-member-empty").hidden = found;
  });
  const participantPicker = $("[data-participant-picker]");
  if (participantPicker) participantPicker.addEventListener("change", () => {
    $("[data-participant-count]", participantPicker).textContent = $$('input[name="participant"]:checked', participantPicker).length;
  });
  $$("[data-poll-key]").forEach(card => {
    const key = "poll:dismissed:" + card.dataset.pollKey;
    try { card.hidden = localStorage.getItem(key) === "1"; } catch {}
    const expire = () => {
      const remaining = Date.parse(card.dataset.deadline) - Date.now();
      if (remaining <= 0) card.hidden = true;
      else if (!card.hidden) setTimeout(expire, Math.min(remaining, 2147483647));
    };
    expire();
    $("[data-poll-dismiss]", card).onclick = () => {
      card.hidden = true;
      try { localStorage.setItem(key, "1"); } catch {}
      $(".poll-history")?.focus();
    };
  });
  const pollDock = $("[data-team-poll-dock]");
  if (pollDock) {
    const polls = $$("[data-pending-poll]", pollDock).map(({ dataset }) => ({
      ...dataset, deadline: Date.parse(dataset.deadline), key: "poll:dismissed:" + dataset.key
    }));
    const dismissed = new Set();
    for (const poll of polls) {
      try { if (localStorage.getItem(poll.key) === "1") dismissed.add(poll.key); } catch {}
    }
    const title = $("[data-poll-title]", pollDock);
    const open = $("[data-poll-open]", pollDock);
    const action = $("[data-poll-action]", open);
    const hide = $("[data-poll-hide]", pollDock);
    const undo = $("[data-poll-undo]");
    const undoButton = $("button", undo);
    let expiryTimer, undoTimer, recentlyHidden = [];
    const visible = () => polls.filter(poll => poll.deadline > Date.now() && !dismissed.has(poll.key));
    const refresh = () => {
      clearTimeout(expiryTimer);
      const pending = visible();
      pollDock.hidden = !pending.length;
      if (!pending.length) {
        if (pollDock.contains(document.activeElement)) $(".poll-history")?.focus();
        return;
      }
      const [first] = pending;
      title.textContent = pending.length === 1 ? "팀 투표 · " + first.question : `미참여 팀 투표 ${pending.length}건`;
      open.href = pending.length === 1 ? first.url : pollDock.dataset.history;
      action.textContent = pending.length === 1 ? "투표하기" : "전체 보기";
      expiryTimer = setTimeout(refresh, Math.min(first.deadline - Date.now(), 2147483647));
    };
    const endUndo = () => {
      if (undo.contains(document.activeElement)) $(".poll-history")?.focus();
      undo.hidden = true;
    };
    hide.hidden = false;
    hide.onclick = () => {
      recentlyHidden = visible();
      for (const poll of recentlyHidden) {
        dismissed.add(poll.key);
        try { localStorage.setItem(poll.key, "1"); } catch {}
      }
      undo.hidden = false;
      undoButton.focus({ preventScroll: true });
      refresh();
      clearTimeout(undoTimer);
      undoTimer = setTimeout(endUndo, 8000);
    };
    undoButton.onclick = () => {
      clearTimeout(undoTimer);
      for (const poll of recentlyHidden) {
        dismissed.delete(poll.key);
        try { localStorage.removeItem(poll.key); } catch {}
      }
      refresh();
      if (!pollDock.hidden) open.focus({ preventScroll: true });
      endUndo();
    };
    window.addEventListener("pageshow", refresh);
    refresh();
  }
  const voteDock = $(".vote-dock");
  const leaveToggle = $("[data-leave-toggle]");
  if (leaveToggle) {
    const form = document.getElementById(leaveToggle.getAttribute("aria-controls"));
    const card = leaveToggle.closest(".votebar");
    const setLeaveOpen = open => {
      form.hidden = !open;
      card.classList.toggle("leave-open", open);
      leaveToggle.setAttribute("aria-expanded", String(open));
      (open ? ($('button[aria-current="true"]', form) || $('button[name="leave"]', form)) : leaveToggle)
        .focus({ preventScroll: true });
    };
    leaveToggle.onclick = () => setLeaveOpen(true);
    $("[data-leave-close]", form).onclick = () => setLeaveOpen(false);
    form.addEventListener("keydown", event => {
      if (event.key === "Escape") setLeaveOpen(false);
    });
  }
  if (voteDock && window.ResizeObserver) {
    new ResizeObserver(() => {
      document.documentElement.style.setProperty("--vote-dock-height", voteDock.offsetHeight + "px");
    }).observe(voteDock);
  }
  $$("[data-team-ballot]").forEach(form => form.addEventListener("submit", event => {
    if ($('input[name="choice"]:checked', form)) return;
    event.preventDefault();
    $("[data-ballot-error]", form).hidden = false;
    $('input[name="choice"]', form).focus();
  }));
  const options = $("[data-poll-options]"), addOption = $("[data-poll-add]");
  if (options && addOption) {
    const rows = () => $$("[data-poll-option]", options);
    const sync = () => {
      rows().forEach((row, index) => $("input", row).setAttribute("aria-label", "선택지 " + (index + 1)));
      addOption.disabled = rows().length >= 12;
    };
    const removable = row => {
      const remove = document.createElement("button");
      remove.className = "btn sm ghost";
      remove.type = "button";
      remove.textContent = "삭제";
      remove.onclick = () => { row.remove(); sync(); addOption.focus(); };
      row.append(remove);
    };
    rows().slice(2).forEach(removable);
    addOption.onclick = () => {
      const row = document.createElement("div");
      row.className = "row";
      row.dataset.pollOption = "";
      const input = document.createElement("input");
      input.className = "grow";
      input.name = "option";
      input.maxLength = 80;
      row.append(input);
      removable(row);
      options.append(row);
      sync();
      input.focus();
    };
    sync();
  }
  const screenSwitch = $(".screen-switch");
  if (screenSwitch) {
    document.addEventListener("click", event => {
      if (!screenSwitch.contains(event.target)) screenSwitch.open = false;
    });
    screenSwitch.addEventListener("keydown", event => {
      if (event.key !== "Escape" || !screenSwitch.open) return;
      screenSwitch.open = false;
      $("summary", screenSwitch).focus();
    });
  }
  const store = {get: k => { try { return JSON.parse(localStorage.getItem(k)); } catch { return null; } },
                 set: (k, v) => { try { localStorage.setItem(k, JSON.stringify(v)); } catch {} }};
  // 쿼터 탭 (data-g 그룹별)
  let curQ = 1;
  const pick = (g, q) => {
    $$(`.qtabs[data-g="${g}"] button`).forEach(button => {
      const selected = button.dataset.q === q;
      button.classList.toggle("on", selected);
      if (g === "r") {
        button.setAttribute("aria-selected", String(selected));
        button.tabIndex = selected ? 0 : -1;
      }
    });
    $$(`.qpanel[data-g="${g}"]`).forEach(p => p.hidden = !(g === "q" && q === "all") && p.id !== (g === "q" ? "q" : "rq") + q);
    if (g === "q") { const w = $(".qwrap"); if (w) w.classList.toggle("all", q === "all"); }
    if (g === "r") {
      const tools = $("#record-event-tools");
      if (q === "all" && tools) {
        $("#record-event-quarter", tools).textContent = "전체 기록";
        $("#record-add-event", tools).dataset.open = "record-event-" + tools.dataset.defaultQ;
      }
      if (q !== "all") {
        curQ = +q;
        if (tools) {
          $("#record-event-quarter", tools).textContent = q + "쿼터 기록";
          $("#record-add-event", tools).dataset.open = "record-event-" + q;
        }
        $$("[data-live-add]").forEach(b => b.dataset.open = "record-event-" + q);
        $$("[data-live-quarter]").forEach(i => i.value = q);
      }
    }
  };
  $$(".qtabs button").forEach(b => b.onclick = () => pick(b.closest(".qtabs").dataset.g, b.dataset.q));
  const recordTabList = $('.qtabs[data-g="r"]');
  if (recordTabList) {
    const tabs = $$('[role="tab"]', recordTabList);
    recordTabList.addEventListener("keydown", event => {
      const index = tabs.indexOf(event.target);
      if (index < 0) return;
      const next = {
        ArrowLeft: (index - 1 + tabs.length) % tabs.length,
        ArrowRight: (index + 1) % tabs.length,
        Home: 0,
        End: tabs.length - 1
      }[event.key];
      if (next === undefined) return;
      event.preventDefault();
      pick("r", tabs[next].dataset.q);
      tabs[next].focus();
    });
  }
  const qbox = $("#quarter-records-box");
  if (qbox && (/^#rq/.test(location.hash) || location.hash === "#quarter-records")) qbox.open = true;
  const rosterBox = $("#historical-roster");
  const openRoster = () => { if (rosterBox && location.hash === "#historical-roster") rosterBox.open = true; };
  openRoster(); addEventListener("hashchange", openRoster);
  const h = location.hash.match(/^#(r?q)([1-4]|all)$/);
  if (h) pick(h[1] === "q" ? "q" : "r", h[2]);
  if (location.hash === "#team-match-settings") {
    const settings = $("#team-match-settings");
    if (settings) settings.open = true;
  }
  const calendar = $("[data-calendar-month]");
  if (calendar) {
    const key = "calendar:scroll:" + calendar.dataset.calendarMonth;
    try {
      const saved = sessionStorage.getItem(key);
      sessionStorage.removeItem(key);
      if (saved !== null) requestAnimationFrame(() => scrollTo(0, Number(saved)));
    } catch {}
    $$("[data-calendar-link]").forEach(link => link.addEventListener("click", () => {
      try { sessionStorage.setItem(key, String(scrollY)); } catch {}
    }));
  }
  const recordLinks = $$("[data-record-order]");
  if (recordLinks.length) {
    const key = "records:scroll:" + recordLinks[0].dataset.recordOrder;
    try {
      const saved = sessionStorage.getItem(key);
      sessionStorage.removeItem(key);
      if (saved !== null) requestAnimationFrame(() => scrollTo(0, Number(saved)));
    } catch {}
    recordLinks.forEach(link => link.addEventListener("click", () => {
      try { sessionStorage.setItem(key, String(scrollY)); } catch {}
    }));
  }
  // 1쿼터 체크 인원 표시
  const q1 = $$("input.q1"), cn = $$("#q1n").map(n => [n, $$("input.q1", n.closest(".sqroot") || document)]);
  q1.forEach(input => { input.checked = input.defaultChecked; });
  if ($(".sqroot")) window.addEventListener("pageshow", event => {
    if (event.persisted) location.reload();
  });
  const cnt = () => cn.forEach(([n, q]) => n.textContent = q.filter(x => x.checked).length);
  let savingNotes = 0;
  let noteQueue = Promise.resolve();
  $$("[data-note-url]").forEach(row => {
    const buttons = $$(".nt", row), leave = $(".nsel", row), feedback = $(".note-feedback", row);
    let saved = {
      note: buttons.find(button => button.classList.contains("on"))?.value,
      leave: Array.from(leave.options).find(option => option.defaultSelected)?.value ?? ""
    };
    const paint = ({note, leave: quarter}) => {
      buttons.forEach(button => {
        const active = button.value === note;
        button.classList.toggle("on", active);
        button.setAttribute("aria-pressed", String(active));
      });
      leave.value = quarter || "";
      leave.classList.toggle("on", !!quarter);
    };
    const save = async (field, value) => {
      if (leave.disabled) return;
      paint({...saved, [field === "arrival" ? "note" : "leave"]: value});
      [...buttons, leave].forEach(control => control.disabled = true);
      savingNotes++;
      feedback.textContent = "저장 중…";
      try {
        const request = noteQueue.then(() => fetch(row.dataset.noteUrl, {
          method: "POST", headers: {Accept: "application/json"},
          body: new URLSearchParams({[field]: value})
        }).then(async response => {
          const data = await response.json();
          if (!response.ok) throw Error(data.error || "");
          return data;
        }));
        noteQueue = request.catch(() => {});
        saved = await request;
        paint(saved);
        const total = $(`select[name="quarter_total_${row.dataset.notePlayer}"]`);
        if (total) {
          const late = saved.note === "late";
          if (late && total.value === "3") total.value = "";
          $('option[value="3"]', total).disabled = late;
        }
        const arrivalSummary = $("#squad-arrival-summary");
        if (arrivalSummary && saved.first_come) {
          arrivalSummary.textContent = "선착순 " + Object.keys(saved.first_come).length + "명 · 지각 " +
            $$(".arrive .nt.late.on").length + "명";
        }
        if (saved.first_come) $$("[data-note-player]").forEach(memberRow => {
          const button = $(".nt.early", memberRow);
          const number = saved.first_come[memberRow.dataset.notePlayer];
          const badge = $(".arrival-number", button);
          badge.textContent = number || "";
          badge.hidden = !number;
          button.setAttribute("aria-label", memberRow.dataset.noteName + " 선착순" + (number ? " " + number + "번" : ""));
        });
        $$(".squad:not(.preview) .bch").filter(chip => chip.dataset.pid === row.dataset.notePlayer).forEach(chip => {
          const meta = $(".bench-player-meta", chip);
          const quarters = $(".qst", meta);
          $$(".ntag", meta).forEach(tag => tag.remove());
          chip.toggleAttribute("data-unavailable", !!saved.leave && Number(chip.closest(".squad").dataset.q) >= saved.leave);
          if (saved.leave) {
            const tag = document.createElement("em");
            tag.className = "ntag leave";
            tag.textContent = (saved.leave - 1) + "Q 후 조퇴";
            tag.setAttribute("aria-label", (saved.leave - 1) + "쿼터 후 조퇴");
            meta.insertBefore(tag, quarters);
          }
          const arrival = saved.note && buttons.find(button => button.value === saved.note)?.dataset.label;
          if (arrival) {
            const tag = document.createElement("em");
            tag.className = "ntag " + saved.note;
            tag.textContent = arrival;
            meta.append(tag);
          }
        });
        feedback.textContent = "";
        row.dispatchEvent(new Event("note-saved", {bubbles: true}));
      } catch (error) {
        paint(saved);
        feedback.textContent = error.message === "선착순 11명이 모두 찼어요." ? error.message : "저장 확인 실패 · 다시 시도해 주세요";
      } finally {
        savingNotes--;
        [...buttons, leave].forEach(control => control.disabled = false);
      }
    };
    buttons.forEach(button => button.onclick = () => save("arrival", saved.note === button.value ? "" : button.value));
    leave.onchange = () => save("leave", leave.value);
    paint(saved);
    window.addEventListener("pageshow", () => {
      if (!leave.disabled) paint(saved);
    });
  });
  $("#assign")?.addEventListener("submit", event => {
    if (savingNotes) event.preventDefault();
  });
  cnt();
  // 스쿼드: 축구장 + 끌어서 자리 바꾸기/교체 (터치 지원: pointer 이벤트)
  const fix = el => { if (el.dataset.slot) el.classList.toggle("off", !!el.dataset.pid && !(el.dataset.pp || "").split(",").includes(el.dataset.g)); };
  const swapEls = (a, b) => {
    [a.dataset.pid, b.dataset.pid] = [b.dataset.pid || "", a.dataset.pid || ""];
    [a.dataset.pp, b.dataset.pp] = [b.dataset.pp || "", a.dataset.pp || ""];
    const ta = $(".tk", a), tb = $(".tk", b);
    [ta.textContent, tb.textContent] = [tb.textContent, ta.textContent];
    if (a.dataset.slot && !a.dataset.pid) ta.textContent = "-";
    if (b.dataset.slot && !b.dataset.pid) tb.textContent = "-";
    fix(a); fix(b);
  };
  const dnd = (root, onDrop, onHold) => {
    let src = null, ghost = null, sx = 0, sy = 0, pointer = null, holdTimer, suppressClickUntil = 0;
    root.addEventListener("click", event => {
      if (event.detail && performance.now() < suppressClickUntil) event.stopImmediatePropagation();
    }, true);
    const under = e => {
      ghost.hidden = true; const el = document.elementFromPoint(e.clientX, e.clientY); ghost.hidden = false;
      const t = el && el.closest("[data-slot],.bch,.chips");
      return t && root.contains(t) && t !== src && !t.hasAttribute("data-pinned") ? t : null;
    };
    const end = () => {
      clearTimeout(holdTimer);
      if (ghost) ghost.remove();
      if (src) src.classList.remove("dragging");
      $$(".over", root).forEach(x => x.classList.remove("over")); src = ghost = null;
      pointer = null;
    };
    root.addEventListener("pointerdown", e => {
      const t = e.target.closest("[data-pid]");
      if (e.pointerType !== "mouse" || e.button !== 0 || pointer !== null || !t || !t.dataset.pid) return;
      src = t; sx = e.clientX; sy = e.clientY; pointer = e.pointerId; t.setPointerCapture(e.pointerId);
      if (onHold && t.dataset.slot) holdTimer = setTimeout(() => {
        suppressClickUntil = performance.now() + 500;
        end();
        onHold(t);
      }, 550);
    });
    root.addEventListener("pointermove", e => {
      if (!src || e.pointerId !== pointer) return;
      if (!ghost) {
        if (Math.hypot(e.clientX - sx, e.clientY - sy) < 6) return;
        clearTimeout(holdTimer);
        if (src.hasAttribute("data-pinned")) { end(); return; }
        ghost = src.cloneNode(true); ghost.classList.add("dragghost"); document.body.append(ghost); src.classList.add("dragging");
      }
      ghost.style.left = e.clientX + "px"; ghost.style.top = e.clientY + "px";
      $$(".over", root).forEach(x => x.classList.remove("over"));
      const t = under(e); if (t) t.classList.add("over");
    });
    root.addEventListener("pointerup", e => {
      if (e.pointerId !== pointer) return;
      if (src && ghost) {
        suppressClickUntil = performance.now() + 250;
        const s = src, t = under(e);
        end();
        if (t) onDrop(s, t.matches(".chips") ? null : t);
      } else end();
    });
    root.addEventListener("pointercancel", end);
    if (onHold) root.addEventListener("contextmenu", e => {
      if (e.target.closest("[data-slot][data-pid]:not([data-pid=''])")) e.preventDefault();
    });
  };
  // 배정 후: 출전 쿼터 수 다시 세기
  const recount = () => {
    const qs = {};
    $$(".squad:not(.preview)").forEach(sq => $$("[data-slot]", sq).forEach(s => {
      if (s.dataset.pid) (qs[s.dataset.pid] = qs[s.dataset.pid] || new Set()).add(+sq.dataset.q);
    }));
    $$(".qst").forEach(st => {
      const h = st.closest("[data-pid]") || st.closest("li")?.querySelector("input.q1");
      const s = qs[h?.dataset.pid || h?.value] || new Set();
      const suffix = st.closest(".bench") ? "Q" : "쿼";
      st.innerHTML = [...s].sort().map(q => `<i class="q${q}">${q}${suffix}</i>`).join("");
      const n = st.parentElement.querySelector(".qn") || st.closest("li")?.querySelector(".qn"); if (n) n.textContent = s.size + "쿼터";
    });
  };
  const swf = $("#swapf");
  let savingSwap = false;
  const picker = $("#squad-player-picker");
  const attachPicker = (sq, onDrop, onPin) => {
    sq.addEventListener("click", event => {
      const slot = event.target.closest("button[data-slot]");
      if (!picker || !slot || !sq.contains(slot) || savingSwap) return;
      $("#squad-picker-title", picker).textContent = sq.dataset.q + "쿼터 · " + slot.dataset.slot;
      const name = $(".tk", slot).textContent;
      const pinned = slot.hasAttribute("data-pinned");
      $("[data-picker-current]", picker).textContent = slot.dataset.pid
        ? "현재 선수 · " + name + (pinned ? " · 고정됨" : "") : "비어 있는 포지션";
      const list = $("[data-picker-list]", picker);
      list.replaceChildren();
      const appearances = new Map();
      if (!sq.classList.contains("preview")) {
        $$(".squad:not(.preview) [data-slot][data-pid]").forEach(position => {
          const pid = position.dataset.pid;
          if (!pid) return;
          const quarters = appearances.get(pid) || [];
          quarters.push(Number(position.closest(".squad").dataset.q));
          appearances.set(pid, quarters);
        });
      }
      const heading = title => {
        const label = document.createElement("p");
        label.textContent = title;
        list.append(label);
      };
      const button = (label, detail, action, disabled = false, player = null) => {
        const option = document.createElement("button");
        option.type = "button";
        option.className = "poll-choice squad-picker-option";
        if (player) option.dataset.playerPosition = player.dataset.pp.split(",")[0];
        option.disabled = disabled;
        if (disabled) option.title = "이 쿼터에 출전할 수 없어요.";
        const top = document.createElement("span");
        top.className = "squad-picker-top";
        const name = document.createElement("span");
        name.className = "squad-picker-name";
        name.textContent = label;
        top.append(name);
        const meta = document.createElement("span");
        meta.className = "squad-picker-meta";
        if (player?.dataset.slot) {
          meta.append($(".pos", player).cloneNode(true));
        } else if (detail) {
          const hint = document.createElement("small");
          hint.textContent = detail;
          meta.append(hint);
        } else {
          option.classList.add("squad-picker-action");
        }
        if (player && !sq.classList.contains("preview")) {
          const quarters = appearances.get(player.dataset.pid) || [];
          const tags = document.createElement("span");
          tags.className = "qst picker-quarters";
          tags.setAttribute("aria-label", quarters.length
            ? quarters.join(", ") + "쿼터 배정" : "배정 없음");
          if (!quarters.length) {
            tags.textContent = "배정 없음";
          } else {
            for (const quarter of quarters.sort((a, b) => a - b)) {
              const tag = document.createElement("i");
              tag.textContent = quarter + "쿼";
              tags.append(tag);
            }
          }
          meta.append(tags);
        }
        if (meta.childElementCount) top.append(meta);
        option.prepend(top);
        option.onclick = () => { picker.close(); action(); };
        list.append(option);
      };
      const rank = player => {
        const index = player.dataset.pp.split(",").indexOf(slot.dataset.g);
        return index === -1 ? Infinity : index;
      };
      if (!pinned) {
        const bench = $$(".bch", sq).sort((a, b) =>
          Number(a.hasAttribute("data-unavailable")) - Number(b.hasAttribute("data-unavailable")) || rank(a) - rank(b));
        heading(bench.length ? "대기 선수" : "대기 선수가 없어요.");
        for (const player of bench) {
          const unavailable = player.hasAttribute("data-unavailable");
          const position = $(".pos", player).textContent;
          button($(".tk", player).textContent, position, () => onDrop(player, slot), unavailable, player);
        }
        const occupied = Boolean(slot.dataset.pid);
        const others = $$("button[data-slot]", sq).filter(other =>
          other !== slot && other.dataset.pid && !other.hasAttribute("data-pinned"));
        if (others.length) heading(occupied ? "출전 선수와 자리 교환" : "출전 선수 이동");
        for (const other of others) button($(".tk", other).textContent, other.dataset.slot, () => onDrop(other, slot), false, other);
        if (occupied) button("대기석으로 이동", "", () => onDrop(slot, null));
      }
      if (onPin && slot.dataset.pid) button(pinned ? "포지션 고정 해제" : "포지션 고정", "", () => onPin(slot));
      picker.showModal();
    });
  };
  $$(".squad.dnd:not(.preview)").forEach(sq => {
    const swap = async (s, t) => {
    if (savingSwap) return;
    const sb = s.matches(".bch"), tb = t?.matches(".bch");
    if (sb && (!t || tb)) return;
    const pid = tb ? t.dataset.pid : s.dataset.pid;
    const slot = (tb ? s.dataset.slot : t?.dataset.slot) || "";
    const panel = sq.closest(".qpanel");
    const feedback = $("[data-swap-feedback]", panel);
    savingSwap = true;
    feedback.hidden = false;
    feedback.textContent = "선수 교체 저장 중…";
    try {
      const response = await fetch(swf.action, {
        method: "POST", keepalive: true,
        body: new URLSearchParams({quarter: sq.dataset.q, slot, in_id: pid})
      });
      if (!response.ok || !response.redirected) throw Error();
      const page = new DOMParser().parseFromString(await response.text(), "text/html");
      const message = $(".alert", page);
      const savedPanel = page.getElementById(panel.id);
      if (!savedPanel) {
        if (message) throw Error(message.textContent);
        location.assign(response.url);
        return;
      }
      sq.replaceChildren(...$(".squad", savedPanel).childNodes);
      $(".squad-pins", panel).replaceChildren(...$(".squad-pins", savedPanel).childNodes);
      recount();
      feedback.textContent = message ? message.textContent : "배정 저장됨";
      if (!message && slot) {
        const updated = $$("[data-slot]", sq).find(position => position.dataset.slot === slot);
        updated?.classList.add("swap-highlight");
        setTimeout(() => updated?.classList.remove("swap-highlight"), 1200);
      }
    } catch (error) {
      feedback.textContent = error.message || "저장을 확인하지 못했어요. 새로고침 후 현재 배정을 확인해 주세요.";
    } finally {
      savingSwap = false;
    }
    };
    const pin = async slot => {
    if (savingSwap) return;
    savingSwap = true;
    const panel = sq.closest(".qpanel"), feedback = $("[data-pin-feedback]", panel);
    try {
      const response = await fetch(sq.dataset.pinUrl.replace("/SLOT/", "/" + slot.dataset.slot + "/"), {
        method: "POST", headers: {Accept: "application/json"},
        body: new URLSearchParams({pinned: slot.hasAttribute("data-pinned") ? "0" : "1"})
      });
      if (!response.ok) throw Error();
      const {pinned} = await response.json();
      slot.toggleAttribute("data-pinned", pinned);
      $(".pin-label", slot)?.remove();
      if (pinned) {
        const label = document.createElement("small");
        label.className = "pin-label";
        label.textContent = "고정";
        slot.append(label);
      }
      const count = $$("[data-pinned]", sq).length;
      const countLabel = $("[data-pin-count]", panel);
      if (countLabel) countLabel.textContent = count ? " · " + count + "명" : "";
      const summary = $("#reassign-summary");
      if (summary) {
        const allPins = $$(".squad:not(.preview) [data-slot][data-pinned]").length;
        summary.textContent = allPins ? "고정 자리 " + allPins + "개 유지 · 나머지 재배정" : "고정 자리 없음 · 모든 자리 재배정";
      }
      const button = $("[data-pin-slot='" + slot.dataset.slot + "'] button", panel);
      if (button) {
        button.value = pinned ? "0" : "1";
        button.textContent = pinned ? "고정 해제" : "고정";
      }
      feedback.hidden = true;
    } catch {
      feedback.textContent = "고정 상태 저장에 실패했어요. 다시 시도해 주세요.";
      feedback.hidden = false;
    } finally {
      savingSwap = false;
    }
    };
    dnd(sq, swap, pin);
    attachPicker(sq, swap, pin);
  });
  // 배정 전: 1쿼터 체크하면 축구장에 바로 표시, 끌어서 자리 조정
  const pv = $(".squad.preview");
  if (pv) {
    const root = pv.closest(".sqroot") || document, q1 = $$("input.q1", root);
    const fm = JSON.parse($("#fmdata", root).textContent), sel = $("#fm", root), pitch = $(".pitch", pv), chips = $(".chips", pv);
    const draft = JSON.parse($("#lineup-draft", root).textContent);
    const draftFeedback = $("#lineup-draft-feedback", root);
    const q1Mode = $('input[name="q1_mode"]', root);
    if (draft && draft.manual !== false) q1Mode.value = "manual";
    let draftSaving = false, nextDraft = null;
    const info = Object.fromEntries(q1.map(x => [x.value, x]));
    const prefs = pid => [info[pid].dataset.pos, ...(info[pid].dataset.prefs || "").split(",").filter(Boolean)];
    const put = (el, pid) => {
      el.dataset.pid = pid || ""; el.dataset.pp = pid ? prefs(pid).join(",") : "";
      $(".tk", el).textContent = pid ? info[pid].dataset.name : "-"; fix(el);
    };
    const build = () => {
      pitch.innerHTML = fm[sel.value].map(line => `<div class="line">${line.map(([s, g]) =>
        `<button type="button" class="pl" data-slot="${s}" data-g="${g}" data-pid=""><i class="pos ${g}">${s}</i><b class="tk">-</b></button>`).join("")}</div>`).join("");
      $("#pvfm", root).textContent = sel.value;
    };
    const sync = () => {
      const late = x => Boolean($(".nt.late.on", x.closest("li")));
      q1.filter(late).forEach(x => { x.checked = false; });
      const on = q1.filter(x => x.checked).map(x => x.value), slots = $$("[data-slot]", pv);
      slots.forEach(s => { if (s.dataset.pid && !on.includes(s.dataset.pid)) put(s, ""); });
      const placed = new Set(slots.map(s => s.dataset.pid).filter(Boolean));
      const ranks = pv.dataset.partial === "yes" ? [0, 1, 2] : [0, 1, 2, 9];
      for (const rank of ranks) on.filter(p => !placed.has(p)).forEach(p => {
        const want = prefs(p)[rank];
        if (rank < 9 && !want) return;
        const ok = s => !s.dataset.pid && (rank === 9 || s.dataset.g === want);
        const t = info[p].dataset.foot === "R" ? slots.findLast(ok) : slots.find(ok);  // 오른발은 오른쪽 자리부터
        if (t) { put(t, p); placed.add(p); }
      });
      chips.innerHTML = "";
      q1.filter(x => !placed.has(x.value)).forEach(x => {
        const c = document.createElement("span"); c.className = "bch";
        c.toggleAttribute("data-unavailable", late(x));
        c.innerHTML = `<span class="bench-player-name"><i class="pos ${x.dataset.pos}">${x.dataset.pos}</i><b class="tk"></b></span>`;
        $(".tk", c).textContent = x.dataset.name; c.dataset.pid = x.value; c.dataset.pp = prefs(x.value).join(",");
        chips.append(c);
      });
      $("#q1slots", root).value = slots.filter(s => s.dataset.pid).map(s => `${s.dataset.pid}:${s.dataset.slot}`).join(",");
      cnt();
    };
    const setQ1 = (pid, v) => { if (pid) info[pid].checked = v; };
    const saveDraft = async () => {
      nextDraft = {
        formation: sel.value, revision: Number(pv.dataset.revision), manual: q1Mode.value === "manual",
        players: q1.filter(input => input.checked).map(input => Number(input.value)),
        slots: Object.fromEntries($$("[data-slot]", pv).filter(slot => slot.dataset.pid)
          .map(slot => [slot.dataset.slot, Number(slot.dataset.pid)]))
      };
      if (draftSaving) return;
      draftSaving = true;
      draftFeedback.hidden = false;
      draftFeedback.textContent = "작전판 저장 중…";
      try {
        while (nextDraft) {
          const current = nextDraft;
          nextDraft = null;
          const response = await fetch(pv.dataset.draftUrl, {
            method: "POST", keepalive: true,
            headers: {"Content-Type": "application/json"},
            body: JSON.stringify(current)
          });
          if (!response.ok) throw Error();
        }
        draftFeedback.hidden = true;
      } catch {
        draftFeedback.textContent = "미리보기 저장을 확인하지 못했어요. 다시 옮겨서 저장해 주세요.";
      } finally {
        draftSaving = false;
      }
    };
    const movePreview = (s, t) => {
      const sb = s.matches(".bch");
      if (s.hasAttribute("data-unavailable") || t?.hasAttribute("data-unavailable")) return;
      if (!t) { if (!sb) { q1Mode.value = "manual"; setQ1(s.dataset.pid, false); sync(); saveDraft(); } return; }
      const tb = t.matches(".bch");
      if (sb && tb) return;
      q1Mode.value = "manual";
      if (!sb && !tb) swapEls(s, t);
      else { const [slot, chip] = sb ? [t, s] : [s, t]; setQ1(slot.dataset.pid, false); setQ1(chip.dataset.pid, true); put(slot, chip.dataset.pid); }
      sync();
      saveDraft();
    };
    dnd(pv, movePreview);
    attachPicker(pv, movePreview);
    q1.forEach(x => x.onchange = sync);
    root.addEventListener("note-saved", () => {
      const eligible = q1.filter(input => !$(".nt.late.on", input.closest("li")));
      const partial = q1.length < 15 || eligible.length < 11 || $$(".nsel", root).filter(input => !input.value).length < 11 ? "yes" : "no";
      if (pv.dataset.partial !== partial) build();
      pv.dataset.partial = partial;
      sync();
    });
    if (sel) sel.addEventListener("change", () => { build(); sync(); saveDraft(); });
    if (draft && fm[draft.formation]) {
      sel.value = draft.formation;
      q1.forEach(input => { input.checked = draft.players.includes(Number(input.value)); });
    }
    build();
    if (draft && fm[draft.formation]) $$("[data-slot]", pv).forEach(slot => {
      const pid = draft.slots[slot.dataset.slot];
      if (info[pid]?.checked) put(slot, String(pid));
    });
    sync();
  } else q1.forEach(x => x.onchange = cnt);
  // 기록 폼: 종류별 입력칸
  // 경기 정보 안 라인업: 쿼터 칩 ↔ 좌우 밀기
  $$(".lu").forEach(box => {
    const track = $("[data-lu-track]", box);
    if (!track) return;
    const chips = $$("[data-lu-q]", box);
    const mark = i => chips.forEach((c, k) => { c.classList.toggle("on", k === i); c.setAttribute("aria-selected", String(k === i)); });
    chips.forEach((c, i) => c.onclick = () => { track.scrollTo({left: i * (track.clientWidth + 12), behavior: "smooth"}); mark(i); });
    let t;
    track.addEventListener("scroll", () => { clearTimeout(t); t = setTimeout(() => mark(Math.round(track.scrollLeft / (track.clientWidth + 12))), 60); });
  });
  $$(".gform").forEach(f => {
    const kind = $("input[name=kind]", f);
    const step1 = $(".gs-1", f), step2 = $(".gs-2", f);
    const own = $("[data-gs-own]", f);
    const title = $("[data-gs-title]", f), sub = $("[data-gs-sub]", f);
    const scorer = () => $("input[name=scorer_id]:checked", f);
    const showStep = n => { step1.hidden = n !== 1; step2.hidden = n !== 2; };
    const reset = () => {
      showStep(1);
      $$("input[type=radio]", f).forEach(r => r.checked = false);
      kind.value = "goal"; own.setAttribute("aria-pressed", "false");
      title.textContent = "⚽ 누가 넣었어요?"; sub.textContent = "누르면 바로 도움 고르기로 넘어가요";
    };
    own.onclick = () => {
      const on = kind.value !== "own_goal";
      kind.value = on ? "own_goal" : "goal";
      own.setAttribute("aria-pressed", String(on));
      title.textContent = on ? "누가 자책했어요?" : "⚽ 누가 넣었어요?";
      sub.textContent = on ? "누르면 바로 저장돼요 (상대 +1)" : "누르면 바로 도움 고르기로 넘어가요";
    };
    $$("input[name=scorer_id]", f).forEach(r => r.addEventListener("change", () => {
      if (kind.value === "own_goal") { f.requestSubmit(); return; }
      const name = r.closest("label").textContent.replace(/^\s*(GK|DF|MF|FW)/, "").trim();
      $("[data-gs-chip]", f).textContent = "⚽ " + name + " · " + $("input[name=quarter]", f).value + "Q";
      // 득점자는 자기 골에 도움을 줄 수 없음
      $$("input[name=assist_id]", f).forEach(x => {
        x.closest("label").hidden = r.value !== "guest" && x.value === r.value;
        x.checked = false;
      });
      showStep(2);
    }));
    $("[data-gs-back]", f).onclick = () => { const c = scorer(); if (c) c.checked = false; showStep(1); };
    $$("input[name=assist_id]", f).forEach(r => r.addEventListener("change", () => { if (scorer()) f.requestSubmit(); }));
    f.closest("dialog").addEventListener("close", reset);
  });
  // 기록 직후 되돌리기 안내: 잠깐 보여주고 사라짐
  const undoToast = $("[data-undo-toast]");
  if (undoToast) {
    setTimeout(() => undoToast.classList.add("gone"), 8000);
    history.replaceState(null, "", location.pathname + location.hash);
  }
  // 달력 날짜 → 새 경기 팝업 (날짜 자동 입력)
  const dlg = $("#newm");
  if (dlg) {
    const submitText = $("#new-match-submit").textContent;
    // 시작 안내의 [만들기]: 다음 토요일(이 달에 없으면 오늘)로 열기
    const first = $("[data-first-match]");
    if (first) first.onclick = () => {
      const days = $$(".day.pick").filter(d => !d.hasAttribute("data-past"));
      const day = days.find(d => new Date(d.dataset.d + "T00:00").getDay() === 6) || days[0];
      day ? day.click() : location.assign(first.dataset.firstMatch);
    };
    $$(".day.pick").forEach(b => b.onclick = () => {
      const d = new Date(b.dataset.d + "T00:00");
      $("#nd_date").value = b.dataset.d;
      $("#newd").textContent = `${d.getMonth() + 1}월 ${d.getDate()}일 (${"일월화수목금토"[d.getDay()]}) 경기`;
      const past = b.hasAttribute("data-past");
      $("#new-match-past").hidden = !past;
      $("#new-match-submit").textContent = past ? "등록하고 기록 입력" : submitText;
      $("[data-create-match-status]", dlg).textContent = "";
      dlg.showModal();
    });
    $("[data-close]", dlg).onclick = () => dlg.close();
    dlg.onclick = e => { if (e.target === dlg) dlg.close(); };
  }
  // 구장 검색: 카카오 장소 검색 결과에서 골라 주소·좌표 자동 입력
  $$(".psearch").forEach(w => {
    const inp = $("input[name=place]", w), ul = $(".plist", w), pk = $(".picked", w);
    const hid = n => $(`input[name=${n}]`, w);
    const historySelected = $('input[name="venue_history_selected"]', w.closest("form"));
    let t, last = "";
    const clear = () => {
      ["address", "lat", "lon"].forEach(n => hid(n).value = "");
      if (historySelected) historySelected.value = "";
      pk.hidden = true;
    };
    const star = $(".star", pk), isFav = name => $$(".vchip.fav", w).some(c => c.dataset.name === name);
    const setStar = on => { star.textContent = on ? "★ 즐겨찾기됨" : "☆ 즐겨찾기"; star.classList.toggle("on", on); };
    const choose = (p, fromHistory = false) => {
      clearTimeout(t);
      last = "";
      if (historySelected) historySelected.value = fromHistory ? "1" : "";
      inp.value = p.name; hid("address").value = p.addr; hid("lat").value = p.lat; hid("lon").value = p.lon;
      $("b", pk).textContent = p.name; $("span", pk).textContent = p.addr;
      $("a", pk).hidden = !p.lat;
      $("a", pk).href = `https://map.kakao.com/link/map/${encodeURIComponent(p.name)},${p.lat},${p.lon}`;
      setStar(isFav(p.name)); pk.hidden = false; ul.hidden = true;
      w.dispatchEvent(new Event("venue-selected", {bubbles: true}));
    };
    w.addEventListener("venue-history-choice", event => choose(event.detail, true));
    $$(".vchip", w).forEach(c => c.onclick = () =>
      choose({name: c.dataset.name, addr: c.dataset.addr, lat: c.dataset.lat, lon: c.dataset.lon}));
    if (w.dataset.lname) choose({name: w.dataset.lname, addr: w.dataset.laddr, lat: w.dataset.llat, lon: w.dataset.llon});  // 최근 경기 구장
    star.onclick = async () => {
      const fd = new FormData();
      fd.append("name", inp.value); ["address", "lat", "lon"].forEach(n => fd.append(n, hid(n).value));
      try { setStar((await (await fetch(w.dataset.fav, {method: "POST", body: fd})).json()).fav); } catch {}
    };
    inp.oninput = () => {
      clear(); clearTimeout(t);
      const q = inp.value.trim();
      if (q.length < 2) { ul.hidden = true; return; }
      t = setTimeout(async () => {
        last = q;
        let r = [];
        try { r = await (await fetch(`${w.dataset.url}?q=${encodeURIComponent(q)}`)).json(); } catch {}
        if (q !== last) return;
        ul.innerHTML = r.length ? "" : `<li class="muted small">검색 결과가 없어요. 이름 그대로 저장돼요.</li>`;
        r.forEach(p => {
          const li = document.createElement("li");
          li.innerHTML = "<b></b><span class=\"muted small\"></span>";
          li.firstChild.textContent = p.name; li.lastChild.textContent = p.addr;
          li.onclick = () => choose(p);
          ul.append(li);
        });
        ul.hidden = false;
      }, 300);
    };
  });
  $$("[data-match-settings]").forEach(form => {
    const room = $(".psearch", form), fields = form.elements;
    const field = name => fields.namedItem(name);
    const originalDate = field("date").defaultValue, originalTime = field("time").defaultValue;
    const manual = field("different_venue");
    const sync = () => {
      const selected = field("lat").value && field("lon").value;
      const oldCoordinates = room.dataset.llat && room.dataset.llon;
      const fromHistory = field("venue_history_selected")?.value === "1";
      const venueChanged = (fromHistory && (field("place").value.trim() !== room.dataset.lname.trim()
        || field("address").value.trim() !== room.dataset.laddr.trim())) || selected && (oldCoordinates
        ? Math.abs(Number(field("lat").value) - Number(room.dataset.llat)) >= 0.0001
          || Math.abs(Number(field("lon").value) - Number(room.dataset.llon)) >= 0.0001
        : field("address").value.trim() !== room.dataset.laddr.trim());
      const venuePrompt = !fromHistory && !selected && field("place").value.trim() !== room.dataset.lname.trim();
      $("[data-venue-confirm]", form).hidden = !venuePrompt;
      manual.disabled = !venuePrompt;
      if (!venuePrompt) manual.checked = false;
      const changed = field("date").value !== originalDate || field("time").value !== originalTime || venueChanged || manual.checked;
      $("[data-schedule-warning]", form).hidden = !changed;
      $("[data-match-save]", form).textContent = changed ? "일정 변경 및 투표 초기화" : "저장";
      return changed;
    };
    form.addEventListener("input", sync);
    form.addEventListener("change", sync);
    form.addEventListener("venue-selected", sync);
    form.addEventListener("submit", event => {
      const changed = sync();
      field("reset_votes").value = "";
      if (!changed) return;
      if (!confirm("일정을 변경하고 참석 투표를 다시 받을까요? 기존 응답과 스쿼드 배정이 초기화돼요.")) {
        event.preventDefault();
        return;
      }
      field("reset_votes").value = "1";
    });
    sync();
  });
  // 공통 팝업: data-open → 해당 dialog 열기, ×·바깥 누르면 닫기
  $$("[data-open]").forEach(b => b.onclick = () => $("#" + b.dataset.open).showModal());
  // 쿼터 기록 창은 숨겨진 쿼터 패널 안에 있어도 열리도록 body로 옮긴다
  $$('dialog[id^="record-event-"]').forEach(d => document.body.appendChild(d));
  const liveBar = $("#live-score"), recHero = $(".record-hero");
  if (liveBar && recHero && "IntersectionObserver" in window) {
    new IntersectionObserver(([e]) => liveBar.classList.toggle("show", !e.isIntersecting), { threshold: 0 }).observe(recHero);
  }
  $$("[data-switch-q]").forEach(b => b.onclick = () => {
    const cur = b.closest("dialog"), nxt = $("#record-event-" + b.dataset.switchQ);
    if (!nxt || nxt === cur) return;
    cur.close(); nxt.showModal();
  });
  // 팝업 열린 동안 body 고정 → 뒤 화면·브라우저 바가 안 움직임 (닫으면 원래 스크롤로)
  let lockY = 0;
  const lock = on => {
    const b = document.body;
    if (on && !b.classList.contains("locked")) { lockY = scrollY; b.style.top = -lockY + "px"; b.classList.add("locked"); }
    if (!on && b.classList.contains("locked")) { b.classList.remove("locked"); b.style.top = ""; scrollTo(0, lockY); }
  };
  const sync = () => lock(!!$("dialog[open]"));
  // 폰 뒤로가기: 팝업이 열려 있으면 다른 화면으로 가지 말고 팝업만 닫기
  let skipPop = false;
  const sheetHistory = () => {
    const open = !!$("dialog[open]"), mark = history.state && history.state.sheet;
    if (open && !mark) history.pushState({ sheet: 1 }, "");
    if (!open && mark) setTimeout(() => {
      if (!$("dialog[open]") && history.state && history.state.sheet) { skipPop = true; history.back(); }
    }, 0);
  };
  addEventListener("popstate", () => {
    if (skipPop) { skipPop = false; return; }
    $$("dialog[open]").forEach(d => d.close());
  });
  // 팝업 안에서 저장해 다른 화면으로 갔다가 돌아오면, 빈 팝업 기록은 건너뛰기
  addEventListener("pageshow", () => { if (history.state && history.state.sheet && !$("dialog[open]")) { skipPop = true; history.back(); } });
  $$("dialog").forEach(d => new MutationObserver(() => { sync(); sheetHistory(); }).observe(d, {attributes: true, attributeFilter: ["open"]}));
  $$("dialog.sheet").forEach(d => {
    const x = $("[data-close]", d); if (x) x.onclick = () => d.close();
    d.addEventListener("click", e => { if (e.target === d) d.close(); });
  });
  const opponentCopy = $("#opponent-recruitment [data-recruit-copy]");
  if (opponentCopy) {
    const dialog = opponentCopy.closest("dialog");
    const draft = $("textarea", dialog);
    const status = $("[role=status]", dialog);
    opponentCopy.onclick = async () => {
      try {
        await navigator.clipboard.writeText(draft.value);
        status.textContent = "모집글을 복사했어요. 카페에 붙여 넣어 주세요.";
      } catch {
        draft.focus();
        draft.select();
        status.textContent = "자동 복사가 안 돼요. 선택된 글을 직접 복사해 주세요.";
      }
    };
    draft.addEventListener("input", () => { status.textContent = ""; });
  }

  const recruitment = $("#guest-recruitment");
  if (recruitment) {
    const form = $("form", recruitment);
    const {team, day, date, start, place} = recruitment.dataset;
    const field = name => form.elements.namedItem(name);
    const status = $('[role="status"]', form);
    const CONTACT_KEY = "guestRecruitContact";
    const addMin = (hhmm, mins) => {
      const [h, m] = hhmm.split(":").map(Number);
      const t = (h * 60 + m + mins) % 1440;
      return String(Math.floor(t / 60)).padStart(2, "0") + ":" + String(t % 60).padStart(2, "0");
    };
    $$("[data-end-label]", form).forEach(s => { s.textContent = addMin(start, +s.dataset.endLabel); });
    try { if (!field("contact").value) field("contact").value = localStorage.getItem(CONTACT_KEY) || ""; } catch {}
    const countLabel = $("[data-count-label]", form);
    $$("[data-step]", form).forEach(b => b.addEventListener("click", () => {
      const n = Math.max(0, Math.min(20, (+field("count").value || 0) + +b.dataset.step));
      field("count").value = n || "";
      countLabel.textContent = n ? n + "명" : "선택 안 함";
      preview();
    }));
    const positions = $$('input[name="position"]', form);
    positions.forEach(box => box.addEventListener("change", () => {
      if (box.value === "상관없음" && box.checked) positions.forEach(o => { if (o !== box) o.checked = false; });
      else if (box.checked) positions[0].checked = false;
      if (!positions.some(o => o.checked)) positions[0].checked = true;
    }));
    const endInput = field("end");
    const endTime = () => {
      const pick = form.querySelector('input[name="endPick"]:checked')?.value;
      endInput.hidden = pick !== "custom";
      endInput.required = pick === "custom";
      return pick === "custom" ? endInput.value : addMin(start, +pick);
    };
    const peek = $("[data-note-peek]", form);
    const preview = () => {
      const end = endTime();
      endInput.setCustomValidity(!endInput.hidden && end && end <= start ? "끝나는 시간은 시작 시간보다 늦어야 해요." : "");
      const time = start + (end ? "–" + end : "–[끝나는 시간]");
      const count = field("count").value;
      const pos = positions.filter(o => o.checked).map(o => o.value).join("·");
      const details = [count && "모집 " + count + "명", pos && "포지션 " + pos].filter(Boolean).join(" · ");
      const note = field("note").value.trim();
      const games = form.querySelector('input[name="games"]:checked')?.value || "";
      peek.textContent = note.replace(/\s+/g, " ");
      field("previewTitle").value = day + " " + time + " " + place + " 용병 구함";
      field("previewBody").value = [
        "1. 팀명 : " + team,
        "2. 날짜 및 시간 : " + date + " " + day.slice(day.lastIndexOf("(")) + " " + time,
        "3. 운동장 : " + place,
        "4. 연락처 : " + (field("contact").value.trim() || "[게시용 연락처]"),
        "5. 최소 보장 게임수 : " + games,
        "6. 드리는 말씀 : " + [details, note].filter(Boolean).join("\n")
      ].join("\n\n");
      $("[data-preview-title]", form).textContent = field("previewTitle").value;
      $("[data-preview-body]", form).textContent = field("previewBody").value;
      status.textContent = "";
    };
    form.addEventListener("input", preview);
    form.addEventListener("change", preview);
    field("contact").addEventListener("change", () => { try { localStorage.setItem(CONTACT_KEY, field("contact").value.trim()); } catch {} });
    form.addEventListener("submit", async event => {
      event.preventDefault();
      if (!form.reportValidity()) return;
      const value = event.submitter?.value;
      const text = value === "previewTitle" ? field("previewTitle").value
        : field("previewTitle").value + "\n\n" + field("previewBody").value;
      try {
        await navigator.clipboard.writeText(text);
        status.textContent = value === "previewTitle" ? "제목을 복사했어요." : "제목과 본문을 복사했어요. 카페에 붙여 넣어 주세요.";
      } catch {
        status.textContent = "복사가 막혀 있어요. 미리보기 글을 길게 눌러 직접 복사해 주세요.";
      }
    });
    preview();
  }
  $$("[data-venue-edit]").forEach(form => {
    const {address, location_token: token} = form.elements;
    const check = $("[data-venue-check]", form);
    const map = $("[data-venue-map]", form);
    const confirmation = $("[data-venue-confirm-map]", form);
    const confirmed = $("input", confirmation);
    const status = $("[role=status]", form);
    const save = $('button:not([type])', form);
    let candidate = "";
    const reset = () => {
      candidate = token.value = "";
      confirmed.checked = false;
      map.hidden = confirmation.hidden = save.disabled = true;
      status.textContent = "";
    };
    address.addEventListener("input", reset);
    check.onclick = async () => {
      reset();
      const value = address.value.trim();
      if (!value) {
        status.textContent = "주소를 입력해 주세요.";
        address.focus();
        return;
      }
      check.disabled = true;
      status.textContent = "지도에서 주소를 찾고 있어요.";
      try {
        const response = await fetch(form.dataset.venueEdit, {method: "POST", body: new URLSearchParams({address: value})});
        const result = await response.json();
        if (address.value.trim() !== value) return;
        if (!response.ok) throw new Error(result.error);
        candidate = result.token;
        map.href = result.map_url;
        map.hidden = false;
        status.textContent = "지도에서 위치를 확인해 주세요.";
      } catch (error) {
        if (address.value.trim() === value) status.textContent = error.message || "주소를 확인하지 못했어요.";
      } finally {
        check.disabled = false;
      }
    };
    map.addEventListener("click", () => { confirmation.hidden = false; });
    confirmed.addEventListener("change", () => {
      token.value = confirmed.checked ? candidate : "";
      save.disabled = !token.value;
    });
  });
  $$("[data-venue-history]").forEach(control => {
    const form = control.closest("form");
    const picker = $("dialog", control);
    const search = $('input[type="search"]', picker);
    const options = $$("[data-venue-name]", picker);
    const empty = $("[role=status]", picker);
    const normalize = value => value.normalize("NFKC").trim().toLowerCase();
    const filter = () => {
      const query = normalize(search.value);
      for (const option of options) {
        const {venueName, venueAddress} = option.dataset;
        option.hidden = !normalize(venueName + " " + venueAddress).includes(query);
      }
      empty.hidden = options.some(option => !option.hidden);
    };
    $("[data-open]", control).addEventListener("click", () => {
      search.value = "";
      filter();
      search.focus();
    });
    search.addEventListener("input", filter);
    search.addEventListener("keydown", event => {
      if (event.key === "Enter") event.preventDefault();
      if (event.key === "Escape") {
        event.preventDefault();
        picker.close();
      }
    });
    options.forEach(option => option.addEventListener("click", () => {
      const {venueName: name, venueAddress: addr, venueLat: lat, venueLon: lon} = option.dataset;
      const locationFields = $(".psearch", form);
      if (locationFields) {
        locationFields.dispatchEvent(new CustomEvent("venue-history-choice", {detail: {name, addr, lat, lon}}));
      } else {
        form.elements.namedItem("place").value = name;
        form.elements.namedItem("address").value = addr;
      }
      picker.close();
    }));
  });
  $$("[data-opponent-field]").forEach(field => {
    const picker = $("dialog", field);
    if (!picker) return;
    const input = $('input[name="opponent"]', field);
    const suggestions = $("[data-opponent-suggestions]", field);
    const search = $("[data-opponent-search]", picker);
    const choices = $$("[data-opponent-choice]", picker);
    const empty = $("[data-opponent-empty]", picker);
    const normalize = value => value.normalize("NFKC").trim().toLowerCase();
    const matches = (choice, query) => normalize(choice.textContent).includes(query);
    const choose = choice => {
      input.value = choice.textContent;
      suggestions.hidden = true;
    };
    input.addEventListener("input", () => {
      const query = normalize(input.value);
      suggestions.replaceChildren();
      if (query) {
        for (const choice of choices.filter(option => matches(option, query)).slice(0, 6)) {
          const button = choice.cloneNode(true);
          button.hidden = false;
          button.onclick = () => { choose(choice); input.focus(); };
          suggestions.append(button);
        }
      }
      suggestions.hidden = !suggestions.childElementCount;
    });
    field.addEventListener("focusout", event => {
      if (!field.contains(event.relatedTarget)) suggestions.hidden = true;
    });
    field.addEventListener("keydown", event => {
      if (picker.open || suggestions.hidden) return;
      if (event.key === "Escape") {
        event.preventDefault();
        suggestions.hidden = true;
        input.focus();
      } else if (event.target === input && event.key === "ArrowDown") {
        event.preventDefault();
        suggestions.firstElementChild?.focus();
      }
    });
    const filter = () => {
      const query = normalize(search.value);
      choices.forEach(choice => { choice.hidden = !matches(choice, query) || (!query && "searchOnly" in choice.dataset); });
      empty.hidden = choices.some(choice => !choice.hidden);
    };
    $("[data-open]", field)?.addEventListener("click", () => {
      suggestions.hidden = true;
      search.value = "";
      filter();
      search.focus();
    });
    search.addEventListener("input", filter);
    search.addEventListener("keydown", event => {
      if (event.key === "Enter") event.preventDefault();
      if (event.key === "Escape") {
        event.preventDefault();
        picker.close();
      }
    });
    choices.forEach(choice => choice.addEventListener("click", () => {
      choose(choice);
      picker.close();
    }));
  });
  // 주소 복사
  $$(".copy").forEach(b => b.onclick = async () => {
    try { await navigator.clipboard.writeText(b.dataset.copy); b.textContent = "복사했어요"; }
    catch { b.textContent = b.dataset.copy; }
  });
  // 카카오톡 공유: 투표 링크 / 참석 독려
  const sendKakaoFeed = (data, url, title, description) => {
    const link = {mobileWebUrl: url, webUrl: url};
    return Kakao.Share.sendDefault({objectType: "feed",
      content: {...(title ? {title} : {}), ...(description ? {description} : {}), imageUrl: new URL(data.img, location.origin).href,
        imageWidth: Number(data.width) || 800, imageHeight: Number(data.height) || 400, link},
      buttons: [{title: data.btn || "투표하기", link}]});
  };
  const share = async (b, title, desc) => {
    const url = b.dataset.url ? new URL(b.dataset.url, location.origin).href : location.href.split("#")[0];
    if (window.Kakao && Kakao.isInitialized()) {
      return sendKakaoFeed(b.dataset, url, title, desc);
    } else {
      try { await navigator.clipboard.writeText([title, desc, url].filter(Boolean).join("\n")); b.textContent = "문구를 복사했어요"; }
      catch { b.textContent = url; }
    }
  };
  $$("[data-kakao-share]").forEach(b => { b.onclick = () => share(b, b.dataset.title, b.dataset.desc); });
  $$("[data-copy-link]").forEach(b => { b.onclick = async () => {
    const url = new URL(b.dataset.copyLink, location.origin).href;
    try { await navigator.clipboard.writeText(url); b.textContent = "복사했어요"; }
    catch { getSelection().selectAllChildren(b.previousElementSibling); }
  }; });
  const duesNotice = $("#dues-notice");
  if (duesNotice) duesNotice.onclick = () => {
    share(duesNotice, duesNotice.dataset.title, duesNotice.dataset.desc);
  };
  const createMatch = $("#newm form");
  if (createMatch) {
    createMatch.addEventListener("submit", async event => {
      const past = !$("#new-match-past").hidden;
      if (event.defaultPrevented || past || "noShare" in createMatch.dataset || !window.Kakao || !Kakao.isInitialized()) return;
      event.preventDefault();
      const submit = $("#new-match-submit");
      const status = $("[data-create-match-status]", createMatch);
      if (submit.disabled) return;
      submit.disabled = true;
      status.textContent = "경기를 등록하고 있어요.";
      try {
        const response = await fetch(createMatch.action, {
          method: "POST", headers: {Accept: "application/json"}, body: new FormData(createMatch)
        });
        if (!response.ok || response.redirected) throw new Error();
        const {next_url, share: message} = await response.json();
        if (message && navigator.userActivation?.isActive !== false) {
          try {
            await sendKakaoFeed(message, new URL(message.url, location.origin).href, message.title, message.place);
          } catch {
            // The new match opens at the manual sharing button.
          }
        }
        location.assign(next_url);
      } catch {
        status.textContent = "등록 결과를 확인하지 못했어요. 다시 등록하기 전에 일정을 확인해 주세요.";
        submit.disabled = false;
      }
    });
  }
  const sh = $("#share"), nd = $("#nudge");
  if (sh) sh.onclick = () => share(sh, sh.dataset.title, sh.dataset.place);
  const finishMatch = $("[data-finish-match]");
  if (finishMatch) {
    finishMatch.addEventListener("submit", async event => {
      if (event.defaultPrevented || !window.Kakao || !Kakao.isInitialized()) return;
      event.preventDefault();
      const submit = $("button", finishMatch);
      const status = $('[role="status"]', finishMatch);
      if (submit.disabled) return;
      submit.disabled = true;
      status.textContent = "경기 종료를 저장하고 있어요.";
      try {
        const response = await fetch(finishMatch.action, {
          method: "POST", headers: {Accept: "application/json"}
        });
        if (!response.ok || response.redirected) throw new Error();
        const {next_url, share_vote} = await response.json();
        if (share_vote && navigator.userActivation?.isActive !== false) {
          try {
            await share(finishMatch, finishMatch.dataset.title, finishMatch.dataset.place);
          } catch {
            // The record page still offers the manual share button.
          }
        }
        history.replaceState(history.state, "", next_url);
        location.reload();
      } catch {
        status.textContent = "종료 저장을 확인하지 못했어요. 다시 시도해 주세요.";
        submit.disabled = false;
      }
    });
  }
  const photoButtons = $$("[data-share-photo]");
  photoButtons.forEach(button => {
    const {img, height, url, title, place, btn, sharePhoto} = button.dataset;
    const preview = button.closest(".result-share-preview");
    const status = preview ? $("[data-share-preview-status]", preview) : $("#mvp-share-status");
    const downloads = preview ? $("[data-share-preview-downloads]", preview) : $("#mvp-share-downloads");
    const imageUrl = new URL(img, location.origin).href;
    const loadPhoto = async () => {
      const response = await fetch(imageUrl);
      if (!response.ok) throw new Error("Image unavailable");
      return [new File([await response.blob()], sharePhoto, {type: "image/png"})];
    };
    const canShareFile = navigator.canShare?.({files: [new File([""], sharePhoto, {type: "image/png"})]});
    const photo = navigator.share && canShareFile ? loadPhoto().catch(() => null) : null;
    const shareUrl = new URL(url, location.origin).href;
    const link = {mobileWebUrl: shareUrl, webUrl: shareUrl};

    button.onclick = async () => {
      photoButtons.forEach(control => { control.disabled = true; });
      status.textContent = "";
      downloads.hidden = true;
      try {
        if (photo) status.textContent = "공유 메뉴에서 카카오톡을 선택하세요.";
        const files = await photo;
        if (files && navigator.canShare({files})) {
          try {
            await navigator.share({files});
            return;
          } catch (error) {
            if (error.name === "AbortError") return;
          }
        }
        status.textContent = "";
        if (window.Kakao && Kakao.isInitialized()) {
          await Kakao.Share.sendDefault({
            objectType: "feed",
            content: {title, description: place, imageUrl, imageWidth: 800, imageHeight: Number(height), link},
            buttons: [{title: btn, link}]
          });
          return;
        }
        throw new Error("Kakao share unavailable");
      } catch {
        status.textContent = "공유 메뉴를 열 수 없어요. 이미지를 저장해 카카오톡에서 보낼 수 있어요.";
        $$("a[download]", downloads).forEach(a => { a.hidden = a.download !== sharePhoto; });
        downloads.hidden = false;
      } finally {
        photoButtons.forEach(control => { control.disabled = false; });
        if (downloads.hidden) status.textContent = "";
      }
    };
  });
  const noticeShare = $("#schedule-share");
  if (noticeShare) noticeShare.onclick = () => share(noticeShare, noticeShare.dataset.title, noticeShare.dataset.place);
  if (nd) nd.onclick = () => { const [t, ...r] = nd.dataset.text.split("\n"); share(nd, t, r.join("\n")); };
  const vt = $(".vtabs");
  if (vt) {
    const show = v => {
      $$("button", vt).forEach(b => {
        const selected = b.dataset.v === v;
        b.classList.toggle("on", selected);
        b.setAttribute("aria-pressed", String(selected));
      });
      $$(".vpane").forEach(p => p.hidden = p.dataset.v !== v);
    };
    $$("button", vt).forEach(b => b.onclick = () => show(b.dataset.v));
    if (/^#q[1-4]$/.test(location.hash)) show("board");
  }

  // 회비: 미납/납부/전체 걸러 보기 (기본은 미납만)
  const df = document.querySelector(".dues-filter");
  if (df) {
    const items = df.parentElement.querySelectorAll(".dues-list li");
    const pick = f => {
      df.querySelectorAll("button").forEach(b => b.setAttribute("aria-pressed", String(b.dataset.f === f)));
      items.forEach(li => li.hidden = f !== "all" && (li.dataset.paid === "1") !== (f === "paid"));
    };
    df.hidden = false;
    df.addEventListener("click", e => { const b = e.target.closest("button"); if (b) pick(b.dataset.f); });
    pick([...items].some(li => li.dataset.paid === "0") ? "unpaid" : "all");
  }

  // 팀 테마: 고르는 즉시 내 화면에서 미리 보기 (저장해야 팀 전체에 적용)
  const ts = document.querySelector("form[data-tk]");
  if (ts) {
    const root = document.documentElement;
    const c1 = ts.elements.color1, c2 = ts.elements.color2;
    const paint = () => {
      const k = (ts.querySelector("input[name=skin]:checked") || {}).value || "";
      if (k) root.dataset.skin = k; else delete root.dataset.skin;
      const [base, sub] = kitTheme(c1.value, c2.value);
      root.style.setProperty("--tc1", base);
      root.style.setProperty("--tc2", sub);
      paintShield(root, c1.value, c2.value, k);
    };
    ts.addEventListener("change", paint);
    ts.addEventListener("input", e => { if (e.target.type === "color") paint(); });
    ts.querySelectorAll(".pre").forEach(b => b.addEventListener("click", () => {
      c1.value = b.dataset.c1; c2.value = b.dataset.c2; paint(); count();
    }));
    // 탭
    ts.querySelectorAll("[data-tk-tab]").forEach(t => t.addEventListener("click", () => {
      ts.querySelectorAll("[data-tk-tab]").forEach(x => x.setAttribute("aria-selected", x === t));
      ts.querySelectorAll("[data-tk-pane]").forEach(p => { p.hidden = p.dataset.tkPane !== t.dataset.tkTab; });
    }));
    // 미리보기 엠블럼 + 바뀐 개수
    const em = ts.querySelector("[data-tk-em]"), file = ts.querySelector("[data-tk-file]");
    const crest = ts.querySelector("[data-tk-crest]"), crestImg = ts.querySelector("[data-tk-crest-img]");
    const crest0 = crestImg.innerHTML, crestOn0 = !crest.disabled;
    const val = n => (ts.querySelector(`input[name=${n}]:checked`) || {}).value || "";
    const start = {skin: val("skin"), mascot: val("mascot"), ecolor: val("ecolor"), c: c1.value + c2.value};
    const save = ts.querySelector("[data-tk-save]"), undo = ts.querySelector("[data-tk-undo]");
    const showEm = () => {
      const pick = ts.querySelector("input[name=mascot]:checked")?.closest(".mpick");
      if (!pick) return;
      const ec = val("ecolor"), part = pick.classList.contains("tk-up") ? ".tk-up-img" : ec === "classic" ? ".em-c" : ec === "purple" ? ".em-p" : ".em-t";
      const img = pick.querySelector("svg.lt") || pick.querySelector(part + " img, " + part + " svg");
      if (img) em.replaceChildren(img.cloneNode(true));
    };
    const count = () => {
      let n = 0;
      if (val("skin") !== start.skin) n++;
      if (val("mascot") !== start.mascot || (file.files.length && val("mascot") === "crest")) n++;
      else if (val("mascot") !== "crest" && val("ecolor") !== start.ecolor) n++;
      if (val("skin") === "c" && c1.value + c2.value !== start.c) n++;
      save.disabled = !n; undo.disabled = !n;
      save.textContent = n ? `저장 · ${n}개 바뀜` : "바뀐 내용 없음";
      showEm();
    };
    ts.addEventListener("change", count);
    ts.addEventListener("input", e => { if (e.target.type === "color") count(); });
    crest.closest("label").addEventListener("click", e => {
      if (crest.disabled || crest.checked) { e.preventDefault(); file.click(); }
    });
    file.addEventListener("change", () => {
      const f = file.files[0];
      if (!f) return;
      const img = new Image(); img.className = "emblem"; img.alt = ""; img.src = URL.createObjectURL(f);
      crestImg.replaceChildren(img);
      crest.disabled = false; crest.checked = true;
      count();
    });
    ts.addEventListener("reset", () => setTimeout(() => {
      file.value = ""; crestImg.innerHTML = crest0; crest.disabled = !crestOn0;
      paint(); count();
    }));
    ts.addEventListener("submit", () => { save.textContent = "저장 중…"; });
    count();
  }

  // 저장(POST) 후 같은 화면으로 돌아오면 보던 위치 그대로 (맨 위로 튀지 않게)
  const SK = "scroll:" + location.pathname;
  try {
    const v = JSON.parse(sessionStorage.getItem(SK) || "null");
    sessionStorage.removeItem(SK);
    if (v && Date.now() - v.t < 15000) requestAnimationFrame(() => scrollTo(0, v.y));
  } catch {}
  document.addEventListener("submit", e => {
    if ((e.target.method || "").toLowerCase() !== "post") return;
    try { sessionStorage.setItem(SK, JSON.stringify({y: document.body.classList.contains("locked") ? lockY : scrollY, t: Date.now()})); } catch {}
  });
}
{
  // 기록 메뉴 칩: 지금 칩이 보이게 맞추고, 옆에 더 있으면 끝을 흐리게
  const chips = document.querySelector(".record-chips");
  if (chips) {
    const mark = () => {
      chips.classList.toggle("more-left", chips.scrollLeft > 2);
      chips.classList.toggle("more-right", chips.scrollLeft + chips.clientWidth < chips.scrollWidth - 2);
    };
    const on = chips.querySelector("[aria-current]");
    if (on) chips.scrollLeft += on.getBoundingClientRect().left - chips.getBoundingClientRect().left - (chips.clientWidth - on.offsetWidth) / 2;
    mark();
    chips.addEventListener("scroll", mark, { passive: true });
    addEventListener("resize", mark);
  }
}
{
  // 경기 종료 직후: 경기 결과 공유 미리보기를 바로 띄움
  const resultShare = document.getElementById("result-share-preview");
  if (location.hash === "#result-share" && resultShare?.showModal) {
    history.replaceState(history.state, "", location.pathname + location.search + "#mvp");
    resultShare.showModal();
  }
}
{
  // 경기장·상대팀 전적: 입력하는 대로 바로 거르기 (엔터는 서버 검색)
  document.querySelectorAll("[data-live-filter]").forEach(inp => {
    const cards = [...document.querySelectorAll("a.card.lineup-link")];
    inp.addEventListener("input", () => {
      const q = inp.value.trim().toLowerCase();
      cards.forEach(c => { c.hidden = !!q && !c.textContent.toLowerCase().includes(q); });
    });
  });
}
{
  // 팀원 화면 실시간 점수: 화면이 켜져 있을 때만 서버에 물어보고, 바뀐 점수·기록만 갈아 끼움
  const nav = document.querySelector("[data-live-url]");
  if (nav) {
    const $ = s => document.querySelector(s), page = nav.dataset.livePage;
    let state = JSON.parse(nav.dataset.liveState), checkedAt = new Date(), fails = 0, timer, toastTimer, busy = false;
    const note = $("[data-live-note] span"), noteText = () => `${state.quarter}쿼터 · 점수가 자동으로 바뀌어요`;

    const region = document.createElement("div"), toast = document.createElement("button");
    region.setAttribute("role", "status");
    toast.type = "button"; toast.className = "live-toast gone"; toast.hidden = true;
    region.append(toast); document.body.append(region);
    toast.addEventListener("click", () => {
      toast.classList.add("gone");
      if (page === "info") location.href = nav.querySelector("a:last-of-type").href;
    });
    const make = (tag, text) => Object.assign(document.createElement(tag), {textContent: text});
    const showToast = (icon, title, sub, score) => {
      const words = make("span", ""); words.append(make("b", title)); if (sub) words.append(make("small", sub));
      const mark = make("i", icon); mark.setAttribute("aria-hidden", "true");
      toast.replaceChildren(mark, words, make("strong", score));
      toast.hidden = false; void toast.offsetWidth; toast.classList.remove("gone");
      clearTimeout(toastTimer); toastTimer = setTimeout(() => toast.classList.add("gone"), 5000);
    };
    const setStale = stale => {
      document.body.classList.toggle("is-stale", stale);
      if (note) note.textContent = stale
        ? `신호가 약해요 · ${checkedAt.getHours()}:${String(checkedAt.getMinutes()).padStart(2, "0")} 점수예요` : noteText();
    };
    // 경기 시작·종료·취소처럼 화면 구성이 달라질 때는 새로 불러옴 (열린 창이 있으면 닫힌 뒤)
    const reload = () => { if (document.querySelector("dialog[open]")) schedule(5); else location.reload(); };
    const apply = next => {
      if (!state.quarter || !next.quarter) return reload();
      const score = next.score.join(":"), before = state;
      const added = next.goals.filter(goal => !before.ids.includes(goal.id));
      const removed = before.ids.some(id => !next.ids.includes(id));
      state = next;
      const seg = $("[data-live-seg]"); if (seg) seg.textContent = score;
      if (page === "record") {
        document.querySelectorAll(".hero-score strong").forEach((el, i) => {
          el.textContent = next.score[i];
          if (next.score[i] > before.score[i]) { el.classList.remove("bump"); void el.offsetWidth; el.classList.add("bump"); }
        });
        const timeline = $("[data-live-timeline]"), summary = $("[data-live-summary]");
        if (timeline) {
          timeline.innerHTML = next.timeline;
          added.forEach(goal => timeline.querySelector(`[data-goal="${goal.id}"]`)?.classList.add("is-new"));
        }
        if (summary) summary.innerHTML = next.summary;
      }
      const latest = added.sort((a, b) => a.id - b.id).at(-1);
      if (latest) showToast(latest.icon, latest.title, latest.sub, score);
      else if (removed) showToast("✎", "기록이 수정됐어요", "", score);
    };
    const schedule = seconds => { clearTimeout(timer); if (!document.hidden) timer = setTimeout(check, seconds * 1000); };
    async function check() {
      if (busy) return;
      busy = true;
      let wait = 10;
      try {
        const response = await fetch(`${nav.dataset.liveUrl}?v=${state.v}`, {cache: "no-store", signal: AbortSignal.timeout?.(8000)});
        if (response.status === 401 || response.redirected) { location.reload(); return; }
        if (response.status === 403 || response.status === 404) return;
        if (!response.ok) throw new Error(response.status);
        const next = await response.json();
        checkedAt = new Date(); fails = 0; wait = next.wait || 10;
        schedule(wait);
        if (next.v !== state.v) apply(next);
        setStale(false);
      } catch {
        fails += 1;
        if (fails > 1 || !navigator.onLine) setStale(true);
        schedule(wait);
      } finally { busy = false; }
    }
    document.addEventListener("visibilitychange", () => { if (document.hidden) clearTimeout(timer); else check(); });
    addEventListener("online", check);
    addEventListener("offline", () => setStale(true));
    schedule(state.wait);
  }
}
{
  // 팀 만들기: 이름과 유니폼 색을 고르는 즉시 미리보기
  const form = document.getElementById("team-new");
  if (form) {
    const kits = [...form.querySelectorAll("[data-kit]")], name = form.elements.name;
    const paint = () => {
      kits.forEach(k => {
        const color = k.querySelector("input[type=color]").value;
        let label = "직접 고른 색", own = true;
        k.querySelectorAll("[data-c]").forEach(b => {
          const on = b.dataset.c === color;
          b.setAttribute("aria-pressed", on);
          if (on) { label = b.getAttribute("aria-label"); own = false; }
        });
        const box = k.querySelector(".kit-own");
        box.classList.toggle("on", own);
        own ? box.style.setProperty("--k", color) : box.style.removeProperty("--k");
        k.querySelector("[data-kn]").textContent = label;
      });
      paintShield(form, form.elements.color1.value, form.elements.color2.value, "c");
    };
    kits.forEach(k => {
      const input = k.querySelector("input[type=color]");
      input.addEventListener("input", paint);
      k.querySelectorAll("[data-c]").forEach(b => b.addEventListener("click", () => { input.value = b.dataset.c; paint(); }));
    });
    name.addEventListener("input", () => {
      const text = name.value.trim() || "우리 팀";
      form.querySelector("[data-tn]").textContent = text;
      form.querySelector("svg.lt text").textContent = [...text][0].toUpperCase();
    });
    form.addEventListener("submit", () => { form.querySelector(".cta .btn").disabled = true; });
    addEventListener("pageshow", () => { form.querySelector(".cta .btn").disabled = false; });
    paint();
  }
  // 승인 대기: 미리 투표하고, 승인되면 저절로 다음 화면으로
  const wait = document.querySelector("[data-wait]");
  if (wait) {
    const check = async () => {
      if (document.hidden) return;
      try {
        const r = await fetch(wait.dataset.wait, {cache: "no-store"});
        if (r.ok && !(await r.json()).pending) location.assign("/");
      } catch { /* 신호가 약하면 다음 차례에 다시 확인 */ }
    };
    setInterval(check, 15000);
    document.addEventListener("visibilitychange", check);
    const pv = wait.querySelector("[data-pv]");
    if (pv) pv.addEventListener("submit", async e => {
      e.preventDefault();
      const picked = e.submitter, status = pv.querySelector("[data-pv-s]"), body = new FormData(pv);
      body.set("vote", picked.value);
      try {
        const r = await fetch(pv.action, {method: "POST", headers: {Accept: "application/json"}, body});
        if (r.status === 409) return location.assign("/");
        if (!r.ok) throw new Error();
        pv.querySelectorAll("button").forEach(b => b.setAttribute("aria-pressed", b === picked));
        status.textContent = `${picked.value === "attend" ? "참석" : "불참"}으로 저장했어요. 승인되면 자동으로 들어가요.`;
      } catch { status.textContent = "저장하지 못했어요. 다시 눌러 주세요."; }
    });
  }
}
