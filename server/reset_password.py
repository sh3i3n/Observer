"""Local administrative reset for an existing Observer account."""

from sqlalchemy import delete, select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from server.auth import hasher
from server.database import get_engine
from server.models import LoginSession, User
from server.password_input import read_password


def main():
    username = input("Username: ").strip().lower()
    try:
        engine = get_engine()
        with Session(engine) as db:
            user_id = db.scalar(select(User.id).where(User.username == username))
        if user_id is None:
            raise SystemExit("Operator not found. No changes made.")

        password_hash = hasher.hash(read_password("New password"))
        with Session(engine) as db, db.begin():
            # Match both values in case the account was recreated during input.
            user = db.scalar(select(User).where(
                User.id == user_id, User.username == username
            ).with_for_update())
            if user is None:
                raise SystemExit("Account changed. Run the command again.")
            user.password_hash = password_hash
            db.execute(delete(LoginSession).where(LoginSession.user_id == user_id))
    except (SQLAlchemyError, ValueError, OSError):
        raise SystemExit("Check PostgreSQL, .env and migrations.") from None
    print("Password updated. All sessions revoked for", username)


if __name__ == "__main__":
    main()
