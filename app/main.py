from fastapi import FastAPI
from contextlib import asynccontextmanager
from app import routers
from app.database import create_db_and_tables
from app.routers import weather


# I use this for converting async gen function into async context manager to manage startup and shutdown
@asynccontextmanager
async def lifespan(app: FastAPI):  # lifespan func that FastAPI uses
    # startup code
    create_db_and_tables()
    yield
    #  shutdown code


app = FastAPI(lifespan=lifespan)

app.include_router(weather.router)
