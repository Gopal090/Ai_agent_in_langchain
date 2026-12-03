"""The agent's tools: web search and current weather.

Tools return readable error text instead of raising, so the agent can recover
(retry, use another tool, or tell the user) rather than crash.
"""

import httpx
from langchain_core.tools import tool

from .config import settings

HTTP_TIMEOUT = 15

# ---------------------------------------------------------------- web search


def _tavily(query: str, max_results: int) -> list[dict]:
    resp = httpx.post(
        "https://api.tavily.com/search",
        headers={"Authorization": f"Bearer {settings.tavily_api_key}"},
        json={"query": query, "max_results": max_results},
        timeout=HTTP_TIMEOUT,
    )
    resp.raise_for_status()
    return [
        {"title": r.get("title", ""), "url": r.get("url", ""), "snippet": r.get("content", "")}
        for r in resp.json().get("results", [])
    ]


def _duckduckgo(query: str, max_results: int) -> list[dict]:
    from ddgs import DDGS

    results = DDGS(timeout=8).text(query, max_results=max_results, region="us-en")
    return [
        {"title": r.get("title", ""), "url": r.get("href", ""), "snippet": r.get("body", "")}
        for r in results
    ]


def _format(results: list[dict], source: str) -> str:
    lines = [f"Source: {source}"]
    for i, r in enumerate(results, 1):
        lines.append(f"\n[{i}] {r['title']}\n{r['url']}\n{r['snippet']}")
    return "\n".join(lines)


@tool
def web_search(query: str) -> str:
    """Search the web for up-to-date facts, news, people, places or anything you
    are not sure about. Input is a search query. Returns titles, links and snippets."""
    query = query.strip()
    if not query:
        return "Error: empty search query."

    # Tavily (optional, needs TAVILY_API_KEY) is the most reliable; DuckDuckGo needs no key.
    providers = []
    if settings.tavily_api_key:
        providers.append(("Tavily", _tavily))
    providers += [("DuckDuckGo", _duckduckgo), ("DuckDuckGo", _duckduckgo)]  # one retry: DDG is flaky

    for name, search in providers:
        try:
            results = search(query, 5)
        except Exception:
            continue
        if results:
            return _format(results, name)
    return (
        "Error: web search is unavailable right now (the search service blocked or "
        "returned no results). Answer from your own knowledge if you can and say that "
        "it could not be verified, or ask the user to try again later."
    )


# ---------------------------------------------------------------- weather

# WMO weather codes used by Open-Meteo
_WMO = {
    0: "Clear sky", 1: "Mainly clear", 2: "Partly cloudy", 3: "Overcast", 45: "Fog",
    48: "Depositing rime fog", 51: "Light drizzle", 53: "Drizzle", 55: "Dense drizzle",
    56: "Freezing drizzle", 57: "Freezing drizzle", 61: "Light rain", 63: "Rain",
    65: "Heavy rain", 66: "Freezing rain", 67: "Freezing rain", 71: "Light snow",
    73: "Snow", 75: "Heavy snow", 77: "Snow grains", 80: "Light showers", 81: "Showers",
    82: "Violent showers", 85: "Snow showers", 86: "Heavy snow showers",
    95: "Thunderstorm", 96: "Thunderstorm with hail", 99: "Thunderstorm with heavy hail",
}


class CityNotFound(Exception):
    pass


def _weatherstack(city: str) -> str:
    resp = httpx.get(
        "https://api.weatherstack.com/current",
        params={"access_key": settings.weatherstack_api_key, "query": city},
        timeout=HTTP_TIMEOUT,
    )
    data = resp.json()
    if "error" in data:
        if data["error"].get("code") == 615:
            raise CityNotFound(city)
        raise RuntimeError(data["error"].get("type", "weatherstack error"))
    loc, cur = data["location"], data["current"]
    return (
        f"Location: {loc['name']}, {loc.get('region', '')}, {loc['country']}\n"
        f"Local time: {loc.get('localtime', 'n/a')}\n"
        f"Condition: {', '.join(d.strip() for d in cur.get('weather_descriptions', []))}\n"
        f"Temperature: {cur['temperature']} °C (feels like {cur.get('feelslike', 'n/a')} °C)\n"
        f"Humidity: {cur.get('humidity', 'n/a')}%\n"
        f"Wind: {cur.get('wind_speed', 'n/a')} km/h {cur.get('wind_dir', '')}\n"
        f"Source: Weatherstack"
    )


def _open_meteo(city: str) -> str:
    geo = httpx.get(
        "https://geocoding-api.open-meteo.com/v1/search",
        params={"name": city, "count": 1, "format": "json"},
        timeout=HTTP_TIMEOUT,
    ).json()
    if not geo.get("results"):
        raise CityNotFound(city)
    place = geo["results"][0]
    cur = httpx.get(
        "https://api.open-meteo.com/v1/forecast",
        params={
            "latitude": place["latitude"],
            "longitude": place["longitude"],
            "current": "temperature_2m,apparent_temperature,relative_humidity_2m,weather_code,wind_speed_10m",
            "timezone": "auto",
        },
        timeout=HTTP_TIMEOUT,
    ).json()["current"]
    return (
        f"Location: {place['name']}, {place.get('admin1', '')}, {place.get('country', '')}\n"
        f"Local time: {cur.get('time', 'n/a').replace('T', ' ')}\n"
        f"Condition: {_WMO.get(cur.get('weather_code'), 'Unknown')}\n"
        f"Temperature: {cur['temperature_2m']} °C (feels like {cur.get('apparent_temperature', 'n/a')} °C)\n"
        f"Humidity: {cur.get('relative_humidity_2m', 'n/a')}%\n"
        f"Wind: {cur.get('wind_speed_10m', 'n/a')} km/h\n"
        f"Source: Open-Meteo"
    )


@tool
def get_weather(city: str) -> str:
    """Get the current weather for a city (temperature, condition, humidity, wind).
    Input is a city name, optionally with country, e.g. 'Bhopal' or 'Paris, France'."""
    city = city.strip()
    if not city:
        return "Error: no city given."
    try:
        if settings.weatherstack_api_key:
            try:
                return _weatherstack(city)
            except CityNotFound:
                raise
            except Exception:
                pass  # quota, rate limit or network: use the free fallback
        return _open_meteo(city)
    except CityNotFound:
        return f"Error: could not find a city called '{city}'. Check the spelling or add the country."
    except Exception as exc:
        return f"Error: weather service unavailable ({type(exc).__name__})."


TOOLS = [web_search, get_weather]
