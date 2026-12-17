import base64
import json
import logging
from pathlib import Path
from typing import Any, Dict, List, Optional, Union
import httpx

from app.config import settings

logger = logging.getLogger(__name__)

class VisionAgent:
    """Multimodal Vision-Language Model (VLM) extractor using visual grounding."""

    def __init__(
        self,
        api_key: Optional[str] = None,
        model: Optional[str] = None,
    ):
        self.api_key = api_key or settings.GEMINI_API_KEY
        self.model = model or getattr(settings, "GEMINI_MODEL", "gemini-2.5-flash")

    async def extract_from_image(
        self,
        image_source: Union[str, Path, bytes],
        prompt: str,
        schema_fields: Optional[List[str]] = None,
    ) -> Dict[str, Any]:
        """Runs multimodal visual extraction against a screenshot image."""
        # 1. Resolve image to base64
        if isinstance(image_source, (str, Path)):
            path = Path(image_source)
            if not path.is_file():
                return {"error": f"Screenshot file '{path}' does not exist.", "success": False}
            with open(path, "rb") as f:
                image_bytes = f.read()
        else:
            image_bytes = image_source

        b64_image = base64.b64encode(image_bytes).decode("utf-8")

        # 2. Check if API Key is configured
        if not self.api_key:
            logger.info("GEMINI_API_KEY not configured. Returning deterministic VLM preview response.")
            return self._build_simulated_response(prompt, schema_fields, len(image_bytes))

        # 3. Build Gemini Vision REST API call
        endpoint = f"https://generativelanguage.googleapis.com/v1beta/models/{self.model}:generateContent?key={self.api_key}"

        instruction = (
            "You are FlowPilot Vision Extractor, an autonomous visual web observer. "
            "Analyze the provided full-page webpage screenshot carefully. "
            "Extract structured data corresponding to the user's request. "
            "Return ONLY valid JSON without markdown fences."
        )
        if schema_fields:
            fields_str = ", ".join(f'"{f}"' for f in schema_fields)
            instruction += f"\nYour JSON object MUST contain the following keys: [{fields_str}]."

        user_content = f"{instruction}\n\nTask: {prompt}"

        payload = {
            "contents": [
                {
                    "parts": [
                        {"text": user_content},
                        {
                            "inline_data": {
                                "mime_type": "image/png",
                                "data": b64_image,
                            }
                        },
                    ]
                }
            ],
            "generationConfig": {
                "responseMimeType": "application/json",
                "temperature": 0.1,
            },
        }

        try:
            async with httpx.AsyncClient(timeout=30.0) as client:
                resp = await client.post(endpoint, json=payload)
                if resp.status_code != 200:
                    logger.error(f"Gemini API returned error: {resp.status_code} - {resp.text}")
                    return {
                        "success": False,
                        "error": f"Gemini Vision API error ({resp.status_code}): {resp.text[:300]}",
                    }

                data = resp.json()
                raw_text = (
                    data.get("candidates", [{}])[0]
                    .get("content", {})
                    .get("parts", [{}])[0]
                    .get("text", "{}")
                )

                parsed_json = json.loads(raw_text)
                return {
                    "success": True,
                    "model": self.model,
                    "extracted_data": parsed_json,
                }
        except json.JSONDecodeError:
            return {
                "success": True,
                "model": self.model,
                "extracted_data": {"raw_response": raw_text},
            }
        except Exception as e:
            logger.error(f"Failed to query Gemini Vision API: {e}")
            return {"success": False, "error": str(e)}

    def _build_simulated_response(
        self, prompt: str, schema_fields: Optional[List[str]], image_size: int
    ) -> Dict[str, Any]:
        """Constructs an informative structured simulation when GEMINI_API_KEY is not set."""
        mock_data = {}
        if schema_fields:
            for f in schema_fields:
                mock_data[f] = f"[Visual extraction for '{f}']"
        else:
            mock_data = {
                "visual_status": "Observed",
                "detected_cards_count": 3,
                "primary_headline": "Detected Page Header via Viewport Grounding",
                "primary_call_to_action": "Button Grounded",
            }

        return {
            "success": True,
            "mode": "simulated_vlm_preview",
            "model": f"{self.model} (API Key Required for live inference)",
            "notice": "To activate live Gemini multimodal extraction, add GEMINI_API_KEY to your backend/.env file.",
            "prompt": prompt,
            "image_size_bytes": image_size,
            "extracted_data": mock_data,
        }

vision_agent = VisionAgent()
