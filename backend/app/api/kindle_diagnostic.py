from datetime import datetime

from fastapi import APIRouter, Request
from fastapi.responses import RedirectResponse
from fastapi.templating import Jinja2Templates

from app.core.config import ROOT
from app.services.auth import DB
from app.services.dashboard import dashboard_timezone

router = APIRouter(include_in_schema=False)
templates = Jinja2Templates(directory=ROOT / "kindle/templates")
NO_CACHE = {"Cache-Control": "no-store"}


def server_time(db: DB) -> str:
    timezone = dashboard_timezone(db)
    return datetime.now(timezone).strftime("%Y-%m-%d %H:%M:%S %Z (%z)")


@router.get("/kindle/test")
def kindle_test(request: Request, db: DB):
    return templates.TemplateResponse(
        request=request,
        name="diagnostic.html",
        context={
            "server_time": server_time(db),
            "last_press": request.app.state.kindle_diagnostic_last_press,
        },
        headers=NO_CACHE,
    )


@router.post("/kindle/test")
def kindle_test_press(request: Request, db: DB):
    request.app.state.kindle_diagnostic_last_press = server_time(db)
    return RedirectResponse(request.url_for("kindle_test").path, status_code=303, headers=NO_CACHE)
