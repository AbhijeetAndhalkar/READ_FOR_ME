import os
import httpx
import logging
from app.core.config import get_settings

settings = get_settings()
logger = logging.getLogger(__name__)

class APIError(Exception):
    """Custom exception for API errors."""
    def __init__(self, message, status_code=None):
        super().__init__(message)
        self.status_code = status_code

class GroqProvider:
    def __init__(self):
        self.api_key = settings.GROQ_API_KEY
        self.base_url = settings.GROQ_BASE_URL
        if not self.api_key:
            logger.warning("GROQ_API_KEY not set. AI features may not work.")

        self.headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json"
        }

    async def _make_request(self, endpoint, payload):
        url = f"{self.base_url}/{endpoint}"
        async with httpx.AsyncClient() as client:
            try:
                response = await client.post(url, headers=self.headers, json=payload, timeout=30.0)
                if response.status_code != 200:
                     logger.error(f"Groq API Error: {response.status_code} - {response.text}")
                     raise APIError(f"API returned status {response.status_code}", response.status_code)
                return response.json()
            except httpx.RequestError as e:
                logger.error(f"Request error: {e}")
                raise APIError(f"Network error: {str(e)}")

    def _normalize_chat_response(self, response_json):
        choice = response_json["choices"][0]
        message_content = choice["message"]["content"]
        usage = response_json.get("usage", {})
        model = response_json.get("model", "unknown")
        
        return {
            "text": message_content,
            "usage": {
                "input_tokens": usage.get("prompt_tokens"),
                "output_tokens": usage.get("completion_tokens"),
                "total_tokens": usage.get("total_tokens")
            },
            "model": model
        }

    async def chat(self, messages, opts=None):
        opts = opts or {}
        payload = {
            "messages": messages,
            "model": opts.get("model", "llama3-8b-8192"),
            **opts
        }
        response_json = await self._make_request("chat/completions", payload)
        return self._normalize_chat_response(response_json)
