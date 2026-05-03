from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from sqlalchemy.orm import Session

from app.models.user import User
from app.schemas.auth import AuthSessionRead, AuthUserRead, LoginRequest, RegisterRequest
from app.services.auth_service import AUTH_COOKIE_NAME, AuthService, get_current_user, get_session


router = APIRouter(prefix="/auth", tags=["auth"])


def _attach_session_cookie(response: Response, *, request: Request, token: str) -> None:
    settings = request.app.state.settings
    response.set_cookie(
        key=AUTH_COOKIE_NAME,
        value=token,
        max_age=settings.auth_session_ttl_seconds,
        httponly=True,
        secure=settings.auth_cookie_secure,
        samesite="lax",
        path="/",
    )


@router.post("/register", response_model=AuthSessionRead, status_code=status.HTTP_201_CREATED)
def register(
    payload: RegisterRequest,
    request: Request,
    response: Response,
    session: Session = Depends(get_session),
) -> AuthSessionRead:
    auth_service = AuthService(session=session, settings=request.app.state.settings)
    try:
        user = auth_service.create_user(
            email=payload.email,
            password=payload.password,
            display_name=payload.display_name,
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc

    token, auth_session = auth_service.create_session(user)
    _attach_session_cookie(response, request=request, token=token)
    return AuthSessionRead(user=AuthUserRead.model_validate(user), expires_at=auth_session.expires_at)


@router.post("/login", response_model=AuthSessionRead)
def login(
    payload: LoginRequest,
    request: Request,
    response: Response,
    session: Session = Depends(get_session),
) -> AuthSessionRead:
    auth_service = AuthService(session=session, settings=request.app.state.settings)
    user = auth_service.authenticate_user(email=payload.email, password=payload.password)
    if user is None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid email or password.")

    token, auth_session = auth_service.create_session(user)
    _attach_session_cookie(response, request=request, token=token)
    return AuthSessionRead(user=AuthUserRead.model_validate(user), expires_at=auth_session.expires_at)


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
def logout(
    request: Request,
    response: Response,
    session: Session = Depends(get_session),
) -> Response:
    AuthService(session=session, settings=request.app.state.settings).delete_session(
        request.cookies.get(AUTH_COOKIE_NAME)
    )
    response.delete_cookie(AUTH_COOKIE_NAME, path="/")
    response.status_code = status.HTTP_204_NO_CONTENT
    return response


@router.get("/me", response_model=AuthUserRead)
def get_me(current_user: User = Depends(get_current_user)) -> AuthUserRead:
    return AuthUserRead.model_validate(current_user)
