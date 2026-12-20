# This creates database engine and db tabel;

from sqlmodel import SQLModel, create_engine
from app import models

sqlite_file_name = "weather.db"  # db name
sqlite_url = f"sqlite:///{sqlite_file_name}"  # db connection URL.

connect_args = {"check_same_thread": False}  # SQLite connection config.

engine = create_engine(sqlite_url, connect_args=connect_args)  # manage db connectivity.


def create_db_and_tables():
    SQLModel.metadata.create_all(engine)
