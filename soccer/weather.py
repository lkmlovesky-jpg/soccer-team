"""주소 → 좌표(카카오 로컬 API), 좌표 → 날씨(Open-Meteo, 키 불필요). 실패하면 None."""
import time
from datetime import datetime, timedelta
import requests
from flask import current_app as app

_cache = {}
CODES = [(0, "맑음", "sun"), (2, "구름 조금", "cloud-sun"), (3, "흐림", "cloud"), (48, "안개", "cloud"),
         (67, "비", "rain"), (77, "눈", "snow"), (82, "소나기", "rain"), (86, "눈", "snow"), (99, "뇌우", "rain")]


def search_places(q):
    """카카오 장소(키워드) 검색 → [{name, addr, lat, lon}] 최대 7개."""
    key = app.config.get("KAKAO_REST_API_KEY")
    if not key or not q:
        return []
    try:
        d = requests.get("https://dapi.kakao.com/v2/local/search/keyword.json",
                         params={"query": q, "size": 7}, headers={"Authorization": f"KakaoAK {key}"},
                         timeout=4).json().get("documents") or []
    except Exception:
        return []
    return [{"name": x["place_name"], "addr": x.get("road_address_name") or x.get("address_name", ""),
             "lat": float(x["y"]), "lon": float(x["x"])} for x in d]


def geocode(query):
    key = app.config.get("KAKAO_REST_API_KEY")
    if not key or not query:
        return None
    h = {"Authorization": f"KakaoAK {key}"}
    for path in ("address", "keyword"):
        try:
            r = requests.get(f"https://dapi.kakao.com/v2/local/search/{path}.json",
                             params={"query": query, "size": 1}, headers=h, timeout=4).json()
            d = r.get("documents") or []
            if d:
                return float(d[0]["y"]), float(d[0]["x"])
        except Exception:
            pass
    return None


LAST_ERR = ""  # 마지막 실패 이유 (운영자 화면에 표시)
UA = {"User-Agent": "fc-team-app/1.0 (football team scheduler)"}
MET = [("thunder", "뇌우", "rain"), ("snow", "눈", "snow"), ("sleet", "진눈깨비", "rain"), ("rain", "비", "rain"),
       ("fog", "안개", "cloud"), ("partlycloudy", "구름 조금", "cloud-sun"), ("cloudy", "흐림", "cloud"),
       ("fair", "구름 조금", "cloud-sun"), ("clearsky", "맑음", "sun")]  # 앞에서부터 먼저 맞는 것


def _tip(w):
    return ("비 예보가 있어요. 여벌 옷을 챙겨주세요." if w.get("wet") else
            "아침 기온이 낮아요. 보온에 신경써주세요." if w["tmin"] <= 5 else
            "더운 날이에요. 물을 충분히 챙겨주세요." if w["tmax"] >= 30 else "")


def _open_meteo(lat, lon, day, hour, proxy=False):
    params = {"latitude": lat, "longitude": lon, "timezone": "Asia/Seoul",
              "daily": "weather_code,temperature_2m_max,temperature_2m_min,precipitation_probability_max",
              "hourly": "temperature_2m,weather_code", "start_date": str(day), "end_date": str(day)}
    url = "https://api.open-meteo.com/v1/forecast"
    if proxy:  # Cloudflare Worker 경유 (Render 공유 IP 한도 회피)
        url = app.config.get("WEATHER_PROXY")
        if not url:
            raise RuntimeError("")
        params["t"] = app.config.get("WEATHER_PROXY_TOKEN", "")
    r = requests.get(url, timeout=8, headers=UA, params=params)
    j = r.json()
    if r.status_code != 200 or "daily" not in j:
        raise RuntimeError(f"{'Worker' if proxy else 'Open-Meteo'} {r.status_code} {str(j.get('reason', ''))[:60]}")
    hr, d = j.get("hourly") or {}, j["daily"]
    text, icon = next(((t, i) for c, t, i in CODES if d["weather_code"][0] <= c), ("흐림", "cloud"))
    rain = d["precipitation_probability_max"][0] or 0
    w = {"text": text, "icon": icon, "tmin": round(d["temperature_2m_min"][0]),
         "tmax": round(d["temperature_2m_max"][0]), "rain": rain, "rain_txt": f"비 {rain}%", "wet": rain >= 60}
    try:  # 경기 시각 날씨·기온 (없으면 하루 예보만)
        if hour is not None and hr["temperature_2m"][hour] is not None:
            w["tnow"] = round(hr["temperature_2m"][hour])
            w["text"], w["icon"] = next(((t, i) for c, t, i in CODES if hr["weather_code"][hour] <= c), (text, icon))
    except Exception:
        pass
    return w


def _met_no(lat, lon, day, hour):
    """백업: 노르웨이 기상청(met.no), 키 불필요, 약 9일 예보."""
    r = requests.get("https://api.met.no/weatherapi/locationforecast/2.0/compact", timeout=8, headers=UA,
                     params={"lat": round(lat, 4), "lon": round(lon, 4)})
    if r.status_code != 200:
        raise RuntimeError(f"met.no {r.status_code}")
    rows = []
    for x in r.json()["properties"]["timeseries"]:
        t = datetime.fromisoformat(x["time"].replace("Z", "+00:00")) + timedelta(hours=9)  # KST
        if t.date() == day:
            nx = x["data"].get("next_1_hours") or x["data"].get("next_6_hours") or {}
            rows.append((t.hour, x["data"]["instant"]["details"]["air_temperature"],
                         (nx.get("summary") or {}).get("symbol_code", ""), (nx.get("details") or {}).get("precipitation_amount", 0)))
    if not rows:
        raise RuntimeError("met.no 예보 범위 밖")
    near = min(rows, key=lambda x: abs(x[0] - (hour if hour is not None else 12)))
    text, icon = next(((t, i) for k, t, i in MET if k in near[2]), ("흐림", "cloud"))
    mm = round(sum(x[3] or 0 for x in rows if 6 <= x[0] <= 22), 1)
    w = {"text": text, "icon": icon, "tmin": round(min(x[1] for x in rows)), "tmax": round(max(x[1] for x in rows)),
         "rain": None, "rain_txt": f"강수 {mm}mm" if mm else "비 소식 없음", "wet": mm >= 1}
    if hour is not None:
        w["tnow"] = round(near[1])
    return w


def forecast(lat, lon, day):
    """day(date 또는 datetime) 하루 예보. datetime이면 그 시각 기온(tnow)도.
    Worker 경유 Open-Meteo → 직접 Open-Meteo(16일) → met.no(약 9일) 순서로 시도."""
    global LAST_ERR
    if lat is None:
        return None
    hour = getattr(day, "hour", None)
    day = day.date() if hour is not None else day
    k = (round(lat, 3), round(lon, 3), str(day), hour)
    if k in _cache and time.time() - _cache[k][0] < (3600 if _cache[k][1] else 300):  # 실패는 5분만 기억
        return _cache[k][1]
    w, errs = None, []
    for f in (lambda *a: _open_meteo(*a, proxy=True), _open_meteo, _met_no):
        try:
            w = f(lat, lon, day, hour)
            w["tip"] = _tip(w)
            break
        except Exception as e:
            if str(e):
                errs.append(str(e)[:80])
    LAST_ERR = "" if w else " / ".join(errs)
    if not w:
        app.logger.warning("weather forecast failed: %s", LAST_ERR)
    _cache[k] = (time.time(), w)
    return w
