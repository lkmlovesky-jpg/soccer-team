"""주소 → 좌표(카카오 로컬 API), 좌표 → 날씨(Open-Meteo, 키 불필요). 실패하면 None."""
import time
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


def forecast(lat, lon, day):
    """day(date 또는 datetime) 하루 예보. datetime이면 그 시각 기온(tnow)도. 16일 이내만 가능."""
    if lat is None:
        return None
    hour = getattr(day, "hour", None)
    day = day.date() if hour is not None else day
    k = (round(lat, 3), round(lon, 3), str(day), hour)
    if k in _cache and time.time() - _cache[k][0] < (3600 if _cache[k][1] else 300):  # 실패는 5분만 기억
        return _cache[k][1]
    try:
        r = requests.get("https://api.open-meteo.com/v1/forecast", timeout=8, params={
            "latitude": lat, "longitude": lon, "timezone": "Asia/Seoul",
            "daily": "weather_code,temperature_2m_max,temperature_2m_min,precipitation_probability_max",
            "hourly": "temperature_2m,weather_code",
            "start_date": str(day), "end_date": str(day)}).json()
        hr, r = r.get("hourly") or {}, r["daily"]
        code = r["weather_code"][0]
        text, icon = next(((t, i) for c, t, i in CODES if code <= c), ("흐림", "cloud"))
        w = {"text": text, "icon": icon, "tmin": round(r["temperature_2m_min"][0]),
             "tmax": round(r["temperature_2m_max"][0]), "rain": r["precipitation_probability_max"][0] or 0}
        try:  # 경기 시각 날씨·기온 (없으면 하루 예보만)
            if hour is not None and hr["temperature_2m"][hour] is not None:
                w["tnow"] = round(hr["temperature_2m"][hour])
                w["text"], w["icon"] = next(((t, i) for c, t, i in CODES if hr["weather_code"][hour] <= c), (text, icon))
        except Exception:
            pass
        w["tip"] = ("비 예보가 있어요. 여벌 옷을 챙겨주세요." if w["rain"] >= 60 else
                    "아침 기온이 낮아요. 보온에 신경써주세요." if w["tmin"] <= 5 else
                    "더운 날이에요. 물을 충분히 챙겨주세요." if w["tmax"] >= 30 else "")
    except Exception as e:
        app.logger.warning("weather forecast failed: %r", e)
        w = None
    _cache[k] = (time.time(), w)
    return w
