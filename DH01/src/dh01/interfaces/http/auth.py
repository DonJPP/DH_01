from fastapi import APIRouter, Request, Response, HTTPException, Depends
from pydantic import BaseModel, Field
from sqlalchemy import select
from dh01.infrastructure.db.models import UserAccountRow
from dh01.interfaces.http.dependencies import get_principal
from dh01.domain.shared.roles import Role

router = APIRouter(prefix="/api/v1/auth", tags=["identidad"])

class LoginIn(BaseModel):
    username: str = Field(min_length=1, max_length=100)
    password: str = Field(min_length=1, max_length=128)

@router.post("/login")
def login(body: LoginIn, request: Request, response: Response):
    auth = request.app.state.auth
    if not auth.verify(body.username, body.password):
        raise HTTPException(401, "Usuario o contraseña incorrectos")
    with request.app.state.container.uow() as uow:
        row = uow.session.scalar(select(UserAccountRow).where(UserAccountRow.subject == body.username))
        if row is None:
            raise HTTPException(401, "Usuario o contraseña incorrectos")
    auth.revoke(request.cookies.get("dh01_session"))
    response.set_cookie("dh01_session", auth.create(body.username), httponly=True, samesite="strict", max_age=3600, path="/")
    response.headers["Cache-Control"] = "no-store"
    return {"ok": True}

@router.post("/logout")
def logout(request: Request, response: Response):
    request.app.state.auth.revoke(request.cookies.get("dh01_session"))
    response.delete_cookie("dh01_session", path="/")
    return {"ok": True}

@router.get("/profile")
def profile(request: Request, principal=Depends(get_principal)):
    container = request.app.state.container
    with container.uow() as uow:
        row = uow.session.scalar(select(UserAccountRow).where(UserAccountRow.user_id == principal.user_id))
        result = {"full_name": row.full_name, "role": str(principal.role)}
    if principal.role == Role.STUDENT:
        from dh01.domain.shared.errors import DependencyUnavailable
        try:
            result["grades"] = container.sis_client.fetch(principal.user_id).academic_summary.get("grades", [])
        except DependencyUnavailable:
            result["grades"] = []
    return result
