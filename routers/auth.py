from fastapi import APIRouter, Request, Form, Depends
from fastapi.responses import RedirectResponse
from sqlalchemy.orm import Session

from database import get_db
from models import User
from templating import templates
from security import (
    hash_password, verify_password, validate_username, validate_password,
    verify_csrf, get_optional_user, require_login, MAX_FAILED_LOGIN,
)

from templating import render

router = APIRouter()

# 계정 존재 여부가 노출되지 않도록 실패 메시지를 하나로 통일한다
LOGIN_FAIL_MSG = "아이디 또는 비밀번호가 올바르지 않습니다."


@router.get("/register")
def register_form(request: Request):
    return render(request, "register.html", {"user": None})


@router.post("/register")
def register(request: Request,
             username: str = Form(...),
             password: str = Form(...),
             csrf_token: str = Form(...),
             db: Session = Depends(get_db)):
    verify_csrf(request, csrf_token)

    # 클라이언트 검증은 우회 가능하므로 서버에서 다시 검증한다
    for err in (validate_username(username), validate_password(password)):
        if err:
            return render(request, "register.html",
                          {"user": None, "error": err}, 400)

    if db.query(User).filter(User.username == username).first():
        return render(request, "register.html",
                      {"user": None, "error": "이미 사용 중인 사용자명이다."}, 400)

    db.add(User(username=username, password_hash=hash_password(password)))
    return RedirectResponse("/login", status_code=303)


@router.get("/login")
def login_form(request: Request):
    return render(request, "login.html", {"user": None})


@router.post("/login")
def login(request: Request,
          username: str = Form(...),
          password: str = Form(...),
          csrf_token: str = Form(...),
          db: Session = Depends(get_db)):
    verify_csrf(request, csrf_token)

    user = db.query(User).filter(User.username == username).first()

    if not user or not verify_password(password, user.password_hash):
        if user:
            user.failed_login += 1
            db.commit()
        return render(request, "login.html",
                      {"user": None, "error": LOGIN_FAIL_MSG}, 401)

    # 무차별 대입 공격 방어
    if user.failed_login >= MAX_FAILED_LOGIN:
        return render(request, "login.html",
                      {"user": None,
                       "error": "로그인 시도 횟수를 초과하였습니다. 관리자에게 문의하십시오."},
                      403)

    # 신고 누적으로 휴면 전환된 계정은 로그인을 거부한다
    if user.status == "dormant":
        return render(request, "login.html",
                      {"user": None, "error": "휴면 상태의 계정입니다."}, 403)

    user.failed_login = 0
    db.commit()

    request.session.clear()  # 세션 고정 공격 방어: 기존 세션 폐기 후 재발급
    request.session["user_id"] = user.id
    return RedirectResponse("/", status_code=303)


@router.get("/logout")
def logout(request: Request):
    request.session.clear()
    return RedirectResponse("/", status_code=303)


@router.get("/mypage")
def mypage(request: Request, user: User = Depends(require_login)):
    return render(request, "mypage.html", {"user": user})


@router.post("/mypage/bio")
def update_bio(request: Request,
               bio: str = Form(""),
               csrf_token: str = Form(...),
               user: User = Depends(require_login),
               db: Session = Depends(get_db)):
    verify_csrf(request, csrf_token)

    if len(bio) > 500:
        return render(request, "mypage.html",
                      {"user": user, "error": "소개글은 500자 이하여야 한다."}, 400)

    user.bio = bio
    db.commit()
    return RedirectResponse("/mypage", status_code=303)


@router.post("/mypage/password")
def update_password(request: Request,
                    current_pw: str = Form(...),
                    new_pw: str = Form(...),
                    csrf_token: str = Form(...),
                    user: User = Depends(require_login),
                    db: Session = Depends(get_db)):
    verify_csrf(request, csrf_token)

    # 세션 탈취 시 비밀번호가 변경되는 것을 막기 위해 현재 비밀번호를 재확인한다
    if not verify_password(current_pw, user.password_hash):
        return render(request, "mypage.html",
                      {"user": user, "error": "현재 비밀번호가 올바르지 않다."}, 400)

    err = validate_password(new_pw)
    if err:
        return render(request, "mypage.html", {"user": user, "error": err}, 400)

    user.password_hash = hash_password(new_pw)
    db.commit()

    request.session.clear()  # 비밀번호 변경 후 모든 세션 무효화
    return RedirectResponse("/login", status_code=303)


@router.get("/user/{user_id}")
def profile(request: Request, user_id: str,
            db: Session = Depends(get_db),
            me: User | None = Depends(get_optional_user)):
    target = db.query(User).filter(User.id == user_id).first()
    if not target:
        return render(request, "error.html",
                      {"user": me, "message": "존재하지 않는 사용자다."}, 404)
    return render(request, "profile.html", {"user": me, "target": target})