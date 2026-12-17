import json
import logging
from pathlib import Path
from typing import Any, Dict, List, Optional
from playwright.async_api import BrowserContext, Page
from app.config import settings

logger = logging.getLogger(__name__)

class SessionManager:
    """Manages persistent browser sessions (cookies, localStorage, headers)."""

    def __init__(self, session_dir: Optional[Path] = None):
        self.session_dir = session_dir or settings.SESSION_STORAGE_PATH
        self.session_dir.mkdir(parents=True, exist_ok=True)

    def _get_session_path(self, session_name: str) -> Path:
        sanitized = "".join(c for c in session_name if c.isalnum() or c in ("-", "_")).strip()
        return self.session_dir / f"{sanitized or 'default'}.json"

    def session_exists(self, session_name: str) -> bool:
        return self._get_session_path(session_name).is_file()

    async def save_session(
        self,
        context: BrowserContext,
        page: Optional[Page],
        session_name: str,
        current_url: Optional[str] = None,
    ) -> Path:
        """Dumps cookies, localStorage, and current URL from the active browser context and page."""
        file_path = self._get_session_path(session_name)
        cookies = await context.cookies()

        local_storage: Dict[str, Any] = {}
        resolved_url = current_url
        if page and not page.is_closed():
            if not resolved_url:
                resolved_url = page.url
            try:
                local_storage = await page.evaluate(
                    "() => Object.assign({}, window.localStorage)"
                )
            except Exception as e:
                logger.warning(f"Could not retrieve localStorage for {session_name}: {e}")

        session_data = {
            "session_name": session_name,
            "last_url": resolved_url,
            "cookies": cookies,
            "local_storage": local_storage,
        }

        with open(file_path, "w", encoding="utf-8") as f:
            json.dump(session_data, f, indent=2)

        logger.info(f"Saved session '{session_name}' with {len(cookies)} cookies (url={resolved_url}) to {file_path}")
        return file_path

    async def load_session(self, context: BrowserContext, page: Optional[Page], session_name: str) -> bool:
        """Loads cookies and localStorage into the browser context."""
        file_path = self._get_session_path(session_name)
        if not file_path.is_file():
            logger.warning(f"No saved session found for '{session_name}' at {file_path}")
            return False

        try:
            with open(file_path, "r", encoding="utf-8") as f:
                session_data = json.load(f)

            cookies = session_data.get("cookies", [])
            if cookies:
                await context.add_cookies(cookies)

            if page and session_data.get("local_storage"):
                storage = session_data["local_storage"]
                await page.evaluate(
                    """(storage) => {
                        for (const [key, value] of Object.entries(storage)) {
                            window.localStorage.setItem(key, value);
                        }
                    }""",
                    storage,
                )

            logger.info(f"Successfully loaded session '{session_name}'")
            return True
        except Exception as e:
            logger.error(f"Failed to load session '{session_name}': {e}")
            return False

    def get_cookie_header_for_fetcher(self, session_name: str) -> Dict[str, str]:
        """Provides cookie headers for static HTTP requests (e.g., curl_cffi or requests)."""
        file_path = self._get_session_path(session_name)
        if not file_path.is_file():
            return {}

        try:
            with open(file_path, "r", encoding="utf-8") as f:
                data = json.load(f)
            cookies = data.get("cookies", [])
            cookie_str = "; ".join(f"{c['name']}={c['value']}" for c in cookies if 'name' in c and 'value' in c)
            return {"Cookie": cookie_str} if cookie_str else {}
        except Exception as e:
            logger.error(f"Error reading cookies for HTTP header: {e}")
            return {}

    def list_sessions(self) -> List[Dict[str, Any]]:
        """Lists all stored sessions with metadata (cookie count, domains, size, timestamps)."""
        sessions = []
        for file in self.session_dir.glob("*.json"):
            try:
                stat = file.stat()
                with open(file, "r", encoding="utf-8") as f:
                    data = json.load(f)

                cookies = data.get("cookies", [])
                domains = sorted(list({c.get("domain", "") for c in cookies if c.get("domain")}))
                local_storage = data.get("local_storage", {})

                sessions.append({
                    "session_name": data.get("session_name", file.stem),
                    "file_name": file.name,
                    "cookie_count": len(cookies),
                    "domains": domains,
                    "has_local_storage": bool(local_storage),
                    "local_storage_keys_count": len(local_storage) if isinstance(local_storage, dict) else 0,
                    "file_size_bytes": stat.st_size,
                    "updated_at": stat.st_mtime,
                })
            except Exception as e:
                logger.warning(f"Could not read session file {file.name}: {e}")

        return sorted(sessions, key=lambda s: s["updated_at"], reverse=True)

    def get_session(self, session_name: str) -> Optional[Dict[str, Any]]:
        """Reads full session payload."""
        file_path = self._get_session_path(session_name)
        if not file_path.is_file():
            return None
        try:
            with open(file_path, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception as e:
            logger.error(f"Failed to read session '{session_name}': {e}")
            return None

    def delete_session(self, session_name: str) -> bool:
        """Deletes a session file."""
        file_path = self._get_session_path(session_name)
        if file_path.is_file():
            try:
                file_path.unlink()
                logger.info(f"Deleted session '{session_name}'")
                return True
            except Exception as e:
                logger.error(f"Failed to delete session file {file_path}: {e}")
        return False

    def rename_session(self, old_name: str, new_name: str) -> Optional[str]:
        """Renames a stored session file and updates its internal session_name."""
        old_path = self._get_session_path(old_name)
        if not old_path.is_file():
            return None
        sanitized_new = "".join(c for c in new_name if c.isalnum() or c in ("-", "_")).strip()
        if not sanitized_new:
            return None
        new_path = self._get_session_path(sanitized_new)
        if new_path != old_path and new_path.exists():
            raise ValueError(f"Session '{sanitized_new}' already exists.")
        with open(old_path, "r", encoding="utf-8") as f:
            data = json.load(f)
        data["session_name"] = sanitized_new
        with open(new_path, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2)
        if new_path != old_path:
            old_path.unlink()
        logger.info(f"Renamed session '{old_name}' -> '{sanitized_new}'")
        return sanitized_new

    def import_session(self, session_name: str, session_data: Dict[str, Any]) -> Path:
        """Imports an external session dictionary (cookies/localStorage) into storage."""
        file_path = self._get_session_path(session_name)
        payload = {
            "session_name": session_name,
            "cookies": session_data.get("cookies", []),
            "local_storage": session_data.get("local_storage", {}),
        }
        with open(file_path, "w", encoding="utf-8") as f:
            json.dump(payload, f, indent=2)
        logger.info(f"Imported session '{session_name}' to {file_path}")
        return file_path

