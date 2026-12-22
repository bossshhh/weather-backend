from fastapi import APIRouter, status
from app.models import WeatherRecord
from app.schemas import WeatherCreate, WeatherRead
from app.dependencies import SessionDep


from app.dependencies import SessionDep

# Just a regular API route.
router = APIRouter(prefix="/weather", tags=["weather"])


@router.get("/")
def read_weather():
    return {"message": "weather router is working"}


@router.post("/", response_model=WeatherRead, status_code=status.HTTP_201_CREATED)
def create_weather(
    weather: WeatherCreate, session: SessionDep
):  # weather for extracting, constructing, executing, rejecting, and passing the validated object.

    db_weather = WeatherRecord.model_validate(weather)
    session.add(db_weather)  # register the obj in the db session
    session.commit()
    session.refresh(db_weather)
    return db_weather
