# Defines how our data is stored inside the db

from datetime import date
from sqlmodel import SQLModel, Field, table
from sqlalchemy import Column, JSON


class WeatherRecord(SQLModel, table=True):
    id: int | None = Field(default=None, primary_key=True)
    location: str = Field(index=True)
    start_date: date
    end_date: date

    weather_data: dict = Field(default_factory=dict, sa_column=Column(JSON))
    # create a new dict for each rec,
    # sa_column explicitly config sqlalchemy column, Column(JSON) store JSON in db
