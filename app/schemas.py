# defines what the user can send and recieve from (location, start-date, and end-date)

from datetime import date
from pydantic import BaseModel, Field, field_validator, model_validator


# BaseModel  because the schema validates incoming data rather than defining db table.
class WeatherCreate(BaseModel):
    location: str = Field(min_length=1)
    start_date: date
    end_date: date

    @field_validator(
        "location"
    )  # pydantic executes this func when validating (location) field.
    @classmethod  # making the method belong to a class rather than indivisual obj.
    def validate_location(cls, value: str) -> str:
        value = value.strip()

        if not value:
            raise ValueError("location cannot be empty")

        return value

    # mode=after is used to execute after all indivisual fields are successfuly validated.
    @model_validator(mode="after")
    def validate_date_range(self):
        if self.start_date > self.end_date:
            raise ValueError("start date cannot be after end date")
        # return complete validated model.
        return self


class WeatherRead(BaseModel):
    id: int
    location: str
    start_date: date
    end_date: date
    weather_data: dict
