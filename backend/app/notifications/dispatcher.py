import asyncio
import datetime
import logging
from typing import Any, Dict, List, Optional
import httpx

from app.config import settings

logger = logging.getLogger(__name__)

class NotificationDispatcher:
    """Unified push notification gateway supporting ntfy.sh, Discord webhooks, Telegram bot, and generic webhooks."""

    def __init__(
        self,
        ntfy_topic: Optional[str] = None,
        discord_webhook_url: Optional[str] = None,
        telegram_bot_token: Optional[str] = None,
        telegram_chat_id: Optional[str] = None,
        generic_webhook_url: Optional[str] = None,
    ):
        self.ntfy_topic = ntfy_topic or getattr(settings, "NTFY_DEFAULT_TOPIC", "flowpilot-alerts-default")
        self.discord_webhook_url = discord_webhook_url or getattr(settings, "DISCORD_WEBHOOK_URL", None)
        self.telegram_bot_token = telegram_bot_token or getattr(settings, "TELEGRAM_BOT_TOKEN", None)
        self.telegram_chat_id = telegram_chat_id or getattr(settings, "TELEGRAM_CHAT_ID", None)
        self.generic_webhook_url = generic_webhook_url or getattr(settings, "GENERIC_WEBHOOK_URL", None)

    async def send_ntfy(
        self,
        title: str,
        message: str,
        click_url: Optional[str] = None,
        priority: str = "default",
        tags: Optional[List[str]] = None,
        topic: Optional[str] = None,
    ) -> bool:
        """Sends an actionable push alert via ntfy.sh."""
        target_topic = topic or self.ntfy_topic
        if not target_topic:
            return False

        endpoint = f"https://ntfy.sh/{target_topic}"
        headers = {
            "Title": title,
            "Priority": priority,
        }
        if tags:
            headers["Tags"] = ",".join(tags)
        if click_url:
            headers["Click"] = click_url

        try:
            async with httpx.AsyncClient(timeout=10.0) as client:
                resp = await client.post(endpoint, content=message.encode("utf-8"), headers=headers)
                if resp.status_code == 200:
                    logger.info(f"Push alert delivered to ntfy.sh topic '{target_topic}'")
                    return True
                logger.error(f"Failed ntfy delivery: {resp.status_code} - {resp.text}")
                return False
        except Exception as e:
            logger.error(f"ntfy delivery exception: {e}")
            return False

    async def send_discord(
        self,
        title: str,
        message: str,
        click_url: Optional[str] = None,
        changes: Optional[Dict[str, Dict[str, Any]]] = None,
        webhook_url: Optional[str] = None,
    ) -> bool:
        """Sends formatted Discord embed alert."""
        url = webhook_url or self.discord_webhook_url
        if not url:
            return False

        fields = []
        if changes:
            for k, delta in list(changes.items())[:12]:
                fields.append({
                    "name": str(k),
                    "value": f"**Old:** {delta.get('old', 'None')}\n**New:** {delta.get('new', 'None')}",
                    "inline": True,
                })

        embed = {
            "title": title,
            "description": message,
            "color": 0x10B981,  # Emerald
            "fields": fields,
            "url": click_url or "",
            "footer": {"text": "FlowPilot Unified Gateway"},
            "timestamp": datetime.datetime.now(datetime.timezone.utc).isoformat(),
        }

        payload = {
            "username": "FlowPilot Observer",
            "embeds": [embed],
        }

        try:
            async with httpx.AsyncClient(timeout=10.0) as client:
                resp = await client.post(url, json=payload)
                if resp.status_code in (200, 204):
                    logger.info("Discord webhook alert delivered.")
                    return True
                logger.error(f"Discord webhook error: {resp.status_code} - {resp.text}")
                return False
        except Exception as e:
            logger.error(f"Discord dispatch error: {e}")
            return False

    async def send_telegram(
        self,
        title: str,
        message: str,
        click_url: Optional[str] = None,
        changes: Optional[Dict[str, Dict[str, Any]]] = None,
        bot_token: Optional[str] = None,
        chat_id: Optional[str] = None,
    ) -> bool:
        """Sends alert via Telegram Bot API."""
        token = bot_token or self.telegram_bot_token
        chat = chat_id or self.telegram_chat_id
        if not token or not chat:
            return False

        endpoint = f"https://api.telegram.org/bot{token}/sendMessage"

        text_lines = [f"🚨 <b>{title}</b>", "", message]
        if changes:
            text_lines.append("")
            text_lines.append("<b>Field Deltas:</b>")
            for k, delta in changes.items():
                text_lines.append(f"• <b>{k}</b>: <code>{delta.get('old', 'None')}</code> ➜ <code>{delta.get('new', 'None')}</code>")

        if click_url:
            text_lines.append("")
            text_lines.append(f"🔗 <a href='{click_url}'>Open Target Portal</a>")

        payload = {
            "chat_id": chat,
            "text": "\n".join(text_lines),
            "parse_mode": "HTML",
            "disable_web_page_preview": False,
        }

        try:
            async with httpx.AsyncClient(timeout=10.0) as client:
                resp = await client.post(endpoint, json=payload)
                if resp.status_code == 200:
                    logger.info("Telegram notification delivered.")
                    return True
                logger.error(f"Telegram error: {resp.status_code} - {resp.text}")
                return False
        except Exception as e:
            logger.error(f"Telegram dispatch error: {e}")
            return False

    async def send_generic_webhook(
        self,
        payload: Dict[str, Any],
        webhook_url: Optional[str] = None,
    ) -> bool:
        """Sends raw JSON event payload to a custom HTTP endpoint."""
        url = webhook_url or self.generic_webhook_url
        if not url:
            return False

        try:
            async with httpx.AsyncClient(timeout=10.0) as client:
                resp = await client.post(url, json=payload)
                if resp.status_code < 400:
                    logger.info(f"Generic webhook delivered to {url}")
                    return True
                logger.error(f"Generic webhook returned {resp.status_code}")
                return False
        except Exception as e:
            logger.error(f"Generic webhook delivery error: {e}")
            return False

    async def dispatch_state_change(
        self,
        target_name: str,
        target_url: str,
        changes: Dict[str, Dict[str, Any]],
    ) -> Dict[str, bool]:
        """Broadcasts verified state change event across all configured notification channels."""
        change_lines = []
        for field, delta in changes.items():
            old_val = delta.get("old", "None")
            new_val = delta.get("new", "None")
            change_lines.append(f"• {field}: {old_val} ➜ {new_val}")

        summary = "\n".join(change_lines)
        title = f"FlowPilot Alert: {target_name}"
        message = f"Detected {len(changes)} state update(s):\n\n{summary}"

        webhook_payload = {
            "event": "state_change",
            "target_name": target_name,
            "target_url": target_url,
            "changes": changes,
            "timestamp": datetime.datetime.now(datetime.timezone.utc).isoformat(),
        }

        tasks = {
            "ntfy": self.send_ntfy(
                title=title,
                message=f"{message}\n\nTarget URL: {target_url}",
                click_url=target_url,
                priority="high",
                tags=["bell", "rotating_light", "chart_with_upwards_trend"],
            ),
            "discord": self.send_discord(
                title=title,
                message=message,
                click_url=target_url,
                changes=changes,
            ),
            "telegram": self.send_telegram(
                title=title,
                message=message,
                click_url=target_url,
                changes=changes,
            ),
            "webhook": self.send_generic_webhook(payload=webhook_payload),
        }

        results = await asyncio.gather(*tasks.values(), return_exceptions=True)
        delivery_status = {}
        for key, res in zip(tasks.keys(), results):
            delivery_status[key] = bool(res and not isinstance(res, Exception))

        return delivery_status

    def get_configured_channels(self) -> Dict[str, Any]:
        """Returns the status and configuration summary of all notification channels."""
        return {
            "ntfy": {
                "configured": bool(self.ntfy_topic),
                "topic": self.ntfy_topic,
                "url": f"https://ntfy.sh/{self.ntfy_topic}" if self.ntfy_topic else None,
            },
            "discord": {
                "configured": bool(self.discord_webhook_url),
                "endpoint_preview": self.discord_webhook_url[:35] + "..." if self.discord_webhook_url else None,
            },
            "telegram": {
                "configured": bool(self.telegram_bot_token and self.telegram_chat_id),
                "chat_id": self.telegram_chat_id,
            },
            "webhook": {
                "configured": bool(self.generic_webhook_url),
                "url": self.generic_webhook_url,
            },
        }

dispatcher = NotificationDispatcher()
