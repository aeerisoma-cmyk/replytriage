"""Rule-based classifier for replies to outreach email.

Order matters. Safety categories come first: a bounce or an opt-out must never be
read as "interested" just because the message also says "thanks" or "love".
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

CATEGORIES = (
    "bounce",
    "opt_out",
    "out_of_office",
    "review_copy",
    "interested",
    "declined",
    "other",
)

# (category, weight, regex). Weight is how sure a hit makes us.
RULES: list[tuple[str, float, str]] = [
    # opt-out: explicit requests to stop. These go on the suppression list.
    ("opt_out", 0.98, r"\bunsubscribe\b"),
    ("opt_out", 0.98, r"\b(remove|take)\s+(me|us|my\s+(email|address))\b.{0,30}\b(list|mailing|database)\b"),
    ("opt_out", 0.97, r"\b(stop|quit|cease)\s+(emailing|e-mailing|contacting|writing|messaging|sending)\b"),
    ("opt_out", 0.97, r"\bdo\s*not\s+(email|contact|write|message)\s+(me|us)\b"),
    ("opt_out", 0.97, r"\bdon'?t\s+(email|contact|write|message)\s+(me|us)\b"),
    ("opt_out", 0.95, r"\b(never|no\s+more)\s+(email|contact|write)\s*(me|us)?\b"),
    ("opt_out", 0.9, r"\b(gdpr|erase\s+my\s+data|delete\s+my\s+(data|details|information))\b"),
    ("opt_out", 0.9, r"\breport(ed)?\s+(you\s+)?(as\s+)?spam\b"),
    # bounces: mail system messages
    ("bounce", 0.99, r"\bmail\s+delivery\s+(failed|subsystem)\b"),
    ("bounce", 0.99, r"\bundeliver(able|ed)\b"),
    ("bounce", 0.98, r"\b(delivery|delivery\s+status)\s+(notification|failure)\b"),
    ("bounce", 0.98, r"\b(user|mailbox|recipient|address)\s+(unknown|not\s+found|does\s+not\s+exist|rejected)\b"),
    ("bounce", 0.95, r"\b550\s*5\.\d\.\d\b|\b5\.1\.1\b"),
    ("bounce", 0.9, r"\bwas\s+not\s+delivered\b"),
    # out of office: auto replies
    ("out_of_office", 0.97, r"\bout\s+of\s+(the\s+)?office\b"),
    ("out_of_office", 0.96, r"\bauto(matic)?[\s-]*(reply|response|responder)\b"),
    ("out_of_office", 0.93, r"\b(on|away\s+on)\s+(annual\s+)?(leave|vacation|holiday|sabbatical)\b"),
    ("out_of_office", 0.9, r"\bi\s+(will|'ll)\s+(be\s+)?(back|return(ing)?)\s+(on|in|after)\b"),
    ("out_of_office", 0.88, r"\blimited\s+(access\s+to\s+)?email\b"),
    # review copy requests (for a book, a product, a tool)
    ("review_copy", 0.96, r"\b(review|advance|advanced|arc|reader|free|digital|e-?book)\s+cop(y|ies)\b"),
    ("review_copy", 0.94, r"\bsend\s+(me|us)\s+(a|the|your)\s+(copy|pdf|epub|file|sample|ebook|book)\b"),
    ("review_copy", 0.92, r"\b(can|could|may)\s+i\s+(get|have|see|read|receive)\s+(a|the|your)\s+(copy|sample|pdf|epub|ebook|book)\b"),
    ("review_copy", 0.9, r"\b(happy|glad|willing)\s+to\s+review\b|\bwould\s+(like|love)\s+to\s+review\b"),
    # interested
    ("interested", 0.9, r"\b(sounds|looks)\s+(great|good|interesting|fun|helpful|useful)\b"),
    ("interested", 0.9, r"\b(i'?m|i\s+am|we'?re|we\s+are)\s+(very\s+|really\s+)?interested\b"),
    ("interested", 0.88, r"\b(tell|send)\s+(me|us)\s+more\b|\bmore\s+(info|information|details)\b"),
    ("interested", 0.85, r"\b(let'?s|can\s+we|could\s+we)\s+(talk|chat|schedule|set\s+up|book|hop\s+on)\b"),
    ("interested", 0.85, r"\b(i'?d|i\s+would|we'?d)\s+(love|like)\s+to\b"),
    ("interested", 0.8, r"\b(yes|yep|sure)[,.!\s]+(please|go\s+ahead|send|i'?m\s+in|let'?s)\b"),
    ("interested", 0.75, r"\b(pricing|price\s+list|rates|how\s+much)\b"),
    # polite no
    ("declined", 0.95, r"\bnot\s+(really\s+)?interested\b"),
    ("declined", 0.92, r"\b(no\s+thanks?|no\s+thank\s+you|not\s+for\s+me|not\s+a\s+fit|pass\s+on\s+this|i'?ll\s+pass|we'?ll\s+pass)\b"),
    ("declined", 0.88, r"\b(not\s+(a\s+)?(good\s+)?(time|priority)|no\s+(budget|bandwidth|capacity))\b"),
    ("declined", 0.85, r"\b(already\s+(have|use|work\s+with)|we\s+have\s+(one|something)\s+already)\b"),
    ("declined", 0.8, r"\bnot\s+(taking\s+on|accepting|looking\s+for|seeking)\b"),
]

_COMPILED = [(c, w, re.compile(p, re.I | re.S)) for c, w, p in RULES]

# Mail systems say who they are in the sender address.
_BOUNCE_SENDERS = re.compile(r"^(mailer-daemon|postmaster|mail-daemon|no-?reply-?bounce)@|^bounces?[+@-]", re.I)
_AUTO_HEADER = re.compile(r"auto-(replied|generated)|auto_submitted|vacation", re.I)

_QUOTE_CUT = re.compile(
    r"^(on .{5,120} wrote:|-{2,}\s*original message\s*-{2,}|from:\s.+|_{5,}|-----\s*forwarded)",
    re.I,
)


@dataclass
class Result:
    category: str
    confidence: float
    reasons: list[str] = field(default_factory=list)
    source: str = "rules"

    def to_dict(self) -> dict:
        return {
            "category": self.category,
            "confidence": round(self.confidence, 2),
            "reasons": self.reasons,
            "source": self.source,
        }


def strip_quoted(body: str) -> str:
    """Keep only what the person just wrote: drop quoted history and signatures."""
    kept: list[str] = []
    for line in body.splitlines():
        s = line.strip()
        if s.startswith(">"):
            continue
        if _QUOTE_CUT.match(s):
            break
        if s == "--" or s == "-- ":
            break
        kept.append(line)
    return "\n".join(kept).strip()


_EMAIL = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")


def bounced_address(message: dict) -> str | None:
    """The address that failed, read from the bounce body (not the mailer-daemon sender)."""
    body = str(message.get("body", ""))
    m = re.search(r"final-recipient:\s*rfc822;\s*(\S+@\S+)", body, re.I)
    if m:
        return m.group(1).strip("<>.,;").lower()
    sender = str(message.get("from", "")).lower()
    for a in _EMAIL.findall(body):
        a = a.lower()
        if a not in sender and not _BOUNCE_SENDERS.search(a):
            return a
    return None


def classify(message: dict) -> Result:
    """Classify one reply. `message` keys: from, subject, body, headers (optional dict)."""
    sender = str(message.get("from", "")).strip()
    addr = re.sub(r".*<([^>]+)>.*", r"\1", sender).strip().lower()
    subject = str(message.get("subject", ""))
    body = strip_quoted(str(message.get("body", "")))
    headers = {str(k).lower(): str(v) for k, v in (message.get("headers") or {}).items()}
    text = f"{subject}\n{body}"

    hits: dict[str, tuple[float, list[str]]] = {}
    for cat, weight, rx in _COMPILED:
        m = rx.search(text)
        if m:
            best, why = hits.get(cat, (0.0, []))
            hits[cat] = (max(best, weight), why + [m.group(0).strip()[:60]])

    if _BOUNCE_SENDERS.search(addr):
        best, why = hits.get("bounce", (0.0, []))
        hits["bounce"] = (max(best, 0.99), why + [f"sender {addr}"])
    if headers.get("auto-submitted", "no").lower() != "no" or _AUTO_HEADER.search(
        headers.get("x-autoreply", "") + headers.get("precedence", "")
    ):
        best, why = hits.get("out_of_office", (0.0, []))
        if "bounce" not in hits:
            hits["out_of_office"] = (max(best, 0.95), why + ["auto-reply header"])

    for cat in CATEGORIES:  # precedence order
        if cat in hits and cat != "other":
            # a polite "no" beats a stray "sounds interesting" in the same mail
            if cat == "interested" and "declined" in hits and hits["declined"][0] >= hits["interested"][0] - 0.05:
                continue
            conf, why = hits[cat]
            return Result(cat, conf, why)
    return Result("other", 0.3, ["no rule matched"])
