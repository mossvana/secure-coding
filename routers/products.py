import os
import secrets
from typing import Optional

from fastapi import APIRouter, Request, Form, Depends, UploadFile, File
from fastapi.responses import RedirectResponse
from sqlalchemy.orm import Session

from database import get_db
from models import User, Product
from templating import render
from security import verify_csrf, get_optional_user, require_login

router = APIRouter()

UPLOAD_DIR = "static/uploads"
MAX_IMAGE_SIZE = 2 * 1024 * 1024  # 2MB

# 확장자만으로는 위조가 가능하므로 파일 시그니처(magic bytes)도 함께 검증한다
ALLOWED_IMAGES = {
    ".jpg": b"\xff\xd8\xff",
    ".jpeg": b"\xff\xd8\xff",
    ".png": b"\x89PNG\r\n\x1a\n",
    ".gif": b"GIF8",
}


def save_image(upload: Optional[UploadFile]) -> Optional[str]:
    """업로드 이미지를 검증 후 저장하고 저장 경로를 반환한다."""
    if not upload or not upload.filename:
        return None

    ext = os.path.splitext(upload.filename)[1].lower()
    if ext not in ALLOWED_IMAGES:
        raise ValueError("jpg, png, gif 형식의 이미지만 업로드할 수 있다.")

    content = upload.file.read(MAX_IMAGE_SIZE + 1)
    if len(content) > MAX_IMAGE_SIZE:
        raise ValueError("이미지 크기는 2MB 이하여야 한다.")
    if not content.startswith(ALLOWED_IMAGES[ext]):
        raise ValueError("파일 내용이 이미지 형식과 일치하지 않는다.")

    # 원본 파일명을 사용하면 경로 조작이나 기존 파일 덮어쓰기가 가능하므로
    # 임의의 이름을 새로 생성한다
    filename = secrets.token_hex(16) + ext
    with open(os.path.join(UPLOAD_DIR, filename), "wb") as f:
        f.write(content)

    return f"/static/uploads/{filename}"


def escape_like(term: str) -> str:
    """LIKE 패턴에서 와일드카드 문자가 그대로 동작하지 않도록 이스케이프한다."""
    return term.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


# ---------- 목록 및 검색 ----------

@router.get("/")
def index(request: Request, q: str = "",
          db: Session = Depends(get_db),
          user: Optional[User] = Depends(get_optional_user)):
    query = db.query(Product).filter(Product.status == "active")

    if q:
        if len(q) > 50:
            q = q[:50]
        pattern = f"%{escape_like(q)}%"
        query = query.filter(Product.title.like(pattern, escape="\\"))

    products = query.order_by(Product.created_at.desc()).limit(100).all()
    return render(request, "index.html",
                  {"user": user, "products": products, "q": q})


# ---------- 등록 ----------

@router.get("/product/new")
def new_form(request: Request, user: User = Depends(require_login)):
    return render(request, "product_new.html", {"user": user})


@router.post("/product/new")
def create(request: Request,
           title: str = Form(...),
           description: str = Form(""),
           price: int = Form(...),
           image: Optional[UploadFile] = File(None),
           csrf_token: str = Form(...),
           user: User = Depends(require_login),
           db: Session = Depends(get_db)):
    verify_csrf(request, csrf_token)

    # 클라이언트 검증은 우회 가능하므로 서버에서 다시 검증한다
    if not 1 <= len(title) <= 100:
        return render(request, "product_new.html",
                      {"user": user, "error": "상품명은 1~100자여야 한다."}, 400)
    if len(description) > 2000:
        return render(request, "product_new.html",
                      {"user": user, "error": "상품 설명은 2000자 이하여야 한다."}, 400)
    if not 1 <= price <= 1_000_000_000:
        return render(request, "product_new.html",
                      {"user": user, "error": "가격은 1원 이상이어야 한다."}, 400)

    try:
        image_path = save_image(image)
    except ValueError as e:
        return render(request, "product_new.html",
                      {"user": user, "error": str(e)}, 400)

    product = Product(title=title, description=description, price=price,
                      image_path=image_path, seller_id=user.id)
    db.add(product)
    db.commit()
    return RedirectResponse(f"/product/{product.id}", status_code=303)


# ---------- 상세 ----------

@router.get("/product/{product_id}")
def detail(request: Request, product_id: str,
           db: Session = Depends(get_db),
           user: Optional[User] = Depends(get_optional_user)):
    product = db.query(Product).filter(Product.id == product_id).first()
    if not product:
        return render(request, "error.html",
                      {"user": user, "message": "존재하지 않는 상품이다."}, 404)

    # 차단된 상품은 판매자 본인과 관리자만 열람할 수 있다
    is_privileged = user and (user.id == product.seller_id or user.is_admin)
    if product.status == "blocked" and not is_privileged:
        return render(request, "error.html",
                      {"user": user, "message": "차단된 상품이다."}, 403)

    seller = db.query(User).filter(User.id == product.seller_id).first()
    return render(request, "product_detail.html",
                  {"user": user, "product": product, "seller": seller})


# ---------- 삭제 ----------

@router.post("/product/{product_id}/delete")
def delete(request: Request, product_id: str,
           csrf_token: str = Form(...),
           user: User = Depends(require_login),
           db: Session = Depends(get_db)):
    verify_csrf(request, csrf_token)

    product = db.query(Product).filter(Product.id == product_id).first()
    if not product:
        return render(request, "error.html",
                      {"user": user, "message": "존재하지 않는 상품이다."}, 404)

    # 소유자 검증: 다른 사용자의 상품을 삭제할 수 없도록 서버측에서 확인한다
    if product.seller_id != user.id and not user.is_admin:
        return render(request, "error.html",
                      {"user": user, "message": "삭제 권한이 없다."}, 403)

    db.delete(product)
    db.commit()
    return RedirectResponse("/", status_code=303)


# ---------- 내 상품 관리 ----------

@router.get("/my/products")
def my_products(request: Request,
                user: User = Depends(require_login),
                db: Session = Depends(get_db)):
    products = (db.query(Product)
                .filter(Product.seller_id == user.id)
                .order_by(Product.created_at.desc()).all())
    return render(request, "my_products.html",
                  {"user": user, "products": products})