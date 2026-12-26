"""Create an operator locally. Passwords are never passed as arguments."""

from pydantic import ValidationError
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session

from server.auth import Credentials, create_user
from server.database import get_engine
from server.password_input import read_password


def main():
    username = input("Username: ").strip()
    password = read_password()

    try:
        credentials = Credentials(username=username, password=password)
        with Session(get_engine()) as db:
            create_user(db, credentials)
    except ValidationError:
        raise SystemExit("Use 3-64 letters (ASCII), digits, dot, dash or underscore. Password: 15-128 characters.")
    except IntegrityError:
        raise SystemExit("Username already exists.")
    except (SQLAlchemyError, ValueError, OSError):
        raise SystemExit("Check PostgreSQL, .env and migrations.")
    print("Created operator:", username.lower())


if __name__ == "__main__":
    main()
