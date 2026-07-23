from typing import Optional

from fastapi import APIRouter, Request, Form, Depends
from fastapi.responses import RedirectResponse
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from database import get_db
from models import User, Product, Report
from templating import render
from security import verify_csrf, require_login

router = APIRouter()

REPORT_THRESHOLD = 3  # 이 횟수 이상 신고되면 자동으로 차단/휴면 처리된다


def resolve_target(db: Session, target_type: str, target_id: str):
    """신고 대상의 존재 여부를 확인하고 표시용 이름을 함께 반환한다."""
    if target_type == "user":
        obj = db.query(User).filter(User.id == target_id).first()
        return obj, (obj.username if obj else None)
    if target_type == "product":
        obj = db.query(Product).filter(Product.id == target_id).first()
        return obj, (obj.title if obj else None)
    return None, None


@router.get("/report")
def report_form(request: Request, target_type: str = "", target_id: str = "",
                user: User = Depends(require_login),
                db: Session = Depends(get_db)):
    # 대상 유형은 허용된 값만 받는다
    if target_type not in ("user", "product"):
        return render(request, "error.html",
                      {"user": user, "message": "잘못된 신고 대상이다."}, 400)

    target, name = resolve_target(db, target_type, target_id)
    if not target:
        return render(request, "error.html",
                      {"user": user, "message": "존재하지 않는 대상이다."}, 404)

    return render(request, "report.html",
                  {"user": user, "target_type": target_type,
                   "target_id": target_id, "target_name": name})


@router.post("/report")
def create_report(request: Request,
                  target_type: str = Form(...),
                  target_id: str = Form(...),
                  reason: str = Form(...),
                  csrf_token: str = Form(...),
                  user: User = Depends(require_login),
                  db: Session = Depends(get_db)):
    verify_csrf(request, csrf_token)

    if target_type not in ("user", "product"):
        return render(request, "error.html",
                      {"user": user, "message": "잘못된 신고 대상이다."}, 400)

    target, name = resolve_target(db, target_type, target_id)
    if not target:
        return render(request, "error.html",
                      {"user": user, "message": "존재하지 않는 대상이다."}, 404)

    ctx = {"user": user, "target_type": target_type,
           "target_id": target_id, "target_name": name}

    # 신고 사유는 필수이며 길이를 제한한다
    reason = reason.strip()
    if not 5 <= len(reason) <= 500:
        return render(request, "report.html",
                      {**ctx, "error": "신고 사유는 5~500자로 입력해야 한다."}, 400)

    # 자기 자신 및 본인 상품에 대한 신고를 차단한다
    if target_type == "user" and target.id == user.id:
        return render(request, "report.html",
                      {**ctx, "error": "자기 자신은 신고할 수 없다."}, 400)
    if target_type == "product" and target.seller_id == user.id:
        return render(request, "report.html",
                      {**ctx, "error": "본인이 등록한 상품은 신고할 수 없다."}, 400)

    db.add(Report(reporter_id=user.id, target_type=target_type,
                  target_id=target_id, reason=reason))
    try:
        db.commit()
    except IntegrityError:
        # UNIQUE 제약 위반은 이미 신고한 대상이라는 의미이다.
        # 반복 신고로 임계값을 인위적으로 넘기는 것을 방지한다
        db.rollback()
        return render(request, "report.html",
                      {**ctx, "error": "이미 신고한 대상이다."}, 400)

    apply_threshold(db, target_type, target_id)
    return render(request, "report_done.html", ctx)


def apply_threshold(db: Session, target_type: str, target_id: str):
    """누적 신고 수가 임계값을 넘으면 자동으로 차단 또는 휴면 처리한다."""
    count = (db.query(Report)
             .filter(Report.target_type == target_type,
                     Report.target_id == target_id)
             .count())
    if count < REPORT_THRESHOLD:
        return

    if target_type == "user":
        target = db.query(User).filter(User.id == target_id).first()
        # 관리자 계정이 휴면 처리되면 플랫폼 관리가 불가능해지므로 제외한다
        if target and not target.is_admin:
            target.status = "dormant"
    else:
        target = db.query(Product).filter(Product.id == target_id).first()
        if target:
            target.status = "blocked"

    db.commit()