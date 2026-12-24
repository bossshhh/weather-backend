import csv
import io
import json

from fastapi import APIRouter, HTTPException, status
from fastapi.responses import StreamingResponse
from pydantic import ValidationError
from sqlmodel import select, col

from app.models import WeatherRecord
from app.schemas import (
    WeatherCreate,
    WeatherRead,
    WeatherUpdate,
)
from app.dependencies import SessionDep
from app.weather_service import get_weather


router = APIRouter(
    prefix="/weather",
    tags=["Weather"],
)


# CREATE
@router.post(
    "/",
    response_model=WeatherRead,
    status_code=status.HTTP_201_CREATED,
)
def create_weather(
    weather: WeatherCreate,
    session: SessionDep,
):
    # Retrieve real weather before saving anything to the db.
    # If the API fails, we do not create an incomplete record.
    weather_data = get_weather(
        weather.location,
        weather.start_date,
        weather.end_date,
    )

    db_weather = WeatherRecord.model_validate(weather)
    db_weather.weather_data = weather_data

    session.add(db_weather)
    session.commit()
    session.refresh(db_weather)

    return db_weather


# READ all saved weather records.
# READ all saved weather records.
@router.get("/", response_model=list[WeatherRead])
def read_weather(session: SessionDep):
    statement = select(WeatherRecord).order_by(col(WeatherRecord.id))

    records = session.exec(statement).all()

    return records


# Export is declared before /{weather_id} so FastAPI does not
# mistake the word "export" for a record ID.
@router.get("/export")
def export_weather(session: SessionDep):
    records = session.exec(select(WeatherRecord).order_by(col(WeatherRecord.id))).all()

    # Create the CSV in memory instead of saving a temporary file.
    output = io.StringIO()
    writer = csv.writer(output)

    writer.writerow(
        [
            "id",
            "location",
            "start_date",
            "end_date",
            "weather_data",
        ]
    )

    for record in records:
        # Prevent location input from being interpreted as a
        # formula when someone opens the CSV in Excel.
        location = record.location

        if location.startswith(("=", "+", "-", "@", "\t", "\r", "\n")):
            location = "'" + location

        writer.writerow(
            [
                record.id,
                location,
                record.start_date,
                record.end_date,
                json.dumps(
                    record.weather_data,
                    ensure_ascii=False,
                ),
            ]
        )

    output.seek(0)

    return StreamingResponse(
        iter([output.getvalue()]),
        media_type="text/csv",
        headers={"Content-Disposition": 'attachment; filename="weather_records.csv"'},
    )


# READ one record using its primary key.
@router.get(
    "/{weather_id}",
    response_model=WeatherRead,
)
def read_weather_by_id(
    weather_id: int,
    session: SessionDep,
):
    record = session.get(WeatherRecord, weather_id)

    if record is None:
        raise HTTPException(
            status_code=404,
            detail="Weather record not found",
        )

    return record


# UPDATE
@router.patch(
    "/{weather_id}",
    response_model=WeatherRead,
)
def update_weather(
    weather_id: int,
    weather: WeatherUpdate,
    session: SessionDep,
):
    record = session.get(WeatherRecord, weather_id)

    if record is None:
        raise HTTPException(
            status_code=404,
            detail="Weather record not found",
        )

    # Only include fields that the user actually provided.
    updates = weather.model_dump(exclude_unset=True)

    if not updates:
        raise HTTPException(
            status_code=422,
            detail="Provide at least one field to update",
        )

    # Combine the old record with the requested changes.
    # This lets us validate both dates even if only one changes.
    updated_data = {
        "location": record.location,
        "start_date": record.start_date,
        "end_date": record.end_date,
    }

    updated_data.update(updates)

    try:
        validated = WeatherCreate.model_validate(updated_data)

    except ValidationError as exc:
        raise HTTPException(
            status_code=422,
            detail=exc.errors(
                include_context=False,
                include_input=False,
                include_url=False,
            ),
        ) from exc

    # Retrieve new weather because the old information may no
    # longer match the updated location or date range.
    # Do this before modifying the existing database record.
    weather_data = get_weather(
        validated.location,
        validated.start_date,
        validated.end_date,
    )

    record.sqlmodel_update(validated.model_dump())
    record.weather_data = weather_data

    session.add(record)
    session.commit()
    session.refresh(record)

    return record


# DELETE
@router.delete(
    "/{weather_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
def delete_weather(
    weather_id: int,
    session: SessionDep,
):
    record = session.get(WeatherRecord, weather_id)

    if record is None:
        raise HTTPException(
            status_code=404,
            detail="Weather record not found",
        )

    session.delete(record)
    session.commit()
