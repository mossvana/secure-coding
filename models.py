import uuid
from datetime import datetime
from sqlalchemy import (
    Column, String, Integer, Text, DateTime,
    ForeignKey, CheckConstraint, UniqueConstraint,
)
from database import Base

INITIAL_BALANCE = 1_000_000  # 회원가입 시 지급되는 초기 잔액(원)


def new_id() -> str:
    return str(uuid.uuid4())


class User(Base):
    __tablename__ = "users"

    id = Column(String, primary_key=True, default=new_id)
    username = Column(String(20), unique=True, nullable=False, index=True)
    password_hash = Column(String, nullable=False)
    bio = Column(Text, default="")
    balance = Column(Integer, nullable=False, default=INITIAL_BALANCE)
    status = Column(String, nullable=False, default="active")  # active | dormant
    is_admin = Column(Integer, nullable=False, default=0)
    failed_login = Column(Integer, nullable=False, default=0)
    created_at = Column(DateTime, default=datetime.utcnow)

    __table_args__ = (
        # 애플리케이션 로직이 실패하더라도 잔액이 음수가 되는 것을 DB가 차단한다
        CheckConstraint("balance >= 0", name="ck_balance_non_negative"),
        CheckConstraint("status IN ('active','dormant')", name="ck_user_status"),
    )


class Product(Base):
    __tablename__ = "products"

    id = Column(String, primary_key=True, default=new_id)
    title = Column(String(100), nullable=False)
    description = Column(Text, nullable=False, default="")
    price = Column(Integer, nullable=False)
    image_path = Column(String, nullable=True)
    seller_id = Column(String, ForeignKey("users.id", ondelete="CASCADE"),
                       nullable=False)
    status = Column(String, nullable=False, default="active")  # active | blocked
    created_at = Column(DateTime, default=datetime.utcnow)

    __table_args__ = (
        CheckConstraint("price > 0", name="ck_price_positive"),
        CheckConstraint("status IN ('active','blocked')", name="ck_product_status"),
    )


class Report(Base):
    __tablename__ = "reports"

    id = Column(String, primary_key=True, default=new_id)
    reporter_id = Column(String, ForeignKey("users.id", ondelete="CASCADE"),
                         nullable=False)
    target_type = Column(String, nullable=False)  # user | product
    target_id = Column(String, nullable=False)
    reason = Column(Text, nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow)

    __table_args__ = (
        # 동일 사용자가 동일 대상을 반복 신고하여
        # 임계값을 인위적으로 넘기는 것을 방지한다
        UniqueConstraint("reporter_id", "target_type", "target_id",
                         name="uq_report_once"),
        CheckConstraint("target_type IN ('user','product')",
                        name="ck_report_target_type"),
    )


class Message(Base):
    __tablename__ = "messages"

    id = Column(String, primary_key=True, default=new_id)
    room_id = Column(String, nullable=False, index=True)  # global | dm:{id}:{id}
    sender_id = Column(String, ForeignKey("users.id", ondelete="CASCADE"),
                       nullable=False)
    content = Column(Text, nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow)


class Transaction(Base):
    __tablename__ = "transactions"

    id = Column(String, primary_key=True, default=new_id)
    sender_id = Column(String, ForeignKey("users.id", ondelete="RESTRICT"),
                       nullable=False)
    receiver_id = Column(String, ForeignKey("users.id", ondelete="RESTRICT"),
                         nullable=False)
    amount = Column(Integer, nullable=False)
    product_id = Column(String, ForeignKey("products.id", ondelete="SET NULL"),
                        nullable=True)
    memo = Column(String(200), default="")
    created_at = Column(DateTime, default=datetime.utcnow)

    __table_args__ = (
        CheckConstraint("amount > 0", name="ck_amount_positive"),
        CheckConstraint("sender_id != receiver_id", name="ck_no_self_transfer"),
    )