import os
from dotenv import load_dotenv
from fastapi import FastAPI, Request
from fastapi.staticfiles import StaticFiles
from fastapi.responses import HTMLResponse
from fastapi.exceptions import HTTPException
from starlette.middleware.sessions import SessionMiddleware

from templating import templates
from routers import auth, products, transfer, reports, admin, chat

load_dotenv()

app = FastAPI(docs_url=None, redoc_url=None)

app.add_middleware(
    SessionMiddleware,
    secret_key=os.environ["SECRET_KEY"],
    session_cookie="session",
    max_age=60 * 60,
    https_only=False,
    same_site="lax",
)

app.mount("/static", StaticFiles(directory="static"), name="static")

app.include_router(auth.router)
app.include_router(products.router)
app.include_router(transfer.router)
app.include_router(reports.router)
app.include_router(admin.router)
app.include_router(chat.router)


@app.exception_handler(HTTPException)
def http_exception_handler(request: Request, exc: HTTPException):
    return templates.TemplateResponse(
        request, "error.html",
        {"message": exc.detail, "user": None},
        status_code=exc.status_code,
    )


@app.exception_handler(Exception)
def server_error_handler(request: Request, exc: Exception):
    return HTMLResponse("<h1>서버 오류가 발생하였습니다.</h1>", status_code=500)