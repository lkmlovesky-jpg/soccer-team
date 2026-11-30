{
  const $ = (s, r = document) => r.querySelector(s), $$ = (s, r = document) => [...r.querySelectorAll(s)];
  const store = {get: k => { try { return JSON.parse(localStorage.getItem(k)); } catch { return null; } },
                 set: (k, v) => { try { localStorage.setItem(k, JSON.stringify(v)); } catch {} }};
  // 쿼터 탭 (data-g 그룹별)
  let curQ = 1;
  const pick = (g, q) => {
    $$(`.qtabs[data-g="${g}"] button`).forEach(x => x.classList.toggle("on", x.dataset.q == q));
    $$(`.qpanel[data-g="${g}"]`).forEach(p => p.hidden = p.id !== (g === "q" ? "q" : "rq") + q);
    if (g === "r" && q !== "all") { curQ = +q; const t = $("#tq"); if (t) t.textContent = q; }
  };
  $$(".qtabs button").forEach(b => b.onclick = () => pick(b.closest(".qtabs").dataset.g, b.dataset.q));
  const h = location.hash.match(/^#(r?q)([1-4]|all)$/);
  if (h) pick(h[1] === "q" ? "q" : "r", h[2]);
  // 1쿼터 체크 인원 표시
  const q1 = $$(".q1"), n = $("#q1n");
  const cnt = () => { if (n) n.textContent = q1.filter(x => x.checked).length; };
  q1.forEach(x => x.onchange = cnt); cnt();
  // 경기 타이머 (기기에 저장, 새로고침해도 유지)
  const T = $("#timer");
  let elapsed = () => 0;
  if (T) {
    const key = T.dataset.key, clock = $("#clock"), go = $("#tgo");
    let s = store.get(key) || {start: null, acc: 0};
    elapsed = () => s.acc + (s.start ? (Date.now() - s.start) / 1000 : 0);
    const draw = () => {
      const e = Math.floor(elapsed());
      clock.textContent = `${String(Math.floor(e / 60)).padStart(2, "0")}:${String(e % 60).padStart(2, "0")}`;
      go.textContent = s.start ? "일시정지" : (s.acc ? "계속" : "시작");
    };
    go.onclick = () => { s = s.start ? {start: null, acc: elapsed()} : {start: Date.now(), acc: s.acc}; store.set(key, s); draw(); };
    $("#treset").onclick = () => { s = {start: null, acc: 0}; store.set(key, s); draw(); };
    draw(); setInterval(draw, 1000);
  }
  // 기록 폼: 종류별 입력칸, 분 자동 입력
  $$(".gform").forEach(f => {
    const sync = () => {
      const k = $("input[name=kind]:checked", f).value;
      $(".f-assist", f).hidden = k !== "goal";
      $(".f-scorer", f).hidden = k === "conceded";
    };
    $$("input[name=kind]", f).forEach(r => r.onchange = sync); sync();
    f.addEventListener("submit", () => {
      const mi = $(".minute", f);
      if (!mi.value && elapsed() > 0 && +f.quarter.value === curQ) mi.value = Math.floor(elapsed() / 60) + 1;
    });
  });
  // 달력 날짜 → 새 경기 팝업 (날짜 자동 입력)
  const dlg = $("#newm");
  if (dlg) {
    $$(".day.pick").forEach(b => b.onclick = () => {
      const d = new Date(b.dataset.d + "T00:00");
      $("#nd_date").value = b.dataset.d;
      $("#newd").textContent = `${d.getMonth() + 1}월 ${d.getDate()}일 (${"일월화수목금토"[d.getDay()]}) 경기`;
      dlg.showModal();
    });
    $("[data-close]", dlg).onclick = () => dlg.close();
    dlg.onclick = e => { if (e.target === dlg) dlg.close(); };
  }
  // 주소 복사
  $$(".copy").forEach(b => b.onclick = async () => {
    try { await navigator.clipboard.writeText(b.dataset.copy); b.textContent = "복사했어요"; }
    catch { b.textContent = b.dataset.copy; }
  });
  // 카카오톡 공유: 투표 링크 / 참석 독려
  const share = async (b, text) => {
    const url = location.href.split("#")[0];
    if (window.Kakao && Kakao.isInitialized()) {
      Kakao.Share.sendDefault({objectType: "text", text, link: {mobileWebUrl: url, webUrl: url}, buttonTitle: "투표하기"});
    } else {
      try { await navigator.clipboard.writeText(`${text}\n${url}`); b.textContent = "문구를 복사했어요"; }
      catch { b.textContent = url; }
    }
  };
  const sh = $("#share"), nd = $("#nudge");
  if (sh) sh.onclick = () => share(sh, `${sh.dataset.title}\n${sh.dataset.place}`);
  if (nd) nd.onclick = () => share(nd, nd.dataset.text);
}
