# Handles communication with the external weather APIs.
# Keeping this separate makes the router easier to maintain.

from datetime import date, timedelta

import httpx
from fastapi import HTTPException


GEOCODING_URL = "https://geocoding-api.open-meteo.com/v1/search"

FORECAST_URL = "https://api.open-meteo.com/v1/forecast"

ARCHIVE_URL = "https://archive-api.open-meteo.com/v1/archive"

DAILY_FIELDS = "temperature_2m_max,temperature_2m_min,temperature_2m_mean"


def fetch_json(
    client: httpx.Client,
    url: str,
    params: dict,
) -> dict:
    # Use one function for external requests so error handling
    # stays consistent across all weather endpoints.
    try:
        response = client.get(url, params=params)
        response.raise_for_status()
        data = response.json()

        if not isinstance(data, dict):
            raise ValueError("Unexpected response format")

        return data

    except httpx.TimeoutException as exc:
        raise HTTPException(
            status_code=504,
            detail="Weather provider took too long to respond",
        ) from exc

    except httpx.HTTPStatusError as exc:
        if exc.response.status_code == 400:
            raise HTTPException(
                status_code=422,
                detail="Weather provider cannot process this request",
            ) from exc

        raise HTTPException(
            status_code=502,
            detail="Weather provider returned an error",
        ) from exc

    except (httpx.RequestError, ValueError) as exc:
        raise HTTPException(
            status_code=502,
            detail="Could not retrieve weather information",
        ) from exc


def resolve_location(
    client: httpx.Client,
    location: str,
) -> dict:
    # Open-Meteo needs coordinates rather than just a city name.
    # Also accept coordinates directly as latitude,longitude.
    parts = location.split(",")

    if len(parts) == 2:
        try:
            latitude = float(parts[0].strip())
            longitude = float(parts[1].strip())
        except ValueError:
            pass
        else:
            if not (-90 <= latitude <= 90 and -180 <= longitude <= 180):
                raise HTTPException(
                    status_code=422,
                    detail="Invalid GPS coordinates",
                )

            return {
                "name": location,
                "latitude": latitude,
                "longitude": longitude,
            }

    data = fetch_json(
        client,
        GEOCODING_URL,
        {
            "name": location,
            "count": 1,
            "language": "en",
            "format": "json",
        },
    )

    results = data.get("results") or []

    if not results:
        raise HTTPException(
            status_code=404,
            detail=f"Location '{location}' was not found",
        )

    # Use the provider's closest matching location.
    result = results[0]

    return {
        "name": result["name"],
        "country": result.get("country"),
        "admin1": result.get("admin1"),
        "latitude": result["latitude"],
        "longitude": result["longitude"],
    }


def get_daily_weather(
    client: httpx.Client,
    url: str,
    latitude: float,
    longitude: float,
    start_date: date,
    end_date: date,
) -> list[dict]:
    data = fetch_json(
        client,
        url,
        {
            "latitude": latitude,
            "longitude": longitude,
            "start_date": start_date.isoformat(),
            "end_date": end_date.isoformat(),
            "daily": DAILY_FIELDS,
            "temperature_unit": "celsius",
            "timezone": "auto",
        },
    )

    daily = data.get("daily") or {}
    dates = daily.get("time", [])
    maximum = daily.get("temperature_2m_max", [])
    minimum = daily.get("temperature_2m_min", [])
    average = daily.get("temperature_2m_mean", [])

    expected_days = (end_date - start_date).days + 1

    # Do not save an incomplete response as a successful lookup.
    if not (
        len(dates) == len(maximum) == len(minimum) == len(average) == expected_days
    ):
        raise HTTPException(
            status_code=502,
            detail="Weather provider returned incomplete daily data",
        )

    records = []

    # The provider returns separate arrays. Combine them so
    # each date has its own temperature information.
    for day, high, low, mean in zip(dates, maximum, minimum, average):
        if high is None or low is None or mean is None:
            raise HTTPException(
                status_code=502,
                detail=f"Temperature data unavailable for {day}",
            )

        records.append(
            {
                "date": day,
                "temperature_max": high,
                "temperature_min": low,
                "temperature_mean": mean,
            }
        )

    return records


def get_weather(
    location: str,
    start_date: date,
    end_date: date,
) -> dict:
    today = date.today()

    if start_date > end_date:
        raise HTTPException(
            status_code=422,
            detail="Start date cannot be after end date",
        )

    # Keep requests within the supported forecast window.
    if end_date > today + timedelta(days=15):
        raise HTTPException(
            status_code=422,
            detail="Forecasts are limited to the next 15 days",
        )

    if start_date < date(1940, 1, 1):
        raise HTTPException(
            status_code=422,
            detail="Historical weather starts from 1940",
        )

    # Limit the size of each request to avoid excessive API calls
    # and unnecessarily large records in the database.
    if (end_date - start_date).days >= 366:
        raise HTTPException(
            status_code=422,
            detail="Date range cannot exceed 366 days",
        )

    # Reuse the same HTTP connection during the lookup.
    with httpx.Client(timeout=15.0) as client:
        resolved = resolve_location(client, location)

        latitude = resolved["latitude"]
        longitude = resolved["longitude"]

        current_data = fetch_json(
            client,
            FORECAST_URL,
            {
                "latitude": latitude,
                "longitude": longitude,
                "current": (
                    "temperature_2m,"
                    "relative_humidity_2m,"
                    "apparent_temperature,"
                    "weather_code,"
                    "wind_speed_10m"
                ),
                "temperature_unit": "celsius",
                "timezone": "auto",
            },
        )

        if not current_data.get("current"):
            raise HTTPException(
                status_code=502,
                detail="Current weather is unavailable",
            )

        daily_weather = []

        # Recent dates can be retrieved through the forecast API.
        # Older dates need to come from the historical archive.
        archive_end = today - timedelta(days=8)

        if start_date <= archive_end:
            daily_weather.extend(
                get_daily_weather(
                    client,
                    ARCHIVE_URL,
                    latitude,
                    longitude,
                    start_date,
                    min(end_date, archive_end),
                )
            )

        # A range can contain both historical and forecast dates.
        # Split it between the two providers when necessary.
        forecast_start = max(
            start_date,
            archive_end + timedelta(days=1),
        )

        if forecast_start <= end_date:
            daily_weather.extend(
                get_daily_weather(
                    client,
                    FORECAST_URL,
                    latitude,
                    longitude,
                    forecast_start,
                    end_date,
                )
            )

        return {
            "source": "Open-Meteo",
            "location": resolved,
            "timezone": current_data.get("timezone"),
            "temperature_unit": "celsius",
            "current": current_data["current"],
            "current_units": current_data.get("current_units", {}),
            "daily": daily_weather,
        }
