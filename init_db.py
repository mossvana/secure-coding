import os
from dotenv import load_dotenv
from database import engine, Base, SessionLocal
from models import User
from security import hash_password

load_dotenv()


def main():
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()

    admin_pw = os.getenv("ADMIN_PASSWORD", "admin1234!")

    if not db.query(User).filter(User.username == "admin").first():
        db.add(User(
            username="admin",
            password_hash=hash_password(admin_pw),
            bio="관리자 계정",
            is_admin=1,
        ))
        db.commit()
        print(f"관리자 계정 생성 완료 (admin / {admin_pw})")
    else:
        print("관리자 계정이 이미 존재한다")

    db.close()
    print("DB 초기화 완료")


if __name__ == "__main__":
    main()