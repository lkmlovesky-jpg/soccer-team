{
  // 득점/도움 +/− 스텝퍼
  document.querySelectorAll(".step button").forEach(b => b.onclick = () => {
    const i = b.parentNode.querySelector("input");
    i.value = Math.max(0, (+i.value || 0) + +b.dataset.d);
  });
  // 쿼터 탭
  document.querySelectorAll(".qtabs button").forEach(b => b.onclick = () => {
    document.querySelectorAll(".qtabs button").forEach(x => x.classList.toggle("on", x === b));
    document.querySelectorAll(".qpanel").forEach(p => p.hidden = p.id !== "q" + b.dataset.q);
  });
  // 1쿼터 체크 인원 표시
  const q1 = document.querySelectorAll(".q1"), n = document.getElementById("q1n");
  const cnt = () => { if (n) n.textContent = [...q1].filter(x => x.checked).length; };
  q1.forEach(x => x.onchange = cnt); cnt();
  // 카카오톡 공유 (JS 키 없으면 링크 복사)
  const s = document.getElementById("share");
  if (s) s.onclick = async () => {
    const url = location.href;
    if (window.Kakao && Kakao.isInitialized()) {
      Kakao.Share.sendDefault({objectType: "text", text: `${s.dataset.title}\n${s.dataset.place}`,
        link: {mobileWebUrl: url, webUrl: url}, buttonTitle: "투표하기"});
    } else {
      try { await navigator.clipboard.writeText(url); s.textContent = "링크를 복사했어요"; }
      catch { s.textContent = url; }
    }
  };
}
