from fastapi import APIRouter

import app
from app.dependencies import SessionDep

# Just a regular API route.
router = APIRouter(prefix="/weather", tags=["weather"])


@router.get("/")
def read_weather():
    return {"message: weather router is working"}


def create_weather(session: SessionDep):
    pass
