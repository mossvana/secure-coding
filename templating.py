from fastapi.templating import Jinja2Templates
from security import get_csrf_token

templates = Jinja2Templates(directory="templates")

# 모든 템플릿에서 csrf_token()을 호출할 수 있도록 전역 함수로 등록한다
templates.env.globals["csrf_token"] = get_csrf_token


def render(request, name: str, ctx: dict, status: int = 200):
    return templates.TemplateResponse(request, name, ctx, status_code=status)