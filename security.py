import secrets
import bcrypt
from fastapi import Request, HTTPException, Depends
from sqlalchemy.orm import Session
from database import get_db
from models import User

MAX_FAILED_LOGIN = 5


# ---------- 비밀번호 ----------

def hash_password(plain: str) -> str:
    # bcrypt는 솔트를 자동 생성하여 해시 문자열에 포함시킨다
    return bcrypt.hashpw(plain.encode(), bcrypt.gensalt()).decode()


def verify_password(plain: str, hashed: str) -> bool:
    try:
        return bcrypt.checkpw(plain.encode(), hashed.encode())
    except ValueError:
        return False


# ---------- 입력 검증 ----------

def validate_username(name: str) -> str | None:
    if not 3 <= len(name) <= 20:
        return "사용자명은 3~20자여야 한다."
    if not name.replace("_", "").isalnum():
        return "사용자명은 영문, 숫자, 밑줄만 사용할 수 있다."
    return None


def validate_password(pw: str) -> str | None:
    if not 8 <= len(pw) <= 72:  # bcrypt는 72바이트를 초과하면 잘린다
        return "비밀번호는 8~72자여야 한다."
    if pw.isdigit() or pw.isalpha():
        return "비밀번호는 영문과 숫자를 함께 포함해야 한다."
    return None


# ---------- CSRF ----------

def get_csrf_token(request: Request) -> str:
    token = request.session.get("csrf_token")
    if not token:
        token = secrets.token_urlsafe(32)
        request.session["csrf_token"] = token
    return token


def verify_csrf(request: Request, submitted: str) -> None:
    expected = request.session.get("csrf_token")
    # 타이밍 공격을 피하기 위해 상수 시간 비교를 사용한다
    if not expected or not secrets.compare_digest(expected, submitted or ""):
        raise HTTPException(status_code=403, detail="CSRF 검증 실패")


# ---------- 인증/권한 의존성 ----------

def get_optional_user(request: Request,
                      db: Session = Depends(get_db)) -> User | None:
    user_id = request.session.get("user_id")
    if not user_id:
        return None
    user = db.query(User).filter(User.id == user_id).first()
    # 세션 유지 중에 휴면 전환된 계정은 즉시 무효화한다
    if user and user.status != "active":
        request.session.clear()
        return None
    return user


def require_login(user: User | None = Depends(get_optional_user)) -> User:
    if user is None:
        raise HTTPException(status_code=401, detail="로그인이 필요하다")
    return user


def require_admin(user: User = Depends(require_login)) -> User:
    # 권한 검사는 반드시 서버측에서 수행한다
    if not user.is_admin:
        raise HTTPException(status_code=403, detail="관리자 권한이 필요하다")
    return user