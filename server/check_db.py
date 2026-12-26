"""Run from the repository root with python -m server.check_db."""

from uuid import uuid4

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from server.database import get_engine
from server.models import Observation, Project, Source, User


def check():
    # The outer transaction is rolled back even if a check fails.
    with get_engine().connect() as connection:
        transaction = connection.begin()
        try:
            with Session(connection) as session:
                user = User(username=f"test_{uuid4().hex}", password_hash="disabled")
                session.add(user)
                session.flush()
                project = Project(name="Demo", owner_id=user.id)
                session.add(project)
                session.flush()
                source = Source(project_id=project.id, url="https://example.org/demo")
                session.add(source)
                session.flush()
                item = Observation(source_id=source.id, field="title", value="Demo")
                session.add(item)
                session.flush()
                query = select(Observation.value).where(Observation.id == item.id)
                if session.scalar(query) != "Demo" or item.fetched_at.tzinfo is None:
                    raise AssertionError("Unexpected value or timestamp")
                print("OK  insert, read and timestamp")

                try:
                    with session.begin_nested():
                        session.add(Source(project_id=project.id, url=source.url))
                        session.flush()
                except IntegrityError as error:
                    if error.orig.sqlstate != "23505":
                        raise
                else:
                    raise AssertionError("Duplicate URL accepted")
                print("OK  duplicate URL rejected")

                session.delete(project)
                session.flush()
                if session.scalar(query) is not None:
                    raise AssertionError("Observation survived project deletion")
                print("OK  cascade delete")
        finally:
            transaction.rollback()
    print("OK  test transaction rolled back")


if __name__ == "__main__":
    check()
