"""Shared LLM client — uses Groq (Llama 3.3 70B) for fast, free inference."""

import json
import logging
import re
from pathlib import Path

import yaml

logger = logging.getLogger(__name__)

PROJECT_ROOT = Path(__file__).resolve().parent
CONFIG_PATH = PROJECT_ROOT / "config.yaml"

_client = None


def _load_config() -> dict:
    try:
        with open(CONFIG_PATH, "r") as f:
            return yaml.safe_load(f) or {}
    except Exception:
        return {}


def _get_client():
    """Lazy-init and return the Groq client. Returns None if unavailable."""
    global _client

    if _client is not None:
        return _client

    cfg = _load_config()
    api_key = cfg.get("groq", {}).get("api_key", "")
    if not api_key:
        logger.info("No Groq API key configured — will use template fallback")
        return None

    try:
        from groq import Groq
        _client = Groq(api_key=api_key)
        logger.info("Groq client ready")
        return _client
    except Exception as exc:
        logger.warning("Failed to init Groq client: %s — falling back to templates", exc)
        return None


def generate(prompt: str) -> str:
    """Send a prompt to Groq and return the text response.

    Returns empty string on failure (caller should fall back to templates).
    """
    client = _get_client()
    if client is None:
        return ""

    cfg = _load_config()
    model = cfg.get("groq", {}).get("model", "llama-3.3-70b-versatile")

    try:
        response = client.chat.completions.create(
            model=model,
            messages=[{"role": "user", "content": prompt}],
            temperature=0.7,
            max_tokens=4096,
        )
        return response.choices[0].message.content.strip()
    except Exception as exc:
        logger.warning("Groq generate failed: %s — falling back to templates", exc)
        return ""


def generate_json(prompt: str) -> dict:
    """Send a prompt to Groq and parse the JSON response.

    Returns empty dict on failure.
    """
    raw = generate(prompt)
    if not raw:
        return {}

    # Try markdown code block first
    code_block = re.search(r"```(?:json)?\s*\n(.*?)\n```", raw, re.DOTALL)
    if code_block:
        try:
            return json.loads(code_block.group(1).strip())
        except json.JSONDecodeError:
            pass

    # Try raw JSON
    brace = re.search(r"\{.*\}", raw, re.DOTALL)
    if brace:
        try:
            return json.loads(brace.group(0).strip())
        except json.JSONDecodeError:
            pass

    logger.warning("Could not parse JSON from Groq output: %s...", raw[:200])
    return {}
