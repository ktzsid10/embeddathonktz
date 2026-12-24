import httpx

OPEN_METEO = "https://api.open-meteo.com/v1/forecast"

async def check_spray_weather(lat: float, lon: float) -> dict:
    params = {
        "latitude": lat,
        "longitude": lon,
        "hourly": "precipitation_probability,precipitation,wind_speed_10m",
        "forecast_hours": 12,
        "timezone": "Asia/Kolkata",
    }
    try:
        async with httpx.AsyncClient(timeout=8.0) as client:
            r = await client.get(OPEN_METEO, params=params)
            r.raise_for_status()
            h = r.json().get("hourly", {})
    except Exception as e:
        return {"ok": False, "safe_to_spray": None, "note": f"Weather unavailable: {e}"}

    probs = h.get("precipitation_probability", [])[:12]
    rain_mm = h.get("precipitation", [])[:12]
    winds = h.get("wind_speed_10m", [])[:12]
    max_prob = max(probs) if probs else 0
    total_rain = round(sum(rain_mm), 1) if rain_mm else 0.0
    max_wind = round(max(winds), 1) if winds else 0.0

    warnings = []
    if max_prob >= 50 or total_rain >= 1.5:
        warnings.append(f"Rain likely in next 12h ({max_prob}% chance, {total_rain} mm) — delay spraying so medicine isn't washed off.")
    if max_wind >= 15.0:
        warnings.append(f"High wind ({max_wind} km/h) — avoid spraying due to chemical drift.")

    return {
        "ok": True,
        "safe_to_spray": len(warnings) == 0,
        "max_rain_prob": max_prob,
        "total_rain_mm": total_rain,
        "max_wind_kmh": max_wind,
        "warning_text": " ".join(warnings) if warnings else f"Weather looks clear for spraying (rain chance {max_prob}%, wind {max_wind} km/h).",
    }
