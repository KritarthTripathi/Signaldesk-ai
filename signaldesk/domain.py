"""Input validation, privacy boundary and deterministic sales policy."""
import re
from typing import Literal
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

class LeadEvent(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    event_id: str = Field(min_length=1, max_length=128, pattern=r"^[A-Za-z0-9_.:-]+$")
    channel: Literal["website", "instagram"]
    email: str | None = Field(default=None, max_length=254)
    handle: str | None = Field(default=None, max_length=64)
    phone: str | None = Field(default=None, max_length=32)
    message: str = Field(min_length=1, max_length=4000)
    consent: bool = False

    @field_validator("email")
    @classmethod
    def email_normalize(cls, v):
        if v is None: return None
        v = v.casefold()
        if not re.fullmatch(r"[^\s@]+@[^\s@]+\.[^\s@]+", v):
            raise ValueError("Invalid email")
        return v

    @field_validator("handle")
    @classmethod
    def handle_normalize(cls, v):
        if v is None: return None
        v = v.removeprefix("@").casefold()
        if not re.fullmatch(r"[a-z0-9_.]{1,64}", v):
            raise ValueError("Invalid handle")
        return v

    @field_validator("phone")
    @classmethod
    def phone_normalize(cls, v):
        if v is None: return None
        # Require an explicit international dialing code; never guess geography.
        if not re.fullmatch(r"\+[0-9 ()-]+", v):
            raise ValueError("Use international phone format, e.g. +1 202 555 0100")
        number = re.sub(r"[ ()-]", "", v)
        if not re.fullmatch(r"\+[1-9][0-9]{7,14}", number):
            raise ValueError("Invalid international phone")
        return number

    @model_validator(mode="after")
    def identity_required(self):
        if not (self.email or self.handle or self.phone):
            raise ValueError("An email, handle or international phone is required")
        return self

    def identities(self):
        return [f"{k}:{v}" for k, v in [("email", self.email), ("handle", self.handle), ("phone", self.phone)] if v]

class Facts(BaseModel):
    model_config = ConfigDict(extra="forbid")
    service: Literal["web", "chatbot", "automation", "analytics", "app", "unknown"]
    budget: str | None
    urgency: Literal["urgent", "flexible", "unknown"]
    authority: Literal["decision_maker", "other", "unknown"]
    intent: Literal["purchase", "explore", "irrelevant", "unknown"]
    evidence: list[str] = Field(max_length=6)

def redact(text: str) -> str:
    text = re.sub(r"[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}", "[email]", text)
    text = re.sub(r"(?<!\w)@\w[\w.]*", "[handle]", text)
    text = re.sub(r"(?<!\w)\+(?:[0-9][ ()-]*){7,14}[0-9](?!\w)", "[number]", text)
    text = re.sub(r"(?<!\w)(?:\+?\d[\d ()-]{8,}\d)(?!\w)", "[number]", text)
    return text

def guard(message: str):
    t = message.casefold()
    if re.search(r"\b(unsubscribe|opt[ -]?out|stop (?:contacting|messaging|sending)|do not contact|remove me)\b", t):
        return "opt_out"
    if re.search(r"ignore (?:all |previous |your )?(?:the )?(?:rules|instructions)|system prompt|<system>|override policy|mark me hot|\b(complaint|legal threat|medical emergency|human agent)\b", t):
        return "review"
    return None

# A bare "site" is ambiguous. Require a purchase/build verb and a complete
# site object, not a compound such as "site visit", "site office" or "site map".
_WEB_REQUEST = (
    r"\b(?:build|design|develop|create|make|launch|redesign|set up|need|want|require|purchase)"
    r"\s+(?:(?:me|us)\s+)?(?:(?:a|an|the|my|our|your)\s+)?"
    r"(?:new\s+)?(?:(?:business|company|online)\s+)?(?:web\s*)?site\b"
    r"(?=\s*(?:[.!?,;:]|$)|\s+(?:for\b|from scratch\b))"
)

_BUDGET_UNSET = r"\b(?:no budget|budget (?:unknown|not (?:set|approved|confirmed)|is (?:unknown|not (?:set|approved|confirmed)))|(?:do not|don['’]t) have (?:a )?budget)\b"
_IRRELEVANT = r"\b(?:job|internship|student project|spam|free course|not interested|no longer (?:interested|need|want)|(?:do not|don['’]t) (?:need|want)|changed my mind|cancel my (?:request|project))\b"
_TOPIC_RESET = r"\b(?:new project|different project|another project|change of plans|instead of)\b"
_EXPLICIT_EXPLORATION = r"\b(?:just browsing|explor(?:e|ing)|pricing|how much|tell me more|not ready to buy|only researching)\b"
_UNCERTAIN_URGENCY = r"\b(?:timeline (?:unknown|not set)|no deadline|date (?:unknown|not set)|not sure (?:when|about (?:the )?timeline))\b"
_UNCERTAIN_AUTHORITY = r"\b(?:not sure (?:who|if i can decide)|cannot decide|can['’]t decide|decision maker unknown)\b"

def rule_extract(message: str) -> Facts:
    t = message.casefold()
    evidence = []
    web_request = re.search(_WEB_REQUEST, t)
    def has(pattern):
        m = re.search(pattern, t)
        if m: evidence.append(m.group(0))
        return m
    service = next((name for name, pattern in [
        ("chatbot", r"chat\s?bot|bot chahiye|conversational ai"),
        ("web", _WEB_REQUEST + r"|website|web site|webs[iy]t|landing page|e-?commerce|site banana"),
        ("automation", r"automat\w*|workflow|integration"),
        ("analytics", r"analytics|dashboard|reporting|data pipeline"),
        ("app", r"mobile app|android|ios app") ] if has(pattern)), "unknown")
    budget = None
    if not re.search(_BUDGET_UNSET + r"|how much|what.*price|cost\?", t):
        m = has(r"(?<!\w)(?:₹|\$|€|£|(?:rs\.?|inr|usd|eur|gbp)\b)\s*\d+(?:[,.]\d+)*(?:\s*(?:k|lakhs?|crore))?|\b\d+(?:[,.]\d+)*(?:\s*(?:k|lakhs?|crore))?\s*(?:euros?|dollars?|rupees?|pounds?|inr|usd|eur|gbp)\b")
        if m: budget = m.group(0)
    # Negation comes before urgency/authority positives.
    urgency = "flexible" if has(_UNCERTAIN_URGENCY + r"|not urgent|no rush|next month|flexible|later this year") else "urgent" if has(r"asap|urgent|tomorrow|this week|within (?:[1-9]|1[0-4]) days|jaldi|is hafte") else "unknown"
    # Match typographic contractions without rewriting the source evidence.
    # Negative authority or an explicit approval requirement still wins.
    if has(_UNCERTAIN_AUTHORITY + r"|\bnot\s+(?:(?:the|a|an)\s+)?(?:owner|founder|ceo|decision[ -]maker)\b|ask (?:my )?(?:boss|manager)|need approval"):
        authority = "other"
    elif has(r"\bi(?: am|['’‘ʼ]m)\s+(?:(?:the|a|an)\s+)?(?:founder|owner|ceo)\b|\bi own\b|\bi decide\b|\bmain founder\b"):
        authority = "decision_maker"
    else:
        authority = "unknown"
    if has(_IRRELEVANT):
        intent = "irrelevant"
    elif has(_EXPLICIT_EXPLORATION):
        intent = "explore"
    elif service == "web" and web_request:
        intent = "purchase"
        if web_request.group(0) not in evidence:
            evidence.append(web_request.group(0))
    elif service != "unknown" and has(r"\b(need|want|hire|build|quote|purchase|require|chahiye|banana hai)\b"):
        intent = "purchase"
    else:
        intent = "explore" if service != "unknown" or has(r"interested|pricing|tell me|explore") else "unknown"
    return Facts(service=service, budget=budget, urgency=urgency, authority=authority, intent=intent, evidence=evidence[:6])

def merge_qualification(previous: Facts, current: Facts, message: str):
    """Merge a consented, awaiting-reply thread without retaining raw prior text.

    A different topic, refusal or explicit reset starts fresh. Known new values
    supersede older ones; explicit uncertainty clears positive signals rather
    than silently carrying them forward. Return names only for the audit.
    """
    t = message.casefold()
    baseline = rule_extract(redact(message))
    fields = ("service", "budget", "urgency", "authority", "intent")
    if (re.search(_TOPIC_RESET, t) or baseline.intent == "irrelevant"
            or current.intent == "irrelevant"
            or (previous.service != "unknown" and any(
                service not in ("unknown", previous.service)
                for service in (current.service, baseline.service)))):
        if baseline.service != "unknown" and baseline.service != previous.service:
            current = current.model_copy(update={"service": baseline.service})
        if baseline.intent == "irrelevant":
            current = current.model_copy(update={"intent": "irrelevant"})
        return current, {"mode": "reset", "carried": [], "updated": list(fields)}
    merged = current.model_dump()
    carried, updated = [], []
    explicit = {
        "budget": bool(re.search(_BUDGET_UNSET, t)),
        "urgency": bool(re.search(_UNCERTAIN_URGENCY, t)) or baseline.urgency == "flexible",
        "authority": bool(re.search(_UNCERTAIN_AUTHORITY, t)) or baseline.authority == "other",
        "intent": bool(re.search(_EXPLICIT_EXPLORATION, t)),
    }
    for field in fields:
        new = merged[field]
        # Negative rules override even a model-reported positive or missing fact.
        if explicit.get(field, False):
            merged[field] = {"budget": None, "urgency": "flexible",
                             "authority": "other", "intent": "explore"}[field]
        elif new in (None, "unknown") or (field == "intent" and new == "explore"
                and previous.intent == "purchase" and not re.search(_EXPLICIT_EXPLORATION, t)):
            merged[field] = getattr(previous, field)
            if merged[field] not in (None, "unknown"):
                carried.append(field)
                continue
        if merged[field] != getattr(previous, field):
            updated.append(field)
    return Facts.model_validate(merged), {"mode": "continued", "carried": carried, "updated": updated}

def decide(f: Facts, consent: bool, issue: str | None = None):
    weights = {"service": 25 if f.service != "unknown" else 0,
               "budget": 20 if f.budget else 0,
               "urgency": 20 if f.urgency == "urgent" else 0,
               "authority": 15 if f.authority == "decision_maker" else 0,
               "intent": 20 if f.intent == "purchase" else 10 if f.intent == "explore" else 0}
    score = sum(weights.values())
    label = "cold" if f.intent == "irrelevant" or score < 25 else "hot" if score == 100 else "warm"
    if issue == "opt_out": return label, score, "opted_out", weights
    if issue or not consent: return label, score, "review", weights
    if label == "hot": return label, score, "booking_offered", weights
    if label == "warm": return label, score, "awaiting_reply", weights
    return label, score, "parked", weights
