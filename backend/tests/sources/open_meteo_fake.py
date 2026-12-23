"""A stand-in for Open-Meteo's two hosts for the merge check: it answers the dates that were
asked for in the provider's shape (as in `tests/recorded/open_meteo/`), with values the test
chooses, and keeps every request."""

from __future__ import annotations

import asyncio
from collections.abc import Callable
from datetime import date, timedelta

import httpx

# (day) -> (high, low, precipitation)
Weather = Callable[[date], tuple[float | None, float | None, float | None]]
# (day) -> the day's temperature, given at every hour
Sea = Callable[[date], float | None]


def usual_weather(day: date) -> tuple[float, float, float]:
    """The same day every day: 20 and 10 degrees, no rain."""
    return 20.0, 10.0, 0.0


class OpenMeteo:
    def __init__(
        self,
        weather: Weather = usual_weather,
        sea: Sea = lambda day: 17.0,
        *,
        status: int = 200,
        delay: float = 0,
        grid: tuple[float, float] | None = None,
        no_hour: Callable[[date, int], bool] = lambda day, hour: False,
        fail_on: int | None = None,
        sea_hour: Callable[[date, int], float] | None = None,
    ) -> None:
        self.weather, self.sea, self.no_hour = weather, sea, no_hour
        self.status, self.delay = status, delay
        # The sea's grid cell (None: the position asked for), and the one request to refuse.
        self.grid, self.fail_on = grid, fail_on
        # (day, hour) -> that hour's temperature, in place of `sea`.
        self.sea_hour = sea_hour
        self.requests: list[httpx.Request] = []
        self.at_once = self.most_at_once = 0

    async def _answer(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        number = len(self.requests)
        self.at_once += 1
        self.most_at_once = max(self.most_at_once, self.at_once)
        try:
            await asyncio.sleep(self.delay)
        finally:
            self.at_once -= 1
        if number == self.fail_on:
            return httpx.Response(500)
        if self.status != 200:
            return httpx.Response(self.status, json={"error": True, "reason": "no"})
        query = request.url.params
        first = date.fromisoformat(query["start_date"])
        last = date.fromisoformat(query["end_date"])
        days = [first + timedelta(days=n) for n in range((last - first).days + 1)]
        if "daily" in query:
            high, low, rain = zip(*(self.weather(day) for day in days), strict=True)
            daily = {
                "time": [day.isoformat() for day in days],
                "temperature_2m_max": list(high),
                "temperature_2m_min": list(low),
                "precipitation_sum": list(rain),
            }
            return httpx.Response(200, json={"daily": daily})
        hourly = {
            "time": [f"{day.isoformat()}T{hour:02d}:00" for day in days for hour in range(24)],
            "sea_surface_temperature": [
                None
                if self.no_hour(day, hour)
                else self.sea_hour(day, hour)
                if self.sea_hour
                else self.sea(day)
                for day in days
                for hour in range(24)
            ],
        }
        lat, lon = self.grid or (float(query["latitude"]), float(query["longitude"]))
        return httpx.Response(200, json={"latitude": lat, "longitude": lon, "hourly": hourly})

    def client(self) -> httpx.AsyncClient:
        return httpx.AsyncClient(transport=httpx.MockTransport(self._answer))
