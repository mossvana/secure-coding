"""개발 및 테스트용 샘플 데이터를 생성하는 스크립트.
운영 환경에서는 사용하지 않는다."""
import sys
from datetime import datetime, timedelta

from database import engine, Base, SessionLocal
from models import User, Product, Report, Message, Transaction
from security import hash_password

SAMPLE_PW = "Test1234!"  # 샘플 계정 공통 비밀번호


def seed():
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()

    if db.query(User).filter(User.username == "alice").first():
        print("샘플 데이터가 이미 존재한다. 초기화하려면 market.db를 삭제한 뒤 다시 실행하십시오.")
        db.close()
        return

    # ---------- 사용자 ----------
    users = {}
    profiles = [
        ("alice", "책과 전자기기를 주로 거래한다."),
        ("bob", "생활용품 위주로 판매한다."),
        ("carol", "취미용품을 정리 중이다."),
        ("dave", "구매 위주 이용자다."),
        ("eve", "신고 테스트 대상 계정이다."),
    ]
    for name, bio in profiles:
        u = User(username=name, password_hash=hash_password(SAMPLE_PW), bio=bio)
        db.add(u)
        users[name] = u
    db.commit()

    # ---------- 상품 ----------
    items = [
        ("alice", "중고 노트북", "3년 사용한 노트북이다. 배터리는 교체하였다.", 450000),
        ("alice", "전공 서적 일괄", "컴퓨터구조, 운영체제 교재를 함께 판매한다.", 30000),
        ("alice", "기계식 키보드", "적축이며 사용감이 있다.", 55000),
        ("bob", "전기 포트", "1년 사용하였고 작동에 문제가 없다.", 12000),
        ("bob", "책상 스탠드", "밝기 조절이 가능한 LED 스탠드다.", 18000),
        ("carol", "자전거 헬멧", "몇 번 착용하지 않은 상태다.", 25000),
        ("carol", "캠핑 의자", "접이식이며 수납 가방을 포함한다.", 40000),
    ]
    products = {}
    for seller, title, desc, price in items:
        p = Product(title=title, description=desc, price=price,
                    seller_id=users[seller].id)
        db.add(p)
        products[title] = p
    db.commit()

    # ---------- 신고 ----------
    # "전기 포트"는 신고 2회 누적 상태로 두어,
    # 1회 더 신고하면 자동 차단되는 과정을 확인할 수 있도록 한다
    pending = products["전기 포트"]
    for reporter, reason in [
        ("alice", "상품 설명과 실제 상태가 다르다고 판단된다."),
        ("carol", "동일 상품을 중복 등록한 것으로 보인다."),
    ]:
        db.add(Report(reporter_id=users[reporter].id, target_type="product",
                      target_id=pending.id, reason=reason))

    # "기계식 키보드"는 신고 3회를 누적시켜 처음부터 차단 상태로 만든다.
    blocked = products["기계식 키보드"]
    for reporter, reason in [
        ("bob", "허위 매물로 의심된다."),
        ("carol", "다른 곳에서 판매 중인 상품과 동일하다."),
        ("dave", "연락이 되지 않는다."),
    ]:
        db.add(Report(reporter_id=users[reporter].id, target_type="product",
                      target_id=blocked.id, reason=reason))
    blocked.status = "blocked"  # 임계값 도달로 차단된 상태를 직접 반영한다

    # "eve"는 신고 3회를 누적시켜 처음부터 휴면 상태로 만든다
    dormant_user = users["eve"]
    for reporter, reason in [
        ("alice", "거래 의사 없이 반복적으로 연락한다."),
        ("bob", "부적절한 메시지를 반복 전송한다."),
        ("carol", "허위 정보로 거래를 유도한다."),
    ]:
        db.add(Report(reporter_id=users[reporter].id, target_type="user",
                      target_id=dormant_user.id, reason=reason))
    dormant_user.status = "dormant"  # 임계값 도달로 휴면된 상태를 직접 반영한다

    db.commit()

    # ---------- 전체 채팅 기록 ----------
    now = datetime.utcnow()
    chats = [
        ("alice", "안녕하세요. 노트북 관련 문의는 채팅으로 주십시오."),
        ("bob", "전기 포트 아직 판매 중입니다."),
        ("carol", "캠핑 의자 직거래 가능합니다."),
        ("dave", "책상 스탠드 구매 희망합니다."),
    ]
    for i, (sender, content) in enumerate(chats):
        db.add(Message(room_id="global", sender_id=users[sender].id,
                       content=content,
                       created_at=now - timedelta(minutes=len(chats) - i)))

    # ---------- 거래 내역 ----------
    # 잔액을 직접 수정하지 않고 실제 송금과 동일한 방식으로 반영한다
    for sender, receiver, amount, memo in [
        ("dave", "bob", 18000, "책상 스탠드 결제"),
        ("dave", "carol", 25000, "자전거 헬멧 결제"),
    ]:
        users[sender].balance -= amount
        users[receiver].balance += amount
        db.add(Transaction(sender_id=users[sender].id,
                           receiver_id=users[receiver].id,
                           amount=amount, memo=memo))
    db.commit()
    db.close()

    print("샘플 데이터 생성 완료")
    print(f"  사용자 {len(profiles)}명 (공통 비밀번호: {SAMPLE_PW})")
    print(f"  상품 {len(items)}건, 채팅 {len(chats)}건, 거래 2건")
    print("  '전기 포트'는 신고 2회 누적 (1회 더 신고 시 자동 차단)")
    print("  '기계식 키보드'는 신고 3회로 차단됨")
    print("  'eve'는 신고 3회로 휴면 처리됨")


if __name__ == "__main__":
    if "--force" not in sys.argv and input("샘플 데이터를 생성하겠습니까? (y/N) ").lower() != "y":
        sys.exit(0)
    seed()