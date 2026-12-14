"""Create a real college administrator account from a local trusted terminal."""
import getpass
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sqlalchemy import select

from app.database import SessionLocal
from app.models import College, User
from app.security import hash_password


def main() -> None:
    with SessionLocal() as db:
        colleges = list(db.scalars(
            select(College)
            .where(College.is_active.is_(True), College.is_approved.is_(True))
            .order_by(College.name)
        ).all())
        if not colleges:
            raise SystemExit("No active approved college is available.")

        print("Select the college for this administrator:")
        for index, college in enumerate(colleges, start=1):
            location = ", ".join(part for part in (college.location, college.state) if part)
            print(f"{index}. {college.name}" + (f" — {location}" if location else ""))
        try:
            selection = int(input("College number: "))
            college = colleges[selection - 1]
        except (ValueError, IndexError):
            raise SystemExit("Choose a valid college number.")

        full_name = input("Administrator full name: ").strip()
        email = input("Administrator email: ").strip().lower()
        if len(full_name) < 2 or "@" not in email or any(char.isspace() for char in email):
            raise SystemExit("Enter a valid name and email address.")
        if db.scalar(select(User.id).where(User.college_id == college.id, User.email == email)):
            raise SystemExit("That email is already registered with this college.")

        password = getpass.getpass("Password (minimum 12 characters): ")
        confirmation = getpass.getpass("Confirm password: ")
        if len(password) < 12:
            raise SystemExit("Password must contain at least 12 characters.")
        if password != confirmation:
            raise SystemExit("Passwords do not match.")

        admin = User(
            college_id=college.id,
            email=email,
            password_hash=hash_password(password),
            full_name=full_name,
            role="admin",
            is_active=True,
        )
        db.add(admin)
        db.commit()
        print(f"Administrator account created for {college.name}.")


if __name__ == "__main__":
    main()
