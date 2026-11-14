
from getpass import getpass

from app.database import SessionLocal
from app.models import User
from app.auth import hash_password

def main():
    db = SessionLocal()

    try:
        username = input("Username: ").strip()
        role = input("Role (OWNER/HR): ").strip().upper()
        password = getpass("Password: ")
        confirm = getpass("Confirm password: ")

        if not username or role not in {"OWNER", "HR"}:
            raise ValueError("Enter a username and valid OWNER/HR role.")

        if len(password) < 12:
            raise ValueError("Password must contain at least 12 characters.")

        if password != confirm:
            raise ValueError("Passwords do not match.")

        if db.query(User).filter_by(username=username).first():
            raise ValueError("Username already exists.")

        user = User(
            user_id=f"USR-{username.upper()}",
            username=username,
            password_hash=hash_password(password),
            role=role,
            is_active=True,
        )

        db.add(user)
        db.commit()
        print(f"Created {role} account: {username}")

    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


if __name__ == "__main__":
    main()
