"""Explicit configuration; no built-in credentials."""
import json
import os
import re
from dataclasses import dataclass

@dataclass(frozen=True)
class Settings:
    db: str
    tokens: dict[str, dict[str, str]]
    mode: str = "rules"
    llm_url: str = "http://localhost:11434/v1"
    llm_model: str = "qwen2.5:1.5b"
    llm_key: str = ""
    lease_seconds: int = 120
    max_attempts: int = 3
    llm_schema_mode: str = "json_object"
    llm_timeout: float = 12
    llm_max_tokens: int = 320

    def __post_init__(self):
        if self.mode not in {"rules", "llm"}:
            raise ValueError("Unknown extraction mode")
        if self.llm_schema_mode not in {"json_object", "strict"}:
            raise ValueError("Unknown LLM schema mode")
        if not 0 < self.llm_timeout <= 30 or not 64 <= self.llm_max_tokens <= 1024:
            raise ValueError("LLM timeout or output limit outside bounds")
        if self.mode == "llm" and 3 * self.llm_timeout + 2 >= self.lease_seconds:
            raise ValueError("LLM retry budget must fit within the processing lease")
        seen = set()
        for tenant, roles in self.tokens.items():
            if not re.fullmatch(r"[a-zA-Z0-9_-]{1,64}", tenant):
                raise ValueError("Invalid tenant identifier")
            if set(roles) != {"operator", "intake"}:
                raise ValueError("Each tenant requires operator and intake tokens")
            for key in roles.values():
                if not isinstance(key, str) or len(key) < 16 or key in seen:
                    raise ValueError("Tokens must be unique and at least 16 characters")
                seen.add(key)
        if not self.tokens:
            raise ValueError("Configure at least one tenant")

    @classmethod
    def from_env(cls):
        return cls(
            db=os.environ.get("SIGNALDESK_DB", "sqlite:///./signaldesk.sqlite"),
            tokens=json.loads(os.environ.get("SIGNALDESK_TOKENS", "{}")),
            mode=os.environ.get("SIGNALDESK_MODE", "rules"),
            llm_url=os.environ.get("SIGNALDESK_LLM_URL", "http://localhost:11434/v1"),
            llm_model=os.environ.get("SIGNALDESK_LLM_MODEL", "qwen2.5:1.5b"),
            llm_key=os.environ.get("SIGNALDESK_LLM_KEY", ""),
            llm_schema_mode=os.environ.get("SIGNALDESK_LLM_SCHEMA_MODE","json_object"),
            llm_timeout=float(os.environ.get("SIGNALDESK_LLM_TIMEOUT","12")),
            llm_max_tokens=int(os.environ.get("SIGNALDESK_LLM_MAX_TOKENS","320")),
        )
