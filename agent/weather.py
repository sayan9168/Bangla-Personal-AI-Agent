"""Weather from Open-Meteo (free, no key)."""
from typing import Any, Dict

import httpx

_CODES = {
    0: ("পরিষ্কার আকাশ", "clear sky"), 1: ("প্রায় পরিষ্কার", "mostly clear"),
    2: ("আংশিক মেঘলা", "partly cloudy"), 3: ("মেঘলা", "overcast"),
    45: ("কুয়াশা", "fog"), 48: ("ঘন কুয়াশা", "freezing fog"),
    51: ("হালকা গুঁড়ি গুঁড়ি বৃষ্টি", "light drizzle"), 53: ("গুঁড়ি গুঁড়ি বৃষ্টি", "drizzle"),
    55: ("ঘন গুঁড়ি গুঁড়ি বৃষ্টি", "dense drizzle"),
    61: ("হালকা বৃষ্টি", "light rain"), 63: ("বৃষ্টি", "rain"), 65: ("ভারী বৃষ্টি", "heavy rain"),
    71: ("হালকা তুষারপাত", "light snow"), 73: ("তুষারপাত", "snow"), 75: ("ভারী তুষারপাত", "heavy snow"),
    80: ("হালকা পশলা বৃষ্টি", "light showers"), 81: ("পশলা বৃষ্টি", "showers"),
    82: ("প্রবল পশলা বৃষ্টি", "violent showers"),
    95: ("বজ্রবৃষ্টি", "thunderstorm"), 96: ("শিলাসহ বজ্রবৃষ্টি", "thunderstorm with hail"),
    99: ("শিলাসহ প্রবল বজ্রবৃষ্টি", "severe thunderstorm with hail"),
}


def describe(code: Any, bn: bool) -> str:
    names = _CODES.get(code)
    return names[0 if bn else 1] if names else ("অজানা" if bn else "unknown")


def _get(url: str, params: Dict[str, Any]) -> Dict[str, Any]:
    r = httpx.get(url, params=params, timeout=15.0)
    r.raise_for_status()
    return r.json()


def forecast(city: str, days: int = 3) -> Dict[str, Any]:
    places = _get(
        "https://geocoding-api.open-meteo.com/v1/search",
        {"name": city, "count": 1, "language": "en"},
    ).get("results")
    if not places:
        raise ValueError(f"cannot find the place {city!r}, use its English name")
    place = places[0]
    data = _get(
        "https://api.open-meteo.com/v1/forecast",
        {
            "latitude": place["latitude"],
            "longitude": place["longitude"],
            "current": "temperature_2m,apparent_temperature,relative_humidity_2m,"
            "weather_code,wind_speed_10m",
            "daily": "weather_code,temperature_2m_max,temperature_2m_min,"
            "precipitation_probability_max",
            "timezone": "auto",
            "forecast_days": max(1, min(days, 7)),
        },
    )
    return {
        "place": ", ".join(p for p in (place["name"], place.get("country")) if p),
        "current": data["current"],
        "daily": data["daily"],
    }


def as_text(data: Dict[str, Any], bn: bool) -> str:
    now, daily = data["current"], data["daily"]
    lines = [
        f"{data['place']}: {now['temperature_2m']}°C "
        f"({'অনুভূত' if bn else 'feels like'} {now['apparent_temperature']}°C), "
        f"{describe(now['weather_code'], bn)}, {'আর্দ্রতা' if bn else 'humidity'} "
        f"{now['relative_humidity_2m']}%, {'বাতাস' if bn else 'wind'} {now['wind_speed_10m']} km/h"
    ]
    for day, code, low, high, rain in zip(
        daily["time"], daily["weather_code"], daily["temperature_2m_min"],
        daily["temperature_2m_max"], daily["precipitation_probability_max"],
    ):
        line = f"{day}: {low}–{high}°C, {describe(code, bn)}"
        if rain is not None:
            line += f", {'বৃষ্টির সম্ভাবনা' if bn else 'rain'} {rain}%"
        lines.append(line)
    lines.append("Weather data by Open-Meteo.com (https://open-meteo.com/)")  # licence condition
    return "\n".join(lines)
