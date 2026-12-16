"""Fast OS-native Chrome tab launcher plus CDP 9222 live tab control & highlighting."""

import asyncio
import json
import os
import subprocess
from pathlib import Path
from typing import Any
from urllib.parse import quote_plus

import httpx

from windows_bridge.config import BridgeSettings
from windows_bridge.executors.app_control import manage_window, resolve_app_executable

SITE_SHORTCUTS: dict[str, str] = {
    "gmail": "https://mail.google.com",
    "mail": "https://mail.google.com",
    "youtube": "https://www.youtube.com",
    "yt": "https://www.youtube.com",
    "google": "https://www.google.com",
    "github": "https://github.com",
    "chatgpt": "https://chatgpt.com",
    "chat gpt": "https://chatgpt.com",
    "drive": "https://drive.google.com",
    "google drive": "https://drive.google.com",
    "calendar": "https://calendar.google.com",
    "google calendar": "https://calendar.google.com",
}

_HIGHLIGHT_JS = r"""
([target, clearPrevious]) => {
  const ATTR = 'data-jarvis-highlight';
  if (clearPrevious) {
    document.querySelectorAll('[' + ATTR + ']').forEach((el) => {
      el.removeAttribute(ATTR);
      el.style.outline = el.dataset.jarvisOrigOutline || '';
      el.style.boxShadow = el.dataset.jarvisOrigShadow || '';
      el.style.backgroundColor = el.dataset.jarvisOrigBg || '';
      el.style.borderRadius = el.dataset.jarvisOrigRadius || '';
    });
    document.querySelectorAll('.jarvis-hud-tag').forEach((n) => n.remove());
  }
  if (!target) {
    return { matched: 0, previews: [] };
  }

  if (!document.getElementById('jarvis-hud-highlight-style')) {
    const style = document.createElement('style');
    style.id = 'jarvis-hud-highlight-style';
    style.textContent = `
      @keyframes jarvisPulseGlow {
        0% { box-shadow: 0 0 12px rgba(34,211,238,0.55), inset 0 0 8px rgba(34,211,238,0.2); }
        50% { box-shadow: 0 0 24px rgba(34,211,238,0.95), inset 0 0 14px rgba(56,189,248,0.35); }
        100% { box-shadow: 0 0 12px rgba(34,211,238,0.55), inset 0 0 8px rgba(34,211,238,0.2); }
      }
      [data-jarvis-highlight="1"] {
        animation: jarvisPulseGlow 1.6s ease-in-out infinite !important;
        transition: all 0.2s ease !important;
      }
      .jarvis-hud-tag {
        position: fixed;
        z-index: 2147483647;
        pointer-events: none;
        padding: 4px 10px;
        border-radius: 999px;
        background: rgba(6, 18, 36, 0.92);
        border: 1px solid #22d3ee;
        color: #67e8f9;
        font: 600 11px/1.2 ui-monospace, SFMono-Regular, Menlo, monospace;
        letter-spacing: 0.12em;
        box-shadow: 0 0 16px rgba(34, 211, 238, 0.45);
      }
    `;
    document.head.appendChild(style);
  }

  const markElement = (el) => {
    if (!el || !(el instanceof HTMLElement)) return false;
    const rect = el.getBoundingClientRect();
    if (rect.width === 0 && rect.height === 0) return false;
    if (!el.hasAttribute(ATTR)) {
      el.dataset.jarvisOrigOutline = el.style.outline || '';
      el.dataset.jarvisOrigShadow = el.style.boxShadow || '';
      el.dataset.jarvisOrigBg = el.style.backgroundColor || '';
      el.dataset.jarvisOrigRadius = el.style.borderRadius || '';
    }
    el.setAttribute(ATTR, '1');
    el.style.outline = '2px solid #22d3ee';
    el.style.backgroundColor = 'rgba(34, 211, 238, 0.16)';
    el.style.borderRadius = el.style.borderRadius || '6px';
    return true;
  };

  const matchedElements = [];
  const looksLikeSelector = /^[#.\[]/.test(target) || target.includes('>') || target.includes(':');
  if (looksLikeSelector) {
    try {
      document.querySelectorAll(target).forEach((el) => {
        if (matchedElements.length < 5 && markElement(el)) matchedElements.push(el);
      });
    } catch (e) {}
  }

  if (matchedElements.length === 0) {
    const needle = target.toLowerCase();
    const walker = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
    const seen = new Set();
    let node;
    while ((node = walker.nextNode()) && matchedElements.length < 5) {
      const text = (node.nodeValue || '').trim();
      if (!text || !text.toLowerCase().includes(needle)) continue;
      const parent = node.parentElement;
      if (!parent || ['SCRIPT', 'STYLE', 'NOSCRIPT'].includes(parent.tagName)) continue;
      if (seen.has(parent)) continue;
      seen.add(parent);
      if (markElement(parent)) matchedElements.push(parent);
    }
  }

  if (matchedElements.length > 0) {
    const first = matchedElements[0];
    first.scrollIntoView({ behavior: 'smooth', block: 'center' });
    const rect = first.getBoundingClientRect();
    const tag = document.createElement('div');
    tag.className = 'jarvis-hud-tag';
    tag.textContent = 'J.A.R.V.I.S HIGHLIGHT';
    tag.style.top = Math.max(8, rect.top - 28) + 'px';
    tag.style.left = Math.max(8, rect.left) + 'px';
    document.body.appendChild(tag);
    setTimeout(() => tag.remove(), 8000);
  }

  return {
    matched: matchedElements.length,
    previews: matchedElements.map((el) => (el.innerText || '').trim().slice(0, 120)),
  };
}
"""


def _normalize_url(raw_url: str) -> str:
    cleaned = raw_url.strip()
    if not cleaned:
        raise ValueError("URL or search query cannot be empty.")
    shortcut = SITE_SHORTCUTS.get(cleaned.lower())
    if shortcut:
        return shortcut
    lower = cleaned.lower()
    if lower.startswith(("http://", "https://", "file://")):
        return cleaned
    if "." in cleaned and " " not in cleaned:
        return f"https://{cleaned}"
    return f"https://www.google.com/search?q={quote_plus(cleaned)}"


def resolve_target_url(
    *,
    url: str | None = None,
    search_query: str | None = None,
    engine: str = "google",
) -> str:
    """Resolve URLs, smart shortcuts (Gmail/YouTube/GitHub), or Google/YouTube searches."""
    query = (search_query or "").strip()
    raw_url = (url or "").strip()
    normalized_engine = engine.strip().lower()

    if query:
        if normalized_engine in {"youtube", "yt"} or raw_url.lower() in {"youtube", "yt"}:
            return f"https://www.youtube.com/results?search_query={quote_plus(query)}"
        if raw_url and raw_url.lower() in SITE_SHORTCUTS and "search" not in raw_url.lower():
            base = SITE_SHORTCUTS[raw_url.lower()]
            if "youtube" in base:
                return f"https://www.youtube.com/results?search_query={quote_plus(query)}"
        return f"https://www.google.com/search?q={quote_plus(query)}"

    if not raw_url:
        raise ValueError("Provide a URL, shortcut name (e.g. 'gmail'), or search_query.")
    return _normalize_url(raw_url)


def open_browser_tab(
    *,
    url: str | None = None,
    search_query: str | None = None,
    engine: str = "google",
) -> dict[str, Any]:
    """Open URL/shortcut/search immediately in the already-logged-in default Windows Chrome."""
    target_url = resolve_target_url(url=url, search_query=search_query, engine=engine)
    chrome_bin = resolve_app_executable("chrome")

    if chrome_bin:
        proc = subprocess.Popen(
            [chrome_bin, target_url],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            shell=False,
        )
        return {
            "opened": True,
            "url": target_url,
            "launcher": "chrome_native",
            "pid": proc.pid,
        }

    os.startfile(target_url)  # type: ignore[attr-defined]
    return {
        "opened": True,
        "url": target_url,
        "launcher": "os_startfile",
        "pid": None,
    }


async def _cdp_ready(port: int) -> bool:
    url = f"http://127.0.0.1:{port}/json/version"
    try:
        async with httpx.AsyncClient(timeout=1.5) as client:
            resp = await client.get(url)
            return resp.status_code == 200
    except Exception:
        return False


def _resolve_chrome_profile(settings: BridgeSettings) -> Path:
    configured = settings.chrome_user_data_dir.strip()
    if configured:
        return Path(os.path.expandvars(configured)).expanduser().resolve()
    local_app = os.environ.get("LOCALAPPDATA") or str(Path.home() / "AppData" / "Local")
    return (Path(local_app) / "JarvisChromeProfile").resolve()


async def require_active_chrome_cdp(settings: BridgeSettings) -> int:
    """Connect ONLY to an active CDP Chrome instance (port 9222) without spawning a blank one."""
    port = settings.chrome_debug_port
    if await _cdp_ready(port):
        return port
    raise RuntimeError(
        f"Chrome Remote Debugging on port {port} is not active. "
        "Run windows_bridge\\launch_jarvis_chrome.bat to enable live tab inspection "
        "and highlighting."
    )


def _visible_pages(browser: Any) -> list[Any]:
    pages: list[Any] = []
    for ctx in browser.contexts:
        for page in ctx.pages:
            url = str(getattr(page, "url", "") or "")
            if url.startswith(("devtools://", "chrome-extension://")):
                continue
            pages.append(page)
    return pages


async def _find_matching_page(pages: list[Any], tab_query: str | None) -> Any | None:
    if not pages:
        return None
    if not tab_query or not tab_query.strip():
        return pages[-1]
    needle = tab_query.strip()
    if needle.isdigit():
        idx = int(needle) - 1
        if 0 <= idx < len(pages):
            return pages[idx]
    lower = needle.lower()
    for page in pages:
        try:
            title = (await page.title()).lower()
        except Exception:
            title = ""
        url = str(page.url or "").lower()
        if lower in title or lower in url:
            return page
    return None


def _focus_chrome_window() -> None:
    try:
        manage_window("focus", "chrome")
    except Exception:
        pass


async def execute_browser_action(
    *,
    action: str,
    url: str | None = None,
    query: str | None = None,
    selector_or_text: str | None = None,
    tab_query: str | None = None,
    clear_previous: bool = True,
    settings: BridgeSettings | None = None,
) -> dict[str, Any]:
    """Fast native Chrome for URLs/search; CDP 9222 exclusively for live tab control/highlight."""
    from playwright.async_api import async_playwright

    active_settings = settings or BridgeSettings()
    normalized = action.strip().lower()

    # Path A: Fast native Chrome tab launch (< 0.5s, already-logged-in default Chrome)
    if normalized in {"open_url", "search_google", "search_youtube"}:
        engine = "youtube" if normalized == "search_youtube" else "google"
        search_q = query if normalized in {"search_google", "search_youtube"} else None
        target = url if normalized == "open_url" else None
        result = await asyncio.to_thread(
            open_browser_tab,
            url=target or (query if normalized == "open_url" else None),
            search_query=search_q,
            engine=engine,
        )
        return {"action": normalized, **result}

    # Path B: CDP 9222 live page inspection, tab switching/closing, and cyan highlighting
    port = await require_active_chrome_cdp(active_settings)
    cdp_url = f"http://127.0.0.1:{port}"

    async with async_playwright() as pw:
        browser = await pw.chromium.connect_over_cdp(cdp_url)
        try:
            pages = _visible_pages(browser)

            if normalized == "list_tabs":
                tabs = []
                for idx, page in enumerate(pages, start=1):
                    try:
                        title = await page.title()
                    except Exception:
                        title = ""
                    tabs.append({"index": idx, "title": title, "url": page.url})
                return {"action": "list_tabs", "count": len(tabs), "tabs": tabs}

            if normalized == "switch_tab":
                target_page = await _find_matching_page(pages, tab_query or query)
                if target_page is None:
                    raise LookupError(f"No open Chrome tab matching '{tab_query or query}'.")
                await target_page.bring_to_front()
                _focus_chrome_window()
                return {
                    "action": "switch_tab",
                    "title": await target_page.title(),
                    "url": target_page.url,
                }

            if normalized == "close_tab":
                target_page = await _find_matching_page(pages, tab_query or query)
                if target_page is None:
                    raise LookupError(f"No open Chrome tab matching '{tab_query or query}'.")
                closed_title = await target_page.title()
                closed_url = target_page.url
                await target_page.close()
                return {
                    "action": "close_tab",
                    "closed_title": closed_title,
                    "closed_url": closed_url,
                }

            if normalized in {"highlight", "clear_highlights"}:
                target_page = await _find_matching_page(pages, tab_query)
                if target_page is None:
                    raise LookupError("No open Chrome tab available to highlight.")
                target_str = (
                    ""
                    if normalized == "clear_highlights"
                    else (selector_or_text or query or "").strip()
                )
                if normalized == "highlight" and not target_str:
                    raise ValueError("selector_or_text is required to highlight on the webpage.")
                eval_res = await target_page.evaluate(
                    _HIGHLIGHT_JS,
                    [target_str, clear_previous or normalized == "clear_highlights"],
                )
                await target_page.bring_to_front()
                _focus_chrome_window()
                return {
                    "action": normalized,
                    "tab_url": target_page.url,
                    "target": target_str,
                    "result": json.loads(json.dumps(eval_res)),
                }

            raise ValueError(f"Unsupported browser action '{action}'.")
        finally:
            await browser.close()
