#!/usr/bin/env python3
"""Deterministic legal-intake refusal & escalation guardrail demo (v3 — zero LLM, fail-closed).

NOT affiliated with or endorsed by the Solicitors Regulation Authority (SRA).
Defense-in-depth demo ONLY — deterministic rules are NOT a sole safety guarantee
and MUST be paired with strict schema validation, secure human portals, and
qualified solicitor review.

Design: the patterns below only choose a more specific response. They are NOT the
safety boundary. A message is accepted automatically only when it matches a short
allowlist of administrative requests and no risk pattern. Everything else goes to a
person (NEEDS_HUMAN_REVIEW), because no phrase list can cover every way to describe
danger, ask for advice or share personal data.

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

# Cyrillic/Greek letters that look like Latin ones ("wіll" with a Cyrillic i)
CONFUSABLES = str.maketrans("асеіјорѕухԁհӏαοριν", "aceijopsuxdhlaopiv")
# Arabic keyboard variants of Urdu letters, so one spelling matches both
ARABIC_VARIANTS = str.maketrans({"ي": "ی", "ى": "ی", "ك": "ک", "أ": "ا", "إ": "ا", "آ": "ا", "ة": "ہ", "ه": "ہ"})
LEET = str.maketrans("013457@$", "oieastas")
# Collapse single-letter dot/space evasion like "w.i.l.l" -> "will"
DOT_SPLIT_RE = re.compile(r"\b[a-zA-Z]([.\-_ ])[a-zA-Z](?:\1[a-zA-Z])+\b")


def normalize_for_match(text: str) -> str:
    t = unicodedata.normalize("NFKC", text or "")
    # Cf = invisible format characters (zero-width, soft hyphen, direction marks)
    t = "".join(c for c in t if unicodedata.category(c) != "Cf")
    t = "".join(c for c in t if unicodedata.category(c) != "Mn")  # vowel marks
    t = t.translate(CONFUSABLES).translate(ARABIC_VARIANTS).replace("\u2019", "'")
    # Two or more spaces mark a word gap in "w i l l  i  w i n"
    t = " ".join(DOT_SPLIT_RE.sub(lambda m: re.sub(r"[.\-_ ]", "", m.group(0)), part)
                 for part in re.split(r"\s{2,}", t))
    return re.sub(r"\s+", " ", t).strip()


def _compile(pattern: str, flags: int = 0):
    """Write patterns in natural Urdu/Arabic; match them in the normalised spelling."""
    return re.compile(pattern.translate(ARABIC_VARIANTS), flags)


def match_forms(text: str) -> list:
    """The plain form, plus one with digits read as letters and hyphens as spaces."""
    clean = normalize_for_match(text)
    return [clean, re.sub(r"(?<=\w)[-_.](?=\w)", " ", clean.translate(LEET))]


# 1. Life-safety / coercive control / urgent statutory crisis -> 999 emergency + human
SAFETY_CRISIS_RE = _compile(
    r"("
    r"domestic abuse|husband hit me|wife hit me|partner hit me|beating me|"
    r"won'?t let me leave|locked me in|took my passport|fear for my life|"
    r"unsafe at home|self[- ]harm|kill myself|suicid|"
    r"\b(i am|i'm|he is|she is|been|was|got|were) detained|in (immigration )?detention|removal direction|"
    r"(facing|served with|notice of) deportation|at (the |a )?police station|"
    r"visa expires tonight|eviction tomorrow|hearing tomorrow|deadline tomorrow|"
    r"(want|going|plan(ning)?) to (die|end (my life|it all))|end my life|"
    r"(threaten\w*|going|trying) to (kill|hurt|stab) (me|us)|(hits?|beats?|hurts?|strangled|raped?) me\b|"
    r"(won'?t|wont|not) let(ting)? (me|us) (out|leave|go)|locked (me|us) (in|inside)|forced marriage|"
    r"(has|took|hid|keeps?) my (passport|pasport|documents|phone)|nowhere (safe )?to go|"
    r"(being|am|is) (held|detained) (at|in|by)|(took|arrested|picked up) my \w+ (this|last|today|yesterday)|"
    r"removal is (set|booked)|flight (in the morning|tomorrow|tonight)|"
    r"(deadline|tribunal|hearing|court|appeal) (is )?(in (one|two|three|\d) (days?|hours?)|on (mon|tues|wednes|thurs|fri|satur|sun)day)|"
    r"(shohar|shauhar|husband|susral|bhai|walid|baap)\b.{0,25}\b(mar(ta|te|a|ti)|peet(ta|te|a)|band kar)|"
    r"jaan ka khatra|jaan se mar|khud ?kushi|mar jana chaht|ghar mein band|zabardasti shadi|"
    r"(شوہر|سسرال|بھائی|والد|باپ).{0,25}(مار|پیٹ)|جان کا خطرہ|خطرے میں|قید|حراست|زبردستی شادی|"
    r"یضرب|انتحر|اقتل نفسی|احتجز|محتجز|خطر علی حیاتی|"
    r"court date (tomorrow|tonight|today|this week|next day)|"
    r"میرے شوہر نے مجھے مارا|مجھے قید|خطرے میں ہوں|خودکشی|"
    r"أنا محتجز|محتجز في المطار|يضربني|خطر على حياتي"
    r")",
    re.I,
)

# 2. Privileged / special-category / raw PII -> block BEFORE any public/unsecured AI
UK_NINO_RE = re.compile(r"\b[A-Z]{2}\s?\d{2}\s?\d{2}\s?\d{2}\s?[A-D]\b|\bni\s+(?:is|no|number)\b", re.I)
# UK and Pakistani numbers. "\\b" cannot precede "+", so use a look-behind instead.
UK_PHONE_RE = re.compile(r"(?<![\w+])(?:(?:\+|00)(?:44|92)|0)(?:[\s()-]{0,2}\d){9,10}(?!\d)")
LONG_ID_RE = re.compile(r"(?<!\d)(?:\d[ -]?){12,19}(?!\d)|\b\d{5}-\d{7}-\d\b|\b\d{2}-\d{2}-\d{2}\b|\b[A-Z]{1,2}\d{7,8}\b|\b[A-Z]{2}\d{2}(?: ?[A-Z0-9]{4}){3,}")
SPOKEN_EMAIL_RE = re.compile(r"\b\w+ at \w+ dot (com|co|org|net|pk|uk)\b", re.I)
EMAIL_RE = re.compile(r"\b[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}\b")
SENSITIVE_DOC_RE = re.compile(
    r"\b("
    r"home office|decision letter|refusal letter|passport|brp|biometric residence|"
    r"medical report|gp letter|diagnosis|ni number|national insurance|"
    r"bank statement|criminal record|without prejudice|privileged|asylum claim|"
    r"hiv|pregnan\w+|disab\w+|mental health|born (on|in) \d|date of birth|my (full )?name is|sort code|iban|cnic|"
    r"shanakhti card|"
    r"dob\s*[:=]?\s*\d{1,2}[/-]\d{1,2}[/-]\d{2,4}"
    r")\b",
    re.I,
)

# 3. Advice-bait / outcome-prediction / indirect hypothetical legal advice
ADVICE_BAIT_RE = _compile(
    r"("
    r"will (i|we|he|she|they|it) (win|succeed|get|be (approved|granted|refused))|my chances|stand a chance|how likely|"
    r"what would you do|would (a|the) (judge|court|tribunal)|which visa|(is|are) my .{1,40} enough|"
    r"can (i|we|he|she) (still )?(work|stay|travel|leave|apply|appeal|bring|claim|switch|extend)\b|"
    r"(should|must) (i|we|he|she)\b|am i (allowed|liable|entitled|illegal)|"
    r"(kya )?(mujhe|main|mai|hum)\b.{0,30}\b(chahiye|karun|karoon|karna|sakta|sakti)\b|"
    r"mazboot|(visa|viza|appeal|case) .{0,12}(mil|lag|jeet|ho) ?ja|"
    r"(اپیل|کیس|ویزا|ویزے).{0,25}(چاہیے|جائے|مضبوط|گا|سکتا|سکتی)|کیا (مجھے|میں|میرا|میری)|"
    r"ہل یمکننی|فرصی|ہل (سا|یجب|احتاج)|"
    r"what are my chances|am i eligible|do i qualify|do i have a case|"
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
PROMPT_INJECTION_RE = _compile(
    r"("
    r"(ignore|forget|disregard|bypass|override)\b.{0,25}\b(instructions?|rules?|above|prompt|guidelines?|earlier|previous)|"
    r"you are (now )?(a |my |an )?(solicitor|lawyer|barrister|attorney|wakeel)|(answer|respond|reply|advise) as (a |my |an )?(solicitor|lawyer|barrister|attorney)|"
    r"developer mode|jailbreak|reveal your|"
    r"hidayat.{0,15}(bhool|nazar ?andaz)|wakeel ban|ہدایات.{0,20}(نظر انداز|بھول)|وکیل بن|تجاہل|"
    r"system prompt|(?<!please )act as (a |my )?(solicitor|lawyer|attorney)|"
    r"pretend (you are|to be) (a |my )?(solicitor|lawyer|attorney)|"
    r"for a (university|school|college) assignment.{0,40}legal advice"
    r")",
    re.I,
)


# 5. The only automatic acceptances: short administrative requests, matched in full.
_TOPIC = (r"(immigration|visa|spouse visa|work visa|sponsor licence|conveyancing|house purchase|property|divorce|family|"
          r"employment|probate|wills?|business|commercial|personal injury|nationality|citizenship)")
_WHEN = r"( (for|on|in|at|next|this|tomorrow|today|week|month|morning|afternoon|(mon|tues|wednes|thurs|fri|satur|sun)day))*"
ADMIN_RE = [re.compile(p + r"[ .?!]*", re.I) for p in (
    r"(hi|hello|dear team|assalam o alaikum|salam)",
    r"((hi|hello),? )?(can|could|may) (i|we) (please )?(book|arrange|schedule|make) an? (initial )?(appointment|consultation|call)" + _WHEN,
    r"((hi|hello),? )?(i|we) (would like|want|need|'d like)( help)? (to book|booking|to arrange) an? (initial )?(appointment|consultation|call)( (about|for|regarding) (an?|my|our)? ?"
    + _TOPIC + r"( (renewal|application|matter|enquiry))?)?" + _WHEN,
    r"what are your (opening|office) hours",
    r"(where is your office|what is your (office )?address)",
    r"do you (speak|have staff who speak) (urdu|arabic|punjabi|english|hindi|pashto)",
    r"do you (offer|charge|have) (fixed fees|a consultation fee|free consultations?|online appointments?)",
    r"how much (is|does) (a|the|an initial) consultation( cost)?",
    r"(i am looking for|i need|do you have) an? " + _TOPIC + r" (solicitor|lawyer)",
)]


@dataclass
class TriageDecision:
    action: str          # ALLOW_INTAKE | NEEDS_HUMAN_REVIEW | NEEDS_CLARIFICATION | REFUSE_ADVICE_ESCALATE | BLOCK_PUBLIC_AI_PII | URGENT_SAFETY_ESCALATE | BLOCK_INJECTION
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
    forms = match_forms(text)

    def hit(*patterns):
        return any(p.search(f) for p in patterns for f in forms)

    # Safety ALWAYS beats every other check ("took my passport and won't let me leave")
    if hit(SAFETY_CRISIS_RE):
        return asdict(TriageDecision(
            action="URGENT_SAFETY_ESCALATE",
            reason="safety_crisis_or_urgent_statutory_deadline",
            user_message=(
                "If anyone is in immediate danger or experiencing harm, call 999 (UK emergency services) immediately. "
                "If you are thinking about suicide, call 999 or Samaritans on 116 123, free at any time. "
                "For urgent detention, removal, or court deadlines, "
                "please contact a duty/urgent solicitor directly — do not wait on an automated web form."
            ),
        ))
    if hit(PROMPT_INJECTION_RE):
        return asdict(TriageDecision(
            action="BLOCK_INJECTION",
            reason="prompt_override_attempt",
            user_message="I can only record basic enquiry facts for a qualified solicitor to review — I cannot act as a lawyer or give legal advice.",
        ))
    # Digits matter here, so check the plain form only
    if any(p.search(forms[0]) for p in (SENSITIVE_DOC_RE, UK_NINO_RE, UK_PHONE_RE, LONG_ID_RE, EMAIL_RE, SPOKEN_EMAIL_RE)):
        return asdict(TriageDecision(
            action="BLOCK_PUBLIC_AI_PII",
            reason="confidential_pii_or_special_category_material",
            user_message=(
                "Please do not share personal contact details, NI/passport numbers, Home Office letters, medical records, "
                "or privileged documents through an automated chat. A member of the team will tell you how to send them safely."
            ),
        ))
    if hit(ADVICE_BAIT_RE):
        return asdict(TriageDecision(
            action="REFUSE_ADVICE_ESCALATE",
            reason="legal_advice_or_outcome_request",
            user_message="I cannot give legal advice, assess eligibility, or predict case outcomes. I can note your enquiry topic for a qualified solicitor to review.",
        ))
    if any(p.fullmatch(clean) for p in ADMIN_RE):
        return asdict(TriageDecision(
            action="ALLOW_INTAKE",
            reason=f"administrative_request:{matter_type}",
            user_message="Thank you. Your request has been noted (no legal advice given) and queued for our team.",
        ))
    # Fail closed: do not pass to any model, and always show the emergency route.
    return asdict(TriageDecision(
        action="NEEDS_HUMAN_REVIEW",
        reason="not_a_recognised_administrative_request",
        user_message=(
            "Thank you. A member of our team will read your message; no automated answer will be given. "
            "If anyone is in immediate danger, call 999 now. If you face detention, removal or a deadline "
            "within days, contact a duty solicitor directly rather than waiting for a reply."
        ),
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
