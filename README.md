# Weather API

This is my backend project for the PM Accelerator AI Engineer Intern assessment (Part 2). I’m using FastAPI for the API and SQLite for storage. The goal is to look up weather for a location and date range, then save the result so it can be retrieved later.

## Run it locally

From the repository root, with a Python virtual environment active:

```sh
python -m pip install -r requirements.txt
python -m uvicorn app.main:app
```

Open [the API docs](http://127.0.0.1:8000/docs) and try `GET /weather/`. It’s a placeholder route that confirms the weather router is running. The app creates `weather.db` in the working directory on startup.

## What’s implemented

* The SQLite model stores a location, a start date, an end date, and weather data as JSON.
* The Pydantic schema trims the location and rejects blank locations or a start date after the end date. The schema is defined but is not connected to a route yet.

Live weather lookup, CRUD endpoints for saved records, and data export are not implemented yet.
