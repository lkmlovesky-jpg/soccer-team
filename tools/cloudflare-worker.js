// Cloudflare Worker: 1) 한국 시간 5시~22시에 10분마다 Render 서버 깨우기  2) 날씨(Open-Meteo) 대신 받아오기
// 크론(UTC): "*/10 20-23,0-12 * * *" 와 "0 13 * * *"  (= 한국 05:00 ~ 22:00)
// 변수: APP_URL (예: https://soccer-team-didf.onrender.com), TOKEN (앱의 WEATHER_PROXY_TOKEN과 같은 임의 문자열)
const KEYS = ["latitude", "longitude", "timezone", "daily", "hourly", "start_date", "end_date"];

export default {
  async scheduled(event, env, ctx) {
    ctx.waitUntil(fetch(env.APP_URL + "/health"));
  },
  async fetch(req, env) {
    const u = new URL(req.url);
    if (u.pathname !== "/weather") return new Response("ok");
    if (!env.TOKEN || u.searchParams.get("t") !== env.TOKEN) return new Response("forbidden", { status: 403 });
    const q = new URL("https://api.open-meteo.com/v1/forecast");
    for (const k of KEYS) { const v = u.searchParams.get(k); if (v) q.searchParams.set(k, v); }
    const r = await fetch(q, { cf: { cacheTtl: 1800, cacheEverything: true } });  // 30분 캐시
    return new Response(r.body, { status: r.status, headers: { "content-type": "application/json" } });
  },
};
