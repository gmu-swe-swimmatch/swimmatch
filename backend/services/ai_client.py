"""Connection to the Patriot AI service (GMU's AI platform).

This module only knows how to send a prompt to Patriot AI and get text back. What to ask, and
what context to include, is decided in backend/services/ai_assistant.py.

Configure it with three settings (see .env.example), taken from your Patriot AI API project at
https://patriotai.gmu.edu/chat/account-settings/api-projects:

    PATRIOT_AI_BASE_URL   the API address shown for the project
    PATRIOT_AI_API_KEY    the project's API key (never commit it)
    PATRIOT_AI_MODEL      the model name to use

The request uses the OpenAI-style "chat completions" format that most university AI gateways
accept. If the API project page documents a different format, only `_build_request` and
`_read_answer` below need to change.
"""
import json
import urllib.error
import urllib.request

from flask import current_app


class AIServiceError(Exception):
    """The AI service could not answer. The message is safe to show to users."""


class PatriotAIClient:
    def __init__(self, base_url, api_key, model, timeout=20):
        self.base_url = (base_url or "").rstrip("/")
        self.api_key = api_key or ""
        self.model = model or ""
        self.timeout = timeout

    @classmethod
    def from_app_config(cls):
        cfg = current_app.config
        return cls(cfg.get("PATRIOT_AI_BASE_URL"), cfg.get("PATRIOT_AI_API_KEY"), cfg.get("PATRIOT_AI_MODEL"))

    @property
    def is_configured(self):
        return bool(self.base_url and self.api_key and self.model)

    def complete(self, system_prompt, user_prompt):
        """Send the prompts to Patriot AI and return the answer text."""
        if not self.is_configured:
            raise AIServiceError("The AI assistant isn't set up yet. Please try again later.")
        request = self._build_request(system_prompt, user_prompt)
        try:
            with urllib.request.urlopen(request, timeout=self.timeout) as response:
                payload = json.loads(response.read().decode("utf-8"))
        except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as error:
            current_app.logger.warning("Patriot AI request failed: %s", error)
            raise AIServiceError("The AI assistant is not responding right now. Please try again.") from error
        return self._read_answer(payload)

    def _build_request(self, system_prompt, user_prompt):
        body = {
            "model": self.model,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            "max_tokens": 350,
            "temperature": 0.3,
        }
        return urllib.request.Request(
            f"{self.base_url}/chat/completions",
            data=json.dumps(body).encode("utf-8"),
            headers={"Content-Type": "application/json", "Authorization": f"Bearer {self.api_key}"},
            method="POST",
        )

    @staticmethod
    def _read_answer(payload):
        try:
            text = payload["choices"][0]["message"]["content"]
        except (KeyError, IndexError, TypeError) as error:
            raise AIServiceError("The AI assistant gave an unexpected reply. Please try again.") from error
        text = (text or "").strip()
        if not text:
            raise AIServiceError("The AI assistant gave an empty reply. Please try again.")
        return text
