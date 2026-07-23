# Tiny Second-hand Shopping Platform

FastAPI 기반 중고거래 플랫폼이다. 회원 관리, 상품 거래, 실시간 채팅, 신고를 통한
악성 사용자 필터링, 사용자 간 송금 기능을 제공하며, 개발 전 과정에서 보안 약점이
발생하지 않도록 설계하였다.


## 구현 기능

| 요구사항 | 구현 내용 |
|---|---|
| 플랫폼 가입 | 회원가입, 로그인, 프로필 조회, 마이페이지(소개글·비밀번호 수정) |
| 상품 등록 및 조회 | 등록(이미지 포함), 목록, 상세, 내 상품 관리 |
| 사용자 간 소통 | 전체 실시간 채팅, 1:1 채팅 (WebSocket) |
| 악성 사용자 차단 | 사용자·상품 신고, 누적 3회 시 자동 차단 및 휴면 전환 |
| 사용자 간 송금 | 가상 잔액 기반 송금, 거래 내역 조회 |
| 상품 검색 | 상품명 키워드 검색 |
| 관리자 기능 | 사용자·상품·신고 관리 |


## 프로젝트 구조
```
tiny-market/
├── app.py            FastAPI 애플리케이션 및 미들웨어
├── database.py       DB 엔진 및 세션
├── models.py         데이터 모델 및 제약조건
├── security.py       인증, 권한, 입력 검증
├── templating.py     템플릿 렌더링 및 CSRF 전역 함수
├── init_db.py        DB 초기화 및 관리자 계정 생성
├── seed_data.py      샘플 데이터 생성 (개발용)
├── routers/          기능별 라우터
│   ├── auth.py         회원가입, 로그인, 마이페이지
│   ├── products.py     상품 등록·조회·삭제·검색
│   ├── transfer.py     송금
│   ├── reports.py      신고 및 자동 차단·휴면
│   ├── admin.py        관리자
│   └── chat.py         실시간 채팅 (WebSocket)
├── templates/        Jinja2 템플릿
├── static/uploads/   상품 이미지 저장 경로
├── requirements.txt
├── .env.example
└── README.md
```


## 요구 환경

- Python 3.12 이상
- 운영체제 무관 (Windows 11에서 개발 및 검증)


## 설치 및 실행

```bash
git clone https://github.com/mossvana/secure-coding.git
cd tiny-market

python -m venv venv
# Windows
venv\Scripts\activate
# macOS / Linux
source venv/bin/activate

pip install -r requirements.txt
```

환경 변수 파일을 생성한다.

```bash
cp .env.example .env
```

`.env`의 `SECRET_KEY`를 임의의 값으로 변경한다. 아래 명령으로 생성할 수 있다.

```bash
python -c "import secrets; print(secrets.token_urlsafe(48))"
```

데이터베이스를 초기화하고 서버를 실행한다.

```bash
python init_db.py
uvicorn app:app --reload
```

브라우저에서 `http://127.0.0.1:8000` 으로 접속한다.

### 샘플 데이터 (선택)

기능 확인을 위한 샘플 데이터를 생성할 수 있다.

```bash
python seed_data.py
```

생성되는 계정은 `alice`, `bob`, `carol`, `dave`, `eve`이며 공통 비밀번호는
`Test1234!`이다. `기계식 키보드` 상품과 `eve` 계정은 신고 누적으로 각각 차단·휴면
상태로 생성된다. 이 스크립트는 개발 및 검증 목적으로만 사용하며 운영 환경에서는
실행하지 않는다.


## 기본 계정

| 구분 | 사용자명 | 비밀번호 |
|---|---|---|
| 관리자 | admin | admin1234! |

관리자 비밀번호는 `.env`의 `ADMIN_PASSWORD`로 변경할 수 있다. 회원가입 시 모든
사용자에게 초기 잔액 1,000,000원이 지급된다.


## 적용한 보안 조치

| 항목 | 조치 |
|---|---|
| 비밀번호 저장 | bcrypt 해시 및 자동 솔트 적용 |
| SQL Injection | ORM 파라미터 바인딩, LIKE 와일드카드 이스케이프 |
| XSS | Jinja2 autoescape, 클라이언트 렌더링 시 textContent 사용 |
| CSRF | 세션 기반 토큰을 모든 상태 변경 요청에 검증 |
| 세션 관리 | HttpOnly, SameSite=Lax, 1시간 만료, 로그인 시 세션 재발급 |
| 접근 제어 | 라우트 단위 인증·권한 의존성, 리소스 소유자 검증 |
| 무차별 대입 | 로그인 5회 실패 시 계정 잠금 |
| 파일 업로드 | 확장자·파일 시그니처·크기 검증, 임의 파일명 생성 |
| 송금 동시성 | 조건부 UPDATE와 트랜잭션으로 원자성 보장 |
| 중복 신고 | UNIQUE 제약으로 동일 대상 반복 신고 차단 |
| 정보 노출 | API 문서 비활성화, 오류 메시지 정제 |
| 시크릿 관리 | 환경 변수 분리, 미설정 시 기동 중단 |

상세 분석은 개발 보고서를 참고한다.


## 프로젝트 구조

```
app.py            FastAPI 애플리케이션 및 미들웨어
database.py       DB 엔진 및 세션
models.py         데이터 모델 및 제약조건
security.py       인증, 권한, 입력 검증
init_db.py        DB 초기화
seed_data.py      샘플 데이터 생성 (개발용)
routers/          기능별 라우터
templates/        Jinja2 템플릿
tests/            테스트 코드
```