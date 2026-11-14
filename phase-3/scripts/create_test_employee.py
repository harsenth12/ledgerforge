from app.database import SessionLocal
from app.models import User
from app.auth import hash_password

def main():
    db = SessionLocal()

    try:
        username = "test_employee"

        existing = db.query(User).filter_by(username=username).first()

        if existing:
            print("Test employee already exists.")
            return

        user = User(
            user_id="USR-TEST-EMPLOYEE",
            username=username,
            password_hash=hash_password("TestEmployee123!"),
            role="EMPLOYEE",
            is_active=True,
        )

        db.add(user)
        db.commit()

        print("Test employee created successfully.")

    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


if __name__ == "__main__":
    main()