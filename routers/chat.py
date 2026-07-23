import time
from collections import defaultdict, deque
from typing import Optional

from fastapi import APIRouter, Request, Depends, WebSocket, WebSocketDisconnect
from sqlalchemy.orm import Session

from database import get_db, SessionLocal
from models import User, Message
from templating import render
from security import require_login

router = APIRouter()

MAX_MESSAGE_LEN = 500
RATE_LIMIT_COUNT = 5      # 지정한 시간 동안 허용되는 최대 메시지 수
RATE_LIMIT_WINDOW = 3.0   # 초


def dm_room_id(a: str, b: str) -> str:
    """두 사용자가 항상 동일한 방으로 연결되도록 ID를 정렬하여 결합한다."""
    return "dm:" + ":".join(sorted([a, b]))


def can_access(room_id: str, user_id: str) -> bool:
    """요청한 방에 접근할 권한이 있는지 서버에서 검증한다."""
    if room_id == "global":
        return True
    if room_id.startswith("dm:"):
        # 본인 ID가 포함된 1:1 방에만 접근할 수 있다
        return user_id in room_id.split(":")[1:]
    return False


class ConnectionManager:
    def __init__(self):
        self.rooms: dict[str, list[WebSocket]] = defaultdict(list)

    async def connect(self, room: str, ws: WebSocket):
        await ws.accept()
        self.rooms[room].append(ws)

    def disconnect(self, room: str, ws: WebSocket):
        if ws in self.rooms[room]:
            self.rooms[room].remove(ws)

    async def broadcast(self, room: str, payload: dict):
        for ws in list(self.rooms[room]):
            try:
                await ws.send_json(payload)
            except Exception:
                self.disconnect(room, ws)


manager = ConnectionManager()
# 사용자별 최근 전송 시각을 기록하여 스팸을 제한한다
sent_times: dict[str, deque] = defaultdict(lambda: deque(maxlen=RATE_LIMIT_COUNT))


def rate_limited(user_id: str) -> bool:
    now = time.monotonic()
    times = sent_times[user_id]
    if len(times) == RATE_LIMIT_COUNT and now - times[0] < RATE_LIMIT_WINDOW:
        return True
    times.append(now)
    return False


# ---------- 페이지 ----------

@router.get("/chat")
def chat_global(request: Request,
                user: User = Depends(require_login),
                db: Session = Depends(get_db)):
    history = (db.query(Message).filter(Message.room_id == "global")
               .order_by(Message.created_at.desc()).limit(50).all())
    history.reverse()
    names = {u.id: u.username for u in db.query(User).all()}
    partners = (db.query(User)
                .filter(User.id != user.id, User.status == "active")
                .limit(100).all())

    return render(request, "chat.html",
                  {"user": user, "room_id": "global", "title": "전체 채팅",
                   "history": history, "names": names, "partners": partners})


@router.get("/chat/dm/{other_id}")
def chat_dm(request: Request, other_id: str,
            user: User = Depends(require_login),
            db: Session = Depends(get_db)):
    other = db.query(User).filter(User.id == other_id).first()
    if not other or other.id == user.id:
        return render(request, "error.html",
                      {"user": user, "message": "대화 상대를 찾을 수 없다."}, 404)

    room = dm_room_id(user.id, other.id)
    history = (db.query(Message).filter(Message.room_id == room)
               .order_by(Message.created_at.desc()).limit(50).all())
    history.reverse()
    names = {user.id: user.username, other.id: other.username}

    return render(request, "chat.html",
                  {"user": user, "room_id": room,
                   "title": f"{other.username} 님과의 대화",
                   "history": history, "names": names, "partners": []})


# ---------- WebSocket ----------

@router.websocket("/ws/{room_id}")
async def ws_endpoint(websocket: WebSocket, room_id: str):
    # 연결 시점에 세션을 확인하여 인증되지 않은 접속을 차단한다
    user_id = websocket.session.get("user_id")
    if not user_id:
        await websocket.close(code=4401)
        return

    db = SessionLocal()
    try:
        user = db.query(User).filter(User.id == user_id).first()
        if not user or user.status != "active":
            await websocket.close(code=4403)
            return
        # 타인의 1:1 대화방을 구독하는 것을 방지한다
        if not can_access(room_id, user.id):
            await websocket.close(code=4403)
            return
        username = user.username
    finally:
        db.close()

    await manager.connect(room_id, websocket)
    try:
        while True:
            raw = await websocket.receive_text()
            content = raw.strip()

            # 클라이언트에서 보낸 데이터의 형식과 길이를 서버에서 검증한다
            if not content or len(content) > MAX_MESSAGE_LEN:
                continue
            if rate_limited(user_id):
                await websocket.send_json(
                    {"system": "메시지를 너무 빠르게 전송하고 있다."})
                continue

            db = SessionLocal()
            try:
                db.add(Message(room_id=room_id, sender_id=user_id,
                               content=content))
                db.commit()
            finally:
                db.close()

            await manager.broadcast(room_id,
                                    {"sender": username, "content": content})
    except WebSocketDisconnect:
        manager.disconnect(room_id, websocket)
    except Exception:
        manager.disconnect(room_id, websocket)