"""Cookie-authenticated web preview of the native landscape display."""
from typing import Annotated

from fastapi import APIRouter, BackgroundTasks, Depends, Query, Request

from app.api.kindle_landscape import Completion, apply_completion, render_frame
from app.rendering.landscape_layout import Page
from app.services.auth import DB, require_admin

router = APIRouter(prefix="/api/v1/kindle-preview", dependencies=[Depends(require_admin)])


@router.get("/frame")
def preview_frame(request: Request, db: DB, background: BackgroundTasks, page: Page = "todo",
                  number: Annotated[int, Query(ge=1, le=2_147_483_647)] = 1):
    # No device token or device telemetry enters the browser. The renderer and
    # sharing/visibility rules are identical to the native client.
    return render_frame(request, db, background, page, number, admin=True)


@router.put("/tasks/{task_id}/completion", status_code=204)
def preview_completion(task_id: int, change: Completion, request: Request, db: DB):
    return apply_completion(task_id, change, request, db, admin=True)
