"""GigaChat client - the only language model this application uses.

Plain `requests` POST to GIGACHAT_URL + CHAT_ENDPOINT with mutual TLS: cert=(GIGACHAT_CERT, GIGACHAT_KEY), verify=GIGACHAT_CHAIN.
TLS verification is never switched off. Multi-turn `chat()` (the agents keep history), retries with back-off on transient errors."""
import os
import time
from typing import Any, Dict, List, Optional

import requests

from src.config import settings as S
from src.config.logging_config import get_logger
from src.prompts.system_prompts import get_system_prompt

log = get_logger(__name__)
RETRY_STATUS = (429, 500, 502, 503, 504)


class LLMError(Exception):
    """Any failure to get an answer from GigaChat (configuration, network, HTTP, bad response)."""


class GigaChatClient:
    is_offline = False
    name = "GigaChat"

    def __init__(self, base_url=None, cert=None, key=None, chain=None, endpoint=None, timeout=None, retries=None):
        self.base_url = base_url or S.GIGACHAT_URL
        self.chat_endpoint = endpoint or S.CHAT_ENDPOINT
        self.cert = (cert or S.GIGACHAT_CERT, key or S.GIGACHAT_KEY)
        self.verify = chain or S.GIGACHAT_CHAIN
        self.model = S.GIGACHAT_MODEL
        self.timeout = timeout or S.LLM_TIMEOUT
        self.retries = max(1, retries or S.LLM_RETRIES)

    def problems(self) -> List[str]:
        """What is missing before GigaChat can be called (empty list = ready)."""
        out = [] if self.base_url else ["GIGACHAT_URL is not set"]
        for label, path in (("GIGACHAT_CERT", self.cert[0]), ("GIGACHAT_KEY", self.cert[1]), ("GIGACHAT_CHAIN", self.verify)):
            if not path or not os.path.exists(path):
                out.append(f"{label} file not found: {path}")
        return out

    def generate_response(self, user_content: str, task: str = "default", context: str = "", model: Optional[str] = None,
                          temperature: Optional[float] = None, n: int = 1) -> Dict[str, Any]:
        """One question with the task's system prompt -> raw API JSON."""
        content = f"{context}\n\n{user_content}" if context else user_content
        return self._post([{"role": "system", "content": get_system_prompt(task)}, {"role": "user", "content": content}], model, temperature, n)

    @staticmethod
    def extract_generated_text(api_response: Dict[str, Any]) -> str:
        try:
            choices = api_response.get("choices") or []
            return choices[0].get("message", {}).get("content", "") if choices else ""
        except (AttributeError, IndexError, TypeError) as e:
            raise LLMError(f"Failed to extract text from API response: {e}")

    def chat(self, messages: List[Dict[str, str]], task: Optional[str] = None, temperature: Optional[float] = None,
             model: Optional[str] = None, n: int = 1) -> str:
        """Multi-turn chat -> text. `task` is accepted so every engine (and the test doubles) share one call style."""
        return self.extract_generated_text(self._post(messages, model, temperature, n))

    def _post(self, messages, model, temperature, n) -> Dict[str, Any]:
        issues = self.problems()
        if issues:
            raise LLMError("GigaChat is not configured: " + "; ".join(issues))
        payload = {"model": model or self.model, "messages": messages, "n": n,
                   "temperature": S.LLM_TEMPERATURE if temperature is None else temperature}
        last = None
        for attempt in range(1, self.retries + 1):
            try:
                r = requests.post(self.base_url + self.chat_endpoint, json=payload, headers={"Accept": "application/json"},
                                  cert=self.cert, verify=self.verify, timeout=self.timeout)
                if r.status_code == 200:
                    return r.json()
                last = f"HTTP {r.status_code}: {r.text[:300]}"
                if r.status_code not in RETRY_STATUS:
                    break
            except (requests.ConnectionError, requests.Timeout) as e:
                last = f"{type(e).__name__}: {e}"
            except (requests.RequestException, ValueError) as e:
                last = f"{type(e).__name__}: {e}"
                break
            log.warning("GigaChat attempt %d/%d failed: %s", attempt, self.retries, last)
            if attempt < self.retries:
                time.sleep(min(2 ** attempt, 8))
        raise LLMError(f"GigaChat request failed: {last}")
