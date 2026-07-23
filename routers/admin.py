from fastapi import APIRouter, Request, Form, Depends
from fastapi.responses import RedirectResponse
from sqlalchemy.orm import Session

from database import get_db
from models import User, Product, Report
from templating import render
from security import verify_csrf, require_admin

router = APIRouter(prefix="/admin")


@router.get("/users")
def users(request: Request,
          admin: User = Depends(require_admin),  # 서버측 관리자 권한 검증
          db: Session = Depends(get_db)):
    rows = db.query(User).order_by(User.created_at.desc()).limit(200).all()
    return render(request, "admin_users.html", {"user": admin, "rows": rows})


@router.post("/users/{user_id}/status")
def change_status(request: Request, user_id: str,
                  action: str = Form(...),
                  csrf_token: str = Form(...),
                  admin: User = Depends(require_admin),
                  db: Session = Depends(get_db)):
    verify_csrf(request, csrf_token)

    if action not in ("dormant", "active"):
        return render(request, "error.html",
                      {"user": admin, "message": "잘못된 요청이다."}, 400)

    target = db.query(User).filter(User.id == user_id).first()
    if not target:
        return render(request, "error.html",
                      {"user": admin, "message": "존재하지 않는 사용자다."}, 404)

    # 관리자 계정이 휴면 처리되면 플랫폼 관리가 불가능해지므로 차단한다
    if target.is_admin and action == "dormant":
        return render(request, "error.html",
                      {"user": admin, "message": "관리자 계정은 휴면 처리할 수 없다."}, 400)

    target.status = action
    if action == "active":
        target.failed_login = 0  # 잠금 해제 시 실패 횟수도 초기화한다
    db.commit()
    return RedirectResponse("/admin/users", status_code=303)


@router.get("/products")
def products(request: Request,
             admin: User = Depends(require_admin),
             db: Session = Depends(get_db)):
    rows = db.query(Product).order_by(Product.created_at.desc()).limit(200).all()
    sellers = {u.id: u.username for u in db.query(User).all()}
    return render(request, "admin_products.html",
                  {"user": admin, "rows": rows, "sellers": sellers})


@router.post("/products/{product_id}/status")
def change_product_status(request: Request, product_id: str,
                          action: str = Form(...),
                          csrf_token: str = Form(...),
                          admin: User = Depends(require_admin),
                          db: Session = Depends(get_db)):
    verify_csrf(request, csrf_token)

    if action not in ("blocked", "active"):
        return render(request, "error.html",
                      {"user": admin, "message": "잘못된 요청이다."}, 400)

    target = db.query(Product).filter(Product.id == product_id).first()
    if not target:
        return render(request, "error.html",
                      {"user": admin, "message": "존재하지 않는 상품이다."}, 404)

    target.status = action
    db.commit()
    return RedirectResponse("/admin/products", status_code=303)


@router.get("/reports")
def reports(request: Request,
            admin: User = Depends(require_admin),
            db: Session = Depends(get_db)):
    rows = db.query(Report).order_by(Report.created_at.desc()).limit(200).all()
    names = {u.id: u.username for u in db.query(User).all()}
    titles = {p.id: p.title for p in db.query(Product).all()}
    return render(request, "admin_reports.html",
                  {"user": admin, "rows": rows, "names": names, "titles": titles})