"""Personal owner authentication and user preferences endpoints."""

from fastapi import APIRouter, Depends, status

from app.api.deps import get_auth_service, get_current_user
from app.schemas.auth import (
    AuthStatusResponse,
    LoginRequest,
    SetupOwnerRequest,
    TokenResponse,
    UpdatePreferencesRequest,
    UserProfile,
)
from app.services.auth_service import AuthService

router = APIRouter(prefix="/auth", tags=["auth"])


@router.get("/status", response_model=AuthStatusResponse)
async def auth_status(
    auth_service: AuthService = Depends(get_auth_service),
) -> AuthStatusResponse:
    """Check whether the single-owner account has been initialized."""
    return AuthStatusResponse(initialized=await auth_service.is_initialized())


@router.post("/setup", response_model=TokenResponse, status_code=status.HTTP_201_CREATED)
async def setup_owner(
    payload: SetupOwnerRequest,
    auth_service: AuthService = Depends(get_auth_service),
) -> TokenResponse:
    """Create the personal owner account on first run (locked once initialized)."""
    return await auth_service.setup_owner(payload)


@router.post("/login", response_model=TokenResponse)
async def login(
    payload: LoginRequest,
    auth_service: AuthService = Depends(get_auth_service),
) -> TokenResponse:
    """Authenticate owner with master password or quick PIN and return JWT."""
    return await auth_service.login(payload)


@router.get("/me", response_model=UserProfile)
async def get_me(current_user: UserProfile = Depends(get_current_user)) -> UserProfile:
    """Return authenticated owner profile and preferences."""
    return current_user


@router.patch("/preferences", response_model=UserProfile)
async def update_preferences(
    payload: UpdatePreferencesRequest,
    current_user: UserProfile = Depends(get_current_user),
    auth_service: AuthService = Depends(get_auth_service),
) -> UserProfile:
    """Update Hybrid Voice Engine preferences or set/change quick PIN."""
    return await auth_service.update_preferences(
        user_id=current_user.user_id,
        payload=payload,
    )
