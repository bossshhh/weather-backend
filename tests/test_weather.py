from datetime import date, timedelta

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient
from sqlmodel import SQLModel, Session, create_engine
from sqlalchemy.pool import StaticPool

from app.main import app
from app.dependencies import get_session
from app.routers import weather


# Use a separate in-memory database so we don't modify
# the actual weather records while running tests.
@pytest.fixture
def client(monkeypatch):
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )

    SQLModel.metadata.create_all(engine)

    def override_get_session():
        with Session(engine) as session:
            yield session

    # Simulate the weather provider so tests don't depend
    # on internet connectivity or external API availability.
    def mock_weather(location, start_date, end_date):
        return {
            "source": "test",
            "location": {"name": location},
            "current": {"temperature_2m": 25},
            "daily": [
                {
                    "date": (start_date + timedelta(days=day)).isoformat(),
                    "temperature_max": 28,
                    "temperature_min": 20,
                    "temperature_mean": 24,
                }
                for day in range((end_date - start_date).days + 1)
            ],
        }

    app.dependency_overrides[get_session] = override_get_session

    monkeypatch.setattr(
        weather,
        "get_weather",
        mock_weather,
    )

    try:
        # Avoid running the production database startup
        # because our test database is already initialized.
        yield TestClient(app)

    finally:
        # Clean up after each test.
        app.dependency_overrides.clear()
        engine.dispose()


# Generate valid dates instead of hardcoding them.
def valid_payload():
    today = date.today()

    return {
        "location": "Miami",
        "start_date": today.isoformat(),
        "end_date": (today + timedelta(days=2)).isoformat(),
    }


# Reuse this function whenever a test needs an existing record.
def create_record(client):
    response = client.post(
        "/weather/",
        json=valid_payload(),
    )

    assert response.status_code == 201

    return response.json()


# Test that a weather record is created successfully.
def test_create_weather(client):
    record = create_record(client)

    assert record["id"] is not None
    assert record["location"] == "Miami"
    assert record["weather_data"]["current"]["temperature_2m"] == 25


# Make sure we can retrieve multiple saved records.
def test_read_all_weather(client):
    create_record(client)
    create_record(client)

    response = client.get("/weather/")

    assert response.status_code == 200
    assert len(response.json()) == 2


# Retrieve a specific record using its primary key.
def test_read_weather_by_id(client):
    record = create_record(client)

    response = client.get(f"/weather/{record['id']}")

    assert response.status_code == 200
    assert response.json()["location"] == "Miami"


def test_update_weather(client):
    record = create_record(client)

    response = client.patch(
        f"/weather/{record['id']}",
        json={"location": "Orlando"},
    )

    assert response.status_code == 200
    assert response.json()["location"] == "Orlando"

    # The weather information should also reflect
    # the newly updated location.
    assert response.json()["weather_data"]["location"]["name"] == "Orlando"


def test_delete_weather(client):
    record = create_record(client)
    url = f"/weather/{record['id']}"

    response = client.delete(url)

    assert response.status_code == 204

    # The record should no longer exist after deletion.
    assert client.get(url).status_code == 404


# Reject locations that contain only whitespace.
def test_invalid_location(client):
    payload = valid_payload()
    payload["location"] = "   "

    response = client.post(
        "/weather/",
        json=payload,
    )

    assert response.status_code == 422


# The start date cannot be after the end date.
def test_invalid_date_range(client):
    payload = valid_payload()
    payload["start_date"] = "2026-12-25"
    payload["end_date"] = "2026-12-20"

    response = client.post(
        "/weather/",
        json=payload,
    )

    assert response.status_code == 422


# Date validation should still work when the user
# updates only one of the two dates.
def test_invalid_partial_update(client):
    record = create_record(client)

    invalid_date = date.fromisoformat(record["end_date"]) + timedelta(days=1)

    response = client.patch(
        f"/weather/{record['id']}",
        json={"start_date": invalid_date.isoformat()},
    )

    assert response.status_code == 422


def test_null_update(client):
    record = create_record(client)

    response = client.patch(
        f"/weather/{record['id']}",
        json={"location": None},
    )

    assert response.status_code == 422


# Check how the API handles records that don't exist.
def test_missing_record(client):
    assert client.get("/weather/9999").status_code == 404

    assert (
        client.patch(
            "/weather/9999",
            json={"location": "Miami"},
        ).status_code
        == 404
    )

    assert client.delete("/weather/9999").status_code == 404


# Make sure the export endpoint returns a CSV file
# containing the saved weather information.
def test_export_weather(client):
    create_record(client)

    response = client.get("/weather/export")

    assert response.status_code == 200
    assert "text/csv" in response.headers["content-type"]
    assert "Miami" in response.text
    assert "weather_data" in response.text


# Simulate an external API failure.
def test_provider_failure(client, monkeypatch):
    def failed_request(*args, **kwargs):
        raise HTTPException(
            status_code=502,
            detail="Weather provider unavailable",
        )

    monkeypatch.setattr(
        weather,
        "get_weather",
        failed_request,
    )

    response = client.post(
        "/weather/",
        json=valid_payload(),
    )

    assert response.status_code == 502

    # Don't save incomplete records if the provider fails.
    assert client.get("/weather/").json() == []


# A failed update should not overwrite existing weather data.
def test_failed_update_preserves_record(client, monkeypatch):
    record = create_record(client)

    def failed_request(*args, **kwargs):
        raise HTTPException(
            status_code=504,
            detail="Weather provider timeout",
        )

    monkeypatch.setattr(
        weather,
        "get_weather",
        failed_request,
    )

    url = f"/weather/{record['id']}"

    response = client.patch(
        url,
        json={"location": "Orlando"},
    )

    assert response.status_code == 504
    assert client.get(url).json() == record
