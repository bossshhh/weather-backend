# Manages reusable dependincies, such as db sessions
from typing import Annotated
from fastapi import Depends
from sqlmodel import Session
from app.database import engine


def get_session():
    with Session(engine) as session:
        yield session
        # now every request that requires a database session receives its own session, which is closed when the dependency finishes.


SessionDep = Annotated[Session, Depends(get_session)]
