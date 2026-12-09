"""Localized plain-language reason template engine for en, mr, hi, ta, and bn."""

from __future__ import annotations

from dataclasses import dataclass

from apps.api.core.lang import SupportedLang
from apps.api.schemas.verify import ReasonIcon, ReasonItem

ReasonCode = str


@dataclass(frozen=True)
class ReasonTemplate:
    """Template definition mapping a verification signal to localized text."""

    code: str
    icon: ReasonIcon
    messages: dict[SupportedLang, str]


REASON_TEMPLATES: dict[str, ReasonTemplate] = {
    "STALE_IMAGE": ReasonTemplate(
        code="STALE_IMAGE",
        icon="clock",
        messages={
            "en": "Attached image appeared online earlier than the claimed date.",
            "mr": "जोडलेला फोटो दावा केलेल्या तारखेपूर्वीच ऑनलाइन प्रसिद्ध झाला होता.",
            "hi": "संलग्न तस्वीर दावा की गई तारीख से पहले ही ऑनलाइन मौजूद थी।",
            "ta": "இணைக்கப்பட்ட படம் கூறப்பட்ட தேதிக்கு முன்பே இணையத்தில் வெளியாகியுள்ளது.",
            "bn": "সংযুক্ত ছবিটি দাবি করা তারিখের আগেই অনলাইনে প্রকাশিত হয়েছিল।",
        },
    ),
    "LOW_CLIP_SIM": ReasonTemplate(
        code="LOW_CLIP_SIM",
        icon="mismatch",
        messages={
            "en": "Caption and attached image show low semantic alignment.",
            "mr": "मजकूर आणि जोडलेला फोटो यांच्यात कमी सुसंगतता दिसून येते.",
            "hi": "कैप्शन और संलग्न तस्वीर के बीच कम संगति दिखाई देती है।",
            "ta": "உரையும் இணைக்கப்பட்ட படமும் குறைந்த பொருத்தத்தைக் காட்டுகின்றன.",
            "bn": "ক্যাপশন ও সংযুক্ত ছবির মধ্যে সামঞ্জস্য কম দেখা যাচ্ছে।",
        },
    ),
    "IMAGE_MANIPULATION": ReasonTemplate(
        code="IMAGE_MANIPULATION",
        icon="image",
        messages={
            "en": "Image forensics signals indicate possible editing or compression anomalies.",
            "mr": "प्रतिमा तपासणीत संभाव्य संपादन किंवा फेरफार झाल्याचे संकेत मिळाले आहेत.",
            "hi": "छवि फोरेंसिक जांच में संभावित संपादन के संकेत मिले हैं।",
            "ta": "படத் தடயவியல் சோதனையில் திருத்தம் செய்யப்பட்டதற்கான அறிகுறிகள் உள்ளன.",
            "bn": "ছবি ফরেনসিক পরীক্ষায় সম্ভাব্য সম্পাদনার সংকেত পাওয়া গেছে।",
        },
    ),
    "CONTRADICTING_SOURCES": ReasonTemplate(
        code="CONTRADICTING_SOURCES",
        icon="mismatch",
        messages={
            "en": "Claim is not supported and conflicts with retrieved fact-checks.",
            "mr": "हा दावा उपलब्ध तथ्य-तपासणी स्रोतांशी विसंगत आहे.",
            "hi": "यह दावा प्राप्त तथ्य-जांच स्रोतों से मेल नहीं खाता है।",
            "ta": "இந்தக் கூற்று கிடைத்த உண்மைச் சரிபார்ப்பு ஆதாரங்களுடன் முரண்படுகிறது.",
            "bn": "এই দাবিটি প্রাপ্ত ফ্যাক্ট-চেক উৎসের সাথে সাংঘর্ষিক।",
        },
    ),
    "SUPPORTING_SOURCES": ReasonTemplate(
        code="SUPPORTING_SOURCES",
        icon="match",
        messages={
            "en": "Claim aligns with reporting from allowlisted credible sources.",
            "mr": "हा दावा मान्यताप्राप्त विश्वासार्ह बातम्यांच्या स्रोतांशी जुळतो.",
            "hi": "यह दावा विश्वसनीय और प्रमाणित समाचार स्रोतों से मेल खाता है।",
            "ta": "இந்தக் கூற்று நம்பகமான செய்தி ஆதாரங்களுடன் ஒத்துப்போகிறது.",
            "bn": "এই দাবিটি অনুমোদিত বিশ্বস্ত সংবাদ উৎসের সাথে সামঞ্জস্যপূর্ণ।",
        },
    ),
    "NO_SUPPORTING_SOURCES": ReasonTemplate(
        code="NO_SUPPORTING_SOURCES",
        icon="source",
        messages={
            "en": "We could not find reliable allowlisted sources on this claim yet.",
            "mr": "या दाव्याबाबत अद्याप विश्वासार्ह स्रोत उपलब्ध झालेले नाहीत.",
            "hi": "इस दावे पर अभी विश्वसनीय स्रोत उपलब्ध नहीं हो पाए हैं।",
            "ta": "இந்தக் கூற்றுக்கு நம்பகமான ஆதாரங்கள் இன்னும் கிடைக்கவில்லை.",
            "bn": "এই দাবিটি সম্পর্কে এখনো নির্ভরযোগ্য উৎস পাওয়া যায়নি।",
        },
    ),
    "TEXT_RISK": ReasonTemplate(
        code="TEXT_RISK",
        icon="source",
        messages={
            "en": "Text patterns resemble misleading or sensational viral claims.",
            "mr": "मजकुराची शैली दिशाभूल करणाऱ्या व्हायरल पोस्टसारखी आहे.",
            "hi": "पाठ की शैली भ्रामक या सनसनीखेज वायरल दावों जैसी है।",
            "ta": "உரையின் நடை தவறாக வழிநடத்தும் வைரல் பதிவுகளைப் போல் உள்ளது.",
            "bn": "লেখার ধরন বিভ্রান্তিকর ভাইরাল দাবির মতো মনে হচ্ছে।",
        },
    ),
    "TEXT_CREDIBLE": ReasonTemplate(
        code="TEXT_CREDIBLE",
        icon="match",
        messages={
            "en": "Language patterns match neutral, factual reporting.",
            "mr": "मजकुराची भाषा वस्तुनिष्ठ आणि नेहमीच्या बातम्यांसारखी आहे.",
            "hi": "भाषा का स्वरूप संतुलित और तथ्यात्मक रिपोर्टिंग जैसा है।",
            "ta": "மொழி நடை நடுநிலையான மற்றும் உண்மை சார்ந்த செய்தி போல் உள்ளது.",
            "bn": "লেখার ভাষা নিরপেক্ষ ও তথ্যভিত্তিক প্রতিবেদনের মতো।",
        },
    ),
    "MM_LLM_DISAGREEMENT": ReasonTemplate(
        code="MM_LLM_DISAGREEMENT",
        icon="source",
        messages={
            "en": "Evidence verifier and classifier signals disagree; treat with caution.",
            "mr": "स्रोत तपासणी आणि मॉडेल निकाल यांत तफावत आहे; सावधगिरी बाळगा.",
            "hi": "साक्ष्य सत्यापन और वर्गीकरण संकेतों में असहमति है; सावधानी बरतें।",
            "ta": "ஆதார சரிபார்ப்பும் மாதிரி முடிவும் மாறுபடுகின்றன; கவனமாக இருக்கவும்.",
            "bn": "তথ্য যাচাই ও মডেলের ফলাফলে ভিন্নতা রয়েছে; সতর্ক থাকুন।",
        },
    ),
    "MM_LLM_VERIFIED": ReasonTemplate(
        code="MM_LLM_VERIFIED",
        icon="source",
        messages={
            "en": "AI verifier cross-checked the claim against retrieved sources.",
            "mr": "AI तपासणीने मिळालेल्या स्रोतांशी दाव्याची पडताळणी केली आहे.",
            "hi": "AI सत्यापनकर्ता ने प्राप्त स्रोतों से दावे की जांच की है।",
            "ta": "கிடைத்த ஆதாரங்களுடன் AI சரிபார்ப்பாளர் கூற்றை ஒப்பிட்டுப் பார்த்தார்.",
            "bn": "AI যাচাইকারী প্রাপ্ত উৎসের সাথে দাবিটি মিলিয়ে দেখেছে।",
        },
    ),
    "ALLOWLISTED_PUBLISHER": ReasonTemplate(
        code="ALLOWLISTED_PUBLISHER",
        icon="match",
        messages={
            "en": "Published on an allowlisted credible news or fact-checking domain.",
            "mr": "मान्यताप्राप्त विश्वासार्ह बातम्यांच्या किंवा तथ्य-तपासणी संकेतस्थळावर प्रसिद्ध.",
            "hi": "विश्वसनीय समाचार या तथ्य-जांच डोमेन पर प्रकाशित।",
            "ta": "நம்பகமான செய்தி அல்லது உண்மைச் சரிபார்ப்புத் தளத்தில் வெளியிடப்பட்டது.",
            "bn": "অনুমোদিত বিশ্বস্ত সংবাদ বা ফ্যাক্ট-চেকিং ডোমেইনে প্রকাশিত।",
        },
    ),
}


def build_reasons(
    flags: list[str],
    lang: SupportedLang = "en",
    details: dict[str, str] | None = None,
    max_items: int = 5,
) -> list[ReasonItem]:
    """Render up to 5 localized ReasonItem entries for the given signal flags.

    Always returns at least one reason (`PRD UX1`).
    """
    selected_flags = flags if flags else ["NO_SUPPORTING_SOURCES"]
    detail_map = details or {}
    reasons: list[ReasonItem] = []
    seen: set[str] = set()

    for code in selected_flags:
        if code in seen or code not in REASON_TEMPLATES:
            continue
        seen.add(code)
        tmpl = REASON_TEMPLATES[code]
        text = tmpl.messages.get(lang, tmpl.messages["en"])
        reasons.append(
            ReasonItem(
                id=code.lower(),
                icon=tmpl.icon,
                text=text[:160],
                detail=detail_map.get(code),
            )
        )
        if len(reasons) >= max_items:
            break

    if not reasons:
        fallback = REASON_TEMPLATES["NO_SUPPORTING_SOURCES"]
        reasons.append(
            ReasonItem(
                id="no_supporting_sources",
                icon=fallback.icon,
                text=fallback.messages.get(lang, fallback.messages["en"]),
            )
        )
    return reasons
