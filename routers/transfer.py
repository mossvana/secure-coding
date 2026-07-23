from typing import Optional

from fastapi import APIRouter, Request, Form, Depends
from fastapi.responses import RedirectResponse
from sqlalchemy import update, or_
from sqlalchemy.orm import Session

from database import get_db
from models import User, Transaction
from templating import render
from security import verify_csrf, require_login

router = APIRouter()

MAX_TRANSFER = 100_000_000  # 1회 송금 한도(원)


def build_context(db: Session, user: User, **extra):
    """송금 페이지에 필요한 잔액과 거래 내역을 구성한다."""
    history = (db.query(Transaction)
               .filter(or_(Transaction.sender_id == user.id,
                           Transaction.receiver_id == user.id))
               .order_by(Transaction.created_at.desc())
               .limit(30).all())

    # 거래 내역에 표시할 상대방 이름을 한 번에 조회한다
    ids = {t.sender_id for t in history} | {t.receiver_id for t in history}
    names = {u.id: u.username
             for u in db.query(User).filter(User.id.in_(ids)).all()}

    ctx = {"user": user, "history": history, "names": names}
    ctx.update(extra)
    return ctx


@router.get("/transfer")
def transfer_form(request: Request, receiver: str = "", amount: str = "",
                  user: User = Depends(require_login),
                  db: Session = Depends(get_db)):
    return render(request, "transfer.html",
                  build_context(db, user, receiver=receiver, amount=amount))


@router.post("/transfer")
def transfer(request: Request,
             receiver_name: str = Form(...),
             amount: int = Form(...),
             memo: str = Form(""),
             csrf_token: str = Form(...),
             user: User = Depends(require_login),
             db: Session = Depends(get_db)):
    verify_csrf(request, csrf_token)

    def fail(msg: str):
        return render(request, "transfer.html",
                      build_context(db, user, error=msg), 400)

    # 서버측 금액 검증: 음수와 0을 차단하지 않으면
    # 역방향 송금으로 타인의 잔액을 탈취할 수 있다
    if amount <= 0:     
        return fail("송금 금액은 1원 이상이어야 한다.")
    if amount > MAX_TRANSFER:
        return fail("1회 송금 한도를 초과하였다.")
    if len(memo) > 200:
        return fail("메모는 200자 이하여야 한다.")

    receiver = db.query(User).filter(User.username == receiver_name).first()
    if not receiver:
        return fail("받는 사람을 찾을 수 없다.")
    if receiver.id == user.id:
        return fail("자기 자신에게는 송금할 수 없다.")
    if receiver.status != "active":
        return fail("휴면 상태의 계정으로는 송금할 수 없다.")

    try:
        # 잔액 확인과 차감을 하나의 조건부 UPDATE로 수행하여
        # 동시 요청 시 잔액이 음수가 되는 것을 방지한다.
        # rowcount가 0이면 조건 불충족, 즉 잔액이 부족했다는 의미이다
        result = db.execute(
            update(User)
            .where(User.id == user.id, User.balance >= amount)
            .values(balance=User.balance - amount)
        )
        if result.rowcount == 0:
            db.rollback()
            return fail("잔액이 부족하다.")

        db.execute(
            update(User)
            .where(User.id == receiver.id)
            .values(balance=User.balance + amount)
        )
        db.add(Transaction(sender_id=user.id, receiver_id=receiver.id,
                           amount=amount, memo=memo))
        db.commit()
    except Exception:
        # 어느 한 단계라도 실패하면 전체를 되돌려 잔액 불일치를 방지한다
        db.rollback()
        raise

    return RedirectResponse("/transfer", status_code=303)