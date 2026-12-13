"""Google OAuth 2.0 endpoints for status, verification popup, callback, and disconnect."""

import html
import json

from fastapi import APIRouter, Depends, Query
from fastapi.responses import HTMLResponse

from app.api.deps import get_app_settings, get_current_user, get_google_service
from app.core.config import Settings
from app.core.exceptions import JarvisError
from app.schemas.auth import UserProfile
from app.schemas.google import GoogleAuthUrlResponse, GoogleStatusResponse
from app.services.google_service import GoogleWorkspaceService

router = APIRouter(prefix="/google", tags=["google"])


def _render_callback_html(
    *,
    success: bool,
    title: str,
    message: str,
    return_url: str,
    email: str | None = None,
) -> HTMLResponse:
    safe_title = html.escape(title)
    safe_message = html.escape(message)
    safe_return = html.escape(return_url, quote=True)
    event_type = "jarvis_google_connected" if success else "jarvis_google_error"
    payload_json = json.dumps(
        {
            "type": event_type,
            "success": success,
            "email": email,
            "message": message,
        }
    )
    accent = "#22d3ee" if success else "#fb7185"
    status_label = "VERIFIED • OFFLINE ACCESS READY" if success else "VERIFICATION INCOMPLETE"
    auto_close_js = "setTimeout(function(){ window.close(); }, 950);" if success else ""
    body = f"""<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width,initial-scale=1" />
  <title>J.A.R.V.I.S Google Verification</title>
  <style>
    body {{
      margin: 0;
      min-height: 100vh;
      display: grid;
      place-items: center;
      background: radial-gradient(circle at top, #082032, #030712 70%);
      color: #e2e8f0;
      font-family: ui-sans-serif, system-ui, -apple-system, sans-serif;
    }}
    .card {{
      width: min(440px, 90vw);
      border-radius: 20px;
      padding: 28px;
      background: rgba(8, 17, 32, 0.86);
      border: 1px solid rgba(56, 189, 248, 0.28);
      box-shadow: 0 24px 60px rgba(0, 0, 0, 0.55);
      text-align: center;
    }}
    .pill {{
      display: inline-block;
      padding: 4px 10px;
      border-radius: 999px;
      font-size: 11px;
      letter-spacing: 0.14em;
      color: {accent};
      border: 1px solid {accent}55;
      margin-bottom: 14px;
    }}
    h1 {{ font-size: 18px; margin: 0 0 10px; }}
    p {{ font-size: 13px; color: #94a3b8; line-height: 1.55; margin: 0 0 18px; }}
    a {{
      display: inline-block;
      padding: 10px 18px;
      border-radius: 12px;
      background: rgba(34, 211, 238, 0.16);
      border: 1px solid rgba(34, 211, 238, 0.45);
      color: #a5f3fc;
      text-decoration: none;
      font-size: 12px;
      font-weight: 600;
    }}
  </style>
</head>
<body>
  <div class="card">
    <div class="pill">{status_label}</div>
    <h1>{safe_title}</h1>
    <p>{safe_message}</p>
    <a href="{safe_return}">Return to J.A.R.V.I.S HUD</a>
  </div>
  <script>
    (function() {{
      try {{
        if (window.opener && !window.opener.closed) {{
          window.opener.postMessage({payload_json}, "*");
        }}
      }} catch (e) {{}}
      {auto_close_js}
    }})();
  </script>
</body>
</html>"""
    return HTMLResponse(content=body, status_code=200)


@router.get("/status", response_model=GoogleStatusResponse)
async def get_google_status(
    current_user: UserProfile = Depends(get_current_user),
    google_service: GoogleWorkspaceService = Depends(get_google_service),
) -> GoogleStatusResponse:
    """Return current Google Workspace connection state."""
    return await google_service.get_status(user_id=current_user.user_id)


@router.get("/auth/url", response_model=GoogleAuthUrlResponse)
async def get_google_auth_url(
    current_user: UserProfile = Depends(get_current_user),
    google_service: GoogleWorkspaceService = Depends(get_google_service),
) -> GoogleAuthUrlResponse:
    """Generate a signed Google OAuth consent URL with offline refresh_token access."""
    return google_service.create_auth_url(user_id=current_user.user_id)


@router.get("/auth/callback", response_class=HTMLResponse)
async def google_oauth_callback(
    code: str | None = Query(default=None),
    state: str | None = Query(default=None),
    error: str | None = Query(default=None),
    error_description: str | None = Query(default=None),
    google_service: GoogleWorkspaceService = Depends(get_google_service),
    settings: Settings = Depends(get_app_settings),
) -> HTMLResponse:
    """Handle Google OAuth redirect callback cleanly without losing popup sync."""
    return_url = settings.google_frontend_return_url
    if error:
        detail = error_description or error
        if error == "access_denied":
            detail = (
                "Authorization was denied or blocked. If the Google Cloud OAuth Consent Screen "
                "is in Testing mode, make sure your Gmail address is added under Test users."
            )
        return _render_callback_html(
            success=False,
            title="Google Verification Cancelled or Blocked",
            message=detail,
            return_url=return_url,
        )

    if not code or not state:
        return _render_callback_html(
            success=False,
            title="Missing Authorization Parameters",
            message="Google did not return the required authorization code or state.",
            return_url=return_url,
        )

    try:
        status_info = await google_service.handle_callback(code=code, state=state)
    except JarvisError as exc:
        return _render_callback_html(
            success=False,
            title="Verification Failed",
            message=exc.message,
            return_url=return_url,
        )

    account_label = status_info.email or "your Google account"
    return _render_callback_html(
        success=True,
        title="Google Account Verified",
        message=f"Connected {account_label}. Offline refresh token saved cleanly in Jarvis.",
        return_url=return_url,
        email=status_info.email,
    )


@router.post("/disconnect", response_model=GoogleStatusResponse)
async def disconnect_google(
    current_user: UserProfile = Depends(get_current_user),
    google_service: GoogleWorkspaceService = Depends(get_google_service),
) -> GoogleStatusResponse:
    """Disconnect Google OAuth tokens for the active user."""
    return await google_service.disconnect(user_id=current_user.user_id)
