from typing import Any, Dict, Optional
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import select, desc
from sqlalchemy.ext.asyncio import AsyncSession

from app.state.database import get_db
from app.state.models import DiffEvent, Target
from app.notifications.dispatcher import dispatcher

router = APIRouter(prefix="/events", tags=["events"])

class TestNotificationRequest(BaseModel):
    channel: str = "ntfy"  # "ntfy", "discord", "telegram", "webhook", "all"
    topic: Optional[str] = None
    title: Optional[str] = "FlowPilot Test Alert"
    message: Optional[str] = "Push notifications are working properly! FlowPilot is ready to monitor state updates."
    webhook_url: Optional[str] = None
    telegram_bot_token: Optional[str] = None
    telegram_chat_id: Optional[str] = None

class ChannelConfigUpdate(BaseModel):
    ntfy_topic: Optional[str] = None
    discord_webhook_url: Optional[str] = None
    telegram_bot_token: Optional[str] = None
    telegram_chat_id: Optional[str] = None
    generic_webhook_url: Optional[str] = None

@router.get("/channels")
async def get_channels_status():
    """Returns configuration and health overview of all notification dispatch channels."""
    return dispatcher.get_configured_channels()

@router.put("/channels")
async def update_channels_config(payload: ChannelConfigUpdate):
    """Updates notification channel settings in-memory and persists them to backend/.env."""
    from app.config import settings

    updates = {}
    if payload.ntfy_topic is not None:
        val = payload.ntfy_topic.strip()
        dispatcher.ntfy_topic = val
        settings.NTFY_DEFAULT_TOPIC = val
        updates["NTFY_DEFAULT_TOPIC"] = val
    if payload.discord_webhook_url is not None:
        val = payload.discord_webhook_url.strip() or None
        dispatcher.discord_webhook_url = val
        settings.DISCORD_WEBHOOK_URL = val
        updates["DISCORD_WEBHOOK_URL"] = val or ""
    if payload.telegram_bot_token is not None:
        val = payload.telegram_bot_token.strip() or None
        dispatcher.telegram_bot_token = val
        settings.TELEGRAM_BOT_TOKEN = val
        updates["TELEGRAM_BOT_TOKEN"] = val or ""
    if payload.telegram_chat_id is not None:
        val = payload.telegram_chat_id.strip() or None
        dispatcher.telegram_chat_id = val
        settings.TELEGRAM_CHAT_ID = val
        updates["TELEGRAM_CHAT_ID"] = val or ""
    if payload.generic_webhook_url is not None:
        val = payload.generic_webhook_url.strip() or None
        dispatcher.generic_webhook_url = val
        settings.GENERIC_WEBHOOK_URL = val
        updates["GENERIC_WEBHOOK_URL"] = val or ""

    # Persist to backend/.env
    env_path = settings.BASE_DIR / ".env"
    existing_lines = env_path.read_text(encoding="utf-8").splitlines() if env_path.is_file() else []
    new_lines = []
    seen_keys = set()
    for line in existing_lines:
        stripped = line.strip()
        if "=" in stripped and not stripped.startswith("#"):
            k = stripped.split("=", 1)[0].strip()
            if k in updates:
                new_lines.append(f'{k}="{updates[k]}"')
                seen_keys.add(k)
                continue
        new_lines.append(line)
    for k, v in updates.items():
        if k not in seen_keys:
            new_lines.append(f'{k}="{v}"')
    env_path.write_text("\n".join(new_lines) + "\n", encoding="utf-8")

    return {"success": True, "channels": dispatcher.get_configured_channels()}

@router.get("/")
async def list_recent_events(limit: int = 50, db: AsyncSession = Depends(get_db)):
    """Retrieves chronological feed of verified state change events across all targets."""
    stmt = select(DiffEvent, Target).join(Target, DiffEvent.target_id == Target.id).order_by(desc(DiffEvent.created_at)).limit(limit)
    rows = (await db.execute(stmt)).all()

    events = []
    for diff, target in rows:
        events.append({
            "id": diff.id,
            "target_id": target.id,
            "target_name": target.name,
            "target_url": target.url,
            "changes": diff.changes,
            "created_at": diff.created_at,
        })
    return events

@router.post("/test-notification")
async def send_test_notification(payload: TestNotificationRequest):
    """Dispatches a test alert across the requested channel (ntfy, Discord, Telegram, or Webhook)."""
    channel = payload.channel.lower()
    results = {}

    if channel in ("ntfy", "all"):
        if payload.topic:
            dispatcher.ntfy_topic = payload.topic
        success = await dispatcher.send_ntfy(
            title=payload.title,
            message=payload.message,
            priority="high",
            tags=["tada", "rocket", "sparkles"],
        )
        results["ntfy"] = {
            "success": success,
            "topic": dispatcher.ntfy_topic,
            "url": f"https://ntfy.sh/{dispatcher.ntfy_topic}",
        }

    if channel in ("discord", "all"):
        url = payload.webhook_url or dispatcher.discord_webhook_url
        if not url:
            results["discord"] = {"success": False, "error": "No Discord webhook URL configured."}
        else:
            success = await dispatcher.send_discord(
                title=payload.title,
                message=payload.message,
                changes={"test_field": {"old": "Idle", "new": "Active State"}},
                webhook_url=url,
            )
            results["discord"] = {"success": success}

    if channel in ("telegram", "all"):
        token = payload.telegram_bot_token or dispatcher.telegram_bot_token
        chat = payload.telegram_chat_id or dispatcher.telegram_chat_id
        if not token or not chat:
            results["telegram"] = {"success": False, "error": "Telegram bot token or chat ID missing."}
        else:
            success = await dispatcher.send_telegram(
                title=payload.title,
                message=payload.message,
                changes={"test_field": {"old": "Idle", "new": "Active State"}},
                bot_token=token,
                chat_id=chat,
            )
            results["telegram"] = {"success": success}

    if channel in ("webhook", "all"):
        url = payload.webhook_url or dispatcher.generic_webhook_url
        if not url:
            results["webhook"] = {"success": False, "error": "No generic webhook URL configured."}
        else:
            success = await dispatcher.send_generic_webhook(
                payload={
                    "event": "test_ping",
                    "title": payload.title,
                    "message": payload.message,
                },
                webhook_url=url,
            )
            results["webhook"] = {"success": success}

    any_success = any(r.get("success") for r in results.values() if isinstance(r, dict))
    return {
        "success": any_success,
        "channel_tested": channel,
        "details": results,
    }
