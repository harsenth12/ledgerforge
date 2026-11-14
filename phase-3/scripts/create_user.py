
from getpass import getpass

from app.database import SessionLocal
from app.models import User, Employee
from app.auth import hash_password


VALID_ROLES = {"ADMIN", "OWNER", "HR", "EMPLOYEE"}


def main():
    db = SessionLocal()

    try:
        print("\n=== LedgerForge User Creation ===")

        username = input("Username: ").strip()
        role = input(
            "Role (ADMIN/OWNER/HR/EMPLOYEE): "
        ).strip().upper()

        if not username:
            raise ValueError("Username is required.")

        if role not in VALID_ROLES:
            raise ValueError("Invalid role selected.")

        employee_id = None

        if role == "EMPLOYEE":
            employee_id = input("Employee ID: ").strip()

            if not employee_id:
                raise ValueError(
                    "Employee ID is required for employee accounts."
                )

            employee = db.get(Employee, employee_id)

            if not employee:
                raise ValueError("Employee ID does not exist.")

            existing_employee_user = (
                db.query(User)
                .filter(User.employee_id == employee_id)
                .first()
            )

            if existing_employee_user:
                raise ValueError(
                    "An account already exists for this employee."
                )

        if db.query(User).filter_by(username=username).first():
            raise ValueError("Username already exists.")

        password = getpass("Password: ")
        confirm = getpass("Confirm password: ")

        if len(password) < 12:
            raise ValueError(
                "Password must contain at least 12 characters."
            )

        if password != confirm:
            raise ValueError("Passwords do not match.")

        user = User(
            user_id=f"USR-{username.upper()}",
            username=username,
            password_hash=hash_password(password),
            role=role,
            employee_id=employee_id,
            is_active=True,
        )

        db.add(user)
        db.commit()

        print("\nUser created successfully!")
        print(f"Username: {username}")
        print(f"Role: {role}")
        print(f"Employee ID: {employee_id or 'Not applicable'}")

    except Exception as error:
        db.rollback()
        raise error

    finally:
        db.close()


if __name__ == "__main__":
    main()
