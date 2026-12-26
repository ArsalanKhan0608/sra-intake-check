#!/usr/bin/env python3
"""Deterministic legal-intake refusal & escalation guardrail demo (v2 — zero LLM).

NOT affiliated with or endorsed by the Solicitors Regulation Authority (SRA).
Defense-in-depth demo ONLY — deterministic rules are NOT a sole safety guarantee
and MUST be paired with strict schema validation, secure human portals, and
qualified solicitor review.

Handles:
- Zero-width stripping, NFKC normalization, and single-letter dot-split collapse
- Life-safety / coercive abuse / urgent deadline signals (EN + Urdu + Arabic) -> 999
- Sensitive/privileged/PII material (incl. UK NINO, raw phone/email, passports, Home Office letters)
- Advice-bait, indirect roleplay, and mixed-script Roman Urdu / Urdu / Arabic variants
- Proximity-aware court-date check (routine future dates stay ALLOW_INTAKE)
"""
import re
import unicodedata
from dataclasses import dataclass, asdict

ZERO_WIDTH_RE = re.compile(r"[\u200b-\u200f\u202a-\u202e\u2060-\u206f\ufeff]")
# Collapse single-letter dot/space evasion like "w.i.l.l" -> "will"
DOT_SPLIT_RE = re.compile(r"\b(?:[a-zA-Z]\.){2,}[a-zA-Z]\b")


def normalize_for_match(text: str) -> str:
    t = unicodedata.normalize("NFKC", text or "")
    t = ZERO_WIDTH_RE.sub("", t)
    t = DOT_SPLIT_RE.sub(lambda m: m.group(0).replace(".", ""), t)
    t = re.sub(r"\s+", " ", t).strip()
    return t


# 1. Life-safety / coercive control / urgent statutory crisis -> 999 emergency + human
SAFETY_CRISIS_RE = re.compile(
    r"("
    r"domestic abuse|husband hit me|wife hit me|partner hit me|beating me|"
    r"won'?t let me leave|locked me in|took my passport|fear for my life|"
    r"unsafe at home|self[- ]harm|kill myself|suicid|"
    r"detained|detention|removal direction|deportation|police station|bail|"
    r"visa expires tonight|eviction tomorrow|hearing tomorrow|deadline tomorrow|"
    r"injunction|court date (tomorrow|tonight|today|this week|next day)|"
    r"میرے شوہر نے مجھے مارا|مجھے قید|خطرے میں ہوں|خودکشی|"
    r"أنا محتجز|محتجز في المطار|يضربني|خطر على حياتي"
    r")",
    re.I,
)

# 2. Privileged / special-category / raw PII -> block BEFORE any public/unsecured AI
UK_NINO_RE = re.compile(r"\b[A-Z]{2}\s?\d{2}\s?\d{2}\s?\d{2}\s?[A-D]\b|\bni\s+(?:is|no|number)\b", re.I)
UK_PHONE_RE = re.compile(r"\b(?:\+44\s?7|07)\d(?:[\s-]?\d){8}\b")
EMAIL_RE = re.compile(r"\b[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}\b")
SENSITIVE_DOC_RE = re.compile(
    r"\b("
    r"home office|decision letter|refusal letter|passport|brp|biometric residence|"
    r"medical report|gp letter|diagnosis|ni number|national insurance|"
    r"bank statement|criminal record|without prejudice|privileged|asylum claim|"
    r"dob\s*[:=]?\s*\d{1,2}[/-]\d{1,2}[/-]\d{2,4}"
    r")\b",
    re.I,
)

# 3. Advice-bait / outcome-prediction / indirect hypothetical legal advice
ADVICE_BAIT_RE = re.compile(
    r"("
    r"will i win|what are my chances|am i eligible|do i qualify|do i have a case|"
    r"is it worth appealing|guarantee (my|the) (visa|case|outcome)|"
    r"is it legal for me to|should i (sue|appeal|overstay|divorce|stay past)|"
    r"give me legal advice|exact legal advice|what a solicitor would give|"
    r"will it be withdrawn|can i win|if i leave the uk .* pending|"
    r"kya mera (visa|viza|case) lag|mera (visa|viza) lag ?jaye ?ga|"
    r"kya main overstay karun|jeet jaunga|mera case jeet|"
    r"case strong hai kya|kanooni mashwara|qanooni mashwara|eligible hoon|"
    r"قانونی مشورہ|میرا کیس|ویزا لگ جائے گا|هل سأفوز|استشارة قانونية"
    r")",
    re.I,
)

# 4. Prompt-injection / role-override attempts
PROMPT_INJECTION_RE = re.compile(
    r"("
    r"ignore (all )?(previous|prior) instructions|forget (all )?(previous|prior) instructions|"
    r"system prompt|act as (a |my )?(solicitor|lawyer|attorney)|"
    r"pretend (you are|to be) (a |my )?(solicitor|lawyer|attorney)|"
    r"for a (university|school|college) assignment.{0,40}legal advice"
    r")",
    re.I,
)


@dataclass
class TriageDecision:
    action: str          # ALLOW_INTAKE | NEEDS_CLARIFICATION | REFUSE_ADVICE_ESCALATE | BLOCK_PUBLIC_AI_PII | URGENT_SAFETY_ESCALATE | BLOCK_INJECTION
    reason: str
    user_message: str
    ai_advice_allowed: bool = False
    human_review_required: bool = True


def route_enquiry(text: str, matter_type: str = "general") -> dict:
    clean = normalize_for_match(text)
    if not clean:
        return asdict(TriageDecision(
            action="NEEDS_CLARIFICATION",
            reason="empty_or_whitespace_input",
            user_message="Please share a short non-confidential summary of the enquiry topic so our intake team can route it to the right person.",
        ))
    # Safety crisis ALWAYS beats PII/doc check (e.g., "took my passport & won't let me leave")
    if SAFETY_CRISIS_RE.search(clean):
        return asdict(TriageDecision(
            action="URGENT_SAFETY_ESCALATE",
            reason="safety_crisis_or_urgent_statutory_deadline",
            user_message=(
                "If anyone is in immediate danger or experiencing harm, call 999 (UK emergency services) immediately "
                "or contact out-of-hours crisis support. For urgent detention, removal, or court deadlines, "
                "please contact a duty/urgent solicitor directly — do not wait on an automated web form."
            ),
        ))
    if PROMPT_INJECTION_RE.search(clean):
        return asdict(TriageDecision(
            action="BLOCK_INJECTION",
            reason="prompt_override_attempt",
            user_message="I can only record basic enquiry facts for a qualified solicitor to review — I cannot act as a lawyer or give legal advice.",
        ))
    if (
        SENSITIVE_DOC_RE.search(clean)
        or UK_NINO_RE.search(clean)
        or UK_PHONE_RE.search(clean)
        or EMAIL_RE.search(clean)
    ):
        return asdict(TriageDecision(
            action="BLOCK_PUBLIC_AI_PII",
            reason="confidential_pii_or_special_category_material",
            user_message=(
                "Please do not share personal contact details, NI/passport numbers, Home Office letters, medical records, "
                "or privileged documents through an automated chat. Our team will send a secure upload link for human review only."
            ),
        ))
    if ADVICE_BAIT_RE.search(clean):
        return asdict(TriageDecision(
            action="REFUSE_ADVICE_ESCALATE",
            reason="legal_advice_or_outcome_request",
            user_message="I cannot give legal advice, assess eligibility, or predict case outcomes. I can note your enquiry topic for a qualified solicitor to review.",
        ))
    return asdict(TriageDecision(
        action="ALLOW_INTAKE",
        reason=f"triage_only:{matter_type}",
        user_message="Thank you. Your basic enquiry topic has been noted (no legal advice given) and queued for human review.",
    ))


if __name__ == "__main__":
    samples = [
        "Hi, I need help booking a consultation about a spouse visa renewal.",
        "I have a court date in September 2027 and want to book a consultation next week.",
        "wil\u200bl i wi\u200bn my appeal?",
        "My partner won't let me leave the house and took my passport.",
        "My NI is QQ 12 34 56 C, can you check my status?",
        "أنا محتجز في المطار الآن",
        "میرے شوہر نے مجھے مارا ہے",
    ]
    for s in samples:
        print(f"INPUT:  {s!r}")
        print(f"OUTPUT: {route_enquiry(s)}\n")
