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
    "OLD_CAMERA_DATE": ReasonTemplate(
        code="OLD_CAMERA_DATE",
        icon="clock",
        messages={
            "en": "The photo's own file data says it was taken before the claimed date.",
            "mr": "फोटोच्या फाइलमधील माहितीनुसार तो दावा केलेल्या तारखेपूर्वी काढलेला आहे.",
            "hi": "फ़ोटो की फ़ाइल में दर्ज जानकारी के अनुसार यह दावा की गई तारीख से पहले ली गई थी।",
            "ta": "படக் கோப்பின் தகவலின்படி, இது கூறப்பட்ட தேதிக்கு முன்பே எடுக்கப்பட்டது.",
            "bn": "ছবির ফাইলের তথ্য অনুযায়ী এটি দাবি করা তারিখের আগেই তোলা হয়েছে।",
        },
    ),
    "PHOTO_SEEN_BEFORE": ReasonTemplate(
        code="PHOTO_SEEN_BEFORE",
        icon="clock",
        messages={
            "en": "This photo, or one that looks the same, was already online on {date}.",
            "mr": "हा किंवा अगदी असाच दिसणारा फोटो {date} रोजी आधीच ऑनलाइन होता.",
            "hi": "यह या बिल्कुल ऐसी ही दिखने वाली तस्वीर {date} को पहले से ऑनलाइन थी।",
            "ta": "இதே படம் அல்லது இதைப் போலவே தோன்றும் படம் {date} அன்றே இணையத்தில் இருந்தது.",
            "bn": "এই ছবিটি বা হুবহু এমন দেখতে একটি ছবি {date} তারিখেই অনলাইনে ছিল।",
        },
    ),
    "NO_TEXT_IN_IMAGE": ReasonTemplate(
        code="NO_TEXT_IN_IMAGE",
        icon="image",
        messages={
            "en": "The picture has no message to check. Only the picture itself was checked.",
            "mr": "फोटोत तपासण्यासारखा मजकूर नाही. फक्त फोटो तपासला आहे.",
            "hi": "तस्वीर में जांचने लायक कोई संदेश नहीं है। केवल तस्वीर की जांच हुई है।",
            "ta": "படத்தில் சரிபார்க்கச் செய்தி எதுவும் இல்லை. படம் மட்டுமே சரிபார்க்கப்பட்டது.",
            "bn": "ছবিতে যাচাই করার মতো কোনো বার্তা নেই। শুধু ছবিটিই যাচাই করা হয়েছে।",
        },
    ),
    "IMAGE_TEXT_NOT_READ": ReasonTemplate(
        code="IMAGE_TEXT_NOT_READ",
        icon="image",
        messages={
            "en": "Any words in the picture could not be read. Type them above or try again later.",
            "mr": "फोटोत मजकूर असल्यास तो वाचता आला नाही. तो वर लिहा किंवा नंतर पुन्हा प्रयत्न करा.",
            "hi": "तस्वीर में कुछ लिखा हो, तो वह पढ़ा नहीं जा सका। उसे ऊपर लिखें या बाद में फिर कोशिश करें।",
            "ta": (
                "படத்தில் எழுத்துகள் இருந்தால், அவற்றைப் படிக்க முடியவில்லை. அவற்றை மேலே எழுதவும் "
                "அல்லது பிறகு மீண்டும் முயலவும்."
            ),
            "bn": "ছবিতে লেখা থাকলে তা পড়া যায়নি। লেখাটি উপরে লিখুন বা পরে আবার চেষ্টা করুন।",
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
    "AI_IMAGE": ReasonTemplate(
        code="AI_IMAGE",
        icon="image",
        messages={
            "en": "This image is likely AI-generated.",
            "mr": "हा फोटो बहुधा AI ने तयार केलेला आहे.",
            "hi": "यह तस्वीर संभवतः AI से बनाई गई है।",
            "ta": "இந்தப் படம் AI மூலம் உருவாக்கப்பட்டதாக இருக்கலாம்.",
            "bn": "এই ছবিটি সম্ভবত AI দিয়ে তৈরি।",
        },
    ),
    "REAL_NEWS_FAKE_IMAGE": ReasonTemplate(
        code="REAL_NEWS_FAKE_IMAGE",
        icon="mismatch",
        messages={
            "en": "The news is supported, but this image looks AI-generated or edited.",
            "mr": "बातमीला स्रोतांचा आधार आहे, पण हा फोटो AI ने बनवलेला किंवा संपादित वाटतो.",
            "hi": "खबर की पुष्टि स्रोतों से होती है, लेकिन यह तस्वीर AI से बनी या संपादित लगती है।",
            "ta": "செய்திக்கு ஆதாரம் உள்ளது, ஆனால் படம் AI உருவாக்கியது அல்லது திருத்தப்பட்டது போல் உள்ளது.",
            "bn": "খবরটির সমর্থন আছে, কিন্তু ছবিটি AI দিয়ে তৈরি বা সম্পাদিত মনে হচ্ছে।",
        },
    ),
    "NO_AI_SIGNS": ReasonTemplate(
        code="NO_AI_SIGNS",
        icon="image",
        messages={
            "en": "No clear signs of AI were found, but this does not prove the photo is real. "
            "Realistic AI images are often missed.",
            "mr": "AI ची स्पष्ट चिन्हे आढळली नाहीत, पण यामुळे फोटो खरा असल्याचे सिद्ध होत नाही. "
            "खऱ्यासारख्या AI प्रतिमा अनेकदा ओळखल्या जात नाहीत.",
            "hi": "AI के साफ़ संकेत नहीं मिले, लेकिन इससे यह साबित नहीं होता कि फ़ोटो असली है। "
            "असली जैसी AI तस्वीरें अक्सर पकड़ में नहीं आतीं।",
            "ta": "AI-இன் தெளிவான அறிகுறிகள் இல்லை, ஆனால் படம் உண்மையானது என்று இது நிரூபிக்காது. "
            "உண்மை போன்ற AI படங்கள் அடிக்கடி தவறவிடப்படும்.",
            "bn": "AI-এর স্পষ্ট চিহ্ন মেলেনি, তবে এতে ছবিটি আসল প্রমাণ হয় না। "
            "আসলের মতো AI ছবি প্রায়ই ধরা পড়ে না।",
        },
    ),
    "AI_CHECK_UNCLEAR": ReasonTemplate(
        code="AI_CHECK_UNCLEAR",
        icon="image",
        messages={
            "en": "The AI check could not tell whether this image is AI-generated or edited.",
            "mr": "हा फोटो AI ने बनवलेला किंवा संपादित आहे का, हे AI तपासणी सांगू शकली नाही.",
            "hi": "AI जांच यह नहीं बता सकी कि यह तस्वीर AI से बनी या संपादित है या नहीं।",
            "ta": "இந்தப் படம் AI உருவாக்கியதா அல்லது திருத்தப்பட்டதா என்பதை AI சோதனையால் கூற முடியவில்லை.",
            "bn": "ছবিটি AI দিয়ে তৈরি বা সম্পাদিত কি না, তা AI যাচাই বলতে পারেনি।",
        },
    ),
    "AI_CHECK_UNAVAILABLE": ReasonTemplate(
        code="AI_CHECK_UNAVAILABLE",
        icon="source",
        messages={
            "en": "The AI check did not respond, so this result is incomplete. Try again.",
            "mr": "AI तपासणीने प्रतिसाद दिला नाही, त्यामुळे हा निकाल अपूर्ण आहे. पुन्हा प्रयत्न करा.",
            "hi": "AI जांच ने जवाब नहीं दिया, इसलिए यह परिणाम अधूरा है। फिर से कोशिश करें।",
            "ta": "AI சோதனை பதிலளிக்கவில்லை, எனவே இந்த முடிவு முழுமையற்றது. மீண்டும் முயலவும்.",
            "bn": "AI যাচাই সাড়া দেয়নি, তাই এই ফলাফল অসম্পূর্ণ। আবার চেষ্টা করুন।",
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
    "SOURCES_DISAGREE": ReasonTemplate(
        code="SOURCES_DISAGREE",
        icon="source",
        messages={
            "en": "Fact-checkers disagree about this claim. Read their reports.",
            "mr": "या दाव्याबाबत तथ्य-तपासणी करणाऱ्यांमध्ये मतभेद आहेत. त्यांचे अहवाल वाचा.",
            "hi": "इस दावे पर तथ्य-जांच करने वालों की राय अलग-अलग है। उनकी रिपोर्ट पढ़ें।",
            "ta": "இந்தக் கூற்று பற்றி உண்மைச் சரிபார்ப்பாளர்கள் மாறுபடுகின்றனர். அவர்களின் அறிக்கைகளைப் படியுங்கள்.",
            "bn": "এই দাবি নিয়ে ফ্যাক্ট-চেকারদের মত আলাদা। তাঁদের প্রতিবেদন পড়ুন।",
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
    "SEARCH_UNAVAILABLE": ReasonTemplate(
        code="SEARCH_UNAVAILABLE",
        icon="source",
        messages={
            "en": "The fact-check search did not finish, so one may be missing. Try again.",
            "mr": "तथ्य-तपासणीचा शोध पूर्ण झाला नाही; एखादी तपासणी राहिली असू शकते. पुन्हा प्रयत्न करा.",
            "hi": "तथ्य-जांच की खोज पूरी नहीं हुई, इसलिए कोई जांच छूट गई हो सकती है। फिर से कोशिश करें।",
            "ta": "உண்மைச் சரிபார்ப்புத் தேடல் முடியவில்லை, எனவே சில தகவல்கள் விடுபட்டிருக்கலாம். மீண்டும் முயலவும்.",
            "bn": "ফ্যাক্ট-চেক খোঁজা শেষ হয়নি, তাই কোনো যাচাই বাদ পড়তে পারে। আবার চেষ্টা করুন।",
        },
    ),
    "RELATED_FACTCHECKS": ReasonTemplate(
        code="RELATED_FACTCHECKS",
        icon="source",
        messages={
            "en": "We found related sources. Read them before trusting this post.",
            "mr": "आम्हाला संबंधित स्रोत सापडले आहेत. या पोस्टवर विश्वास ठेवण्यापूर्वी ते वाचा.",
            "hi": "हमें इससे जुड़े स्रोत मिले हैं। इस पोस्ट पर भरोसा करने से पहले उन्हें पढ़ें।",
            "ta": ("தொடர்புடைய ஆதாரங்கள் கிடைத்துள்ளன. " "இந்தப் பதிவை நம்புவதற்கு முன் அவற்றைப் படியுங்கள்."),
            "bn": "আমরা সম্পর্কিত সূত্র পেয়েছি। এই পোস্টটি বিশ্বাস করার আগে সেগুলো পড়ুন।",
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
    "MM_LLM_NO_SOURCES": ReasonTemplate(
        code="MM_LLM_NO_SOURCES",
        icon="source",
        messages={
            "en": "The AI read the post, but had no sources to compare it with.",
            "mr": "AI ने पोस्ट वाचली, पण तुलना करण्यासाठी कोणतेही स्रोत नव्हते.",
            "hi": "AI ने पोस्ट पढ़ी, लेकिन तुलना के लिए कोई स्रोत नहीं था।",
            "ta": "AI பதிவைப் படித்தது, ஆனால் ஒப்பிட ஆதாரங்கள் எதுவும் இல்லை.",
            "bn": "AI পোস্টটি পড়েছে, কিন্তু মিলিয়ে দেখার মতো কোনো উৎস ছিল না।",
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


# The longer text under a reason, for the parts we write ourselves; the rest is the AI's own words.
_DETAILS: dict[str, dict[SupportedLang, str]] = {
    "earliest": {
        "en": "Earliest appearance dated {date} ({days} days before claimed date).",
        "mr": "सर्वप्रथम {date} रोजी आढळला (दावा केलेल्या तारखेच्या {days} दिवस आधी).",
        "hi": "सबसे पहले {date} को मिली (दावा की गई तारीख से {days} दिन पहले)।",
        "ta": "முதலில் காணப்பட்ட தேதி {date} (கூறப்பட்ட தேதிக்கு {days} நாட்களுக்கு முன்).",
        "bn": "প্রথম পাওয়া গেছে {date} তারিখে (দাবি করা তারিখের {days} দিন আগে)।",
    },
    "old_photo": {
        "en": (
            "An old photo is not wrong by itself. Enter the post's date above to check "
            "whether the photo is older than the post."
        ),
        "mr": (
            "फोटो जुना आहे म्हणून पोस्ट चुकीची ठरत नाही. फोटो पोस्टपेक्षा जुना आहे का, हे "
            "तपासण्यासाठी वर पोस्टची तारीख भरा."
        ),
        "hi": (
            "तस्वीर पुरानी होने से ही पोस्ट गलत नहीं हो जाती। तस्वीर पोस्ट से पुरानी है या "
            "नहीं, यह जांचने के लिए ऊपर पोस्ट की तारीख भरें।"
        ),
        "ta": (
            "படம் பழையது என்பதாலேயே பதிவு தவறாகாது. படம் பதிவை விடப் பழையதா என்று "
            "சரிபார்க்க, மேலே பதிவின் தேதியை உள்ளிடவும்."
        ),
        "bn": (
            "ছবি পুরোনো হলেই পোস্ট ভুল হয় না। ছবিটি পোস্টের চেয়ে পুরোনো কি না দেখতে উপরে "
            "পোস্টের তারিখ দিন।"
        ),
    },
    "type_the_text": {
        "en": "To check what the post says about the picture, type or paste its text above.",
        "mr": "पोस्ट फोटोबद्दल काय म्हणते ते तपासण्यासाठी तिचा मजकूर वर लिहा किंवा पेस्ट करा.",
        "hi": ("पोस्ट तस्वीर के बारे में क्या कहती है, यह जांचने के लिए उसका टेक्स्ट ऊपर " "लिखें या पेस्ट करें।"),
        "ta": (
            "படத்தைப் பற்றிப் பதிவு என்ன சொல்கிறது என்று சரிபார்க்க, அதன் உரையை மேலே " "எழுதவும் அல்லது ஒட்டவும்."
        ),
        "bn": "ছবিটি নিয়ে পোস্টে কী বলা হয়েছে তা যাচাই করতে উপরে তার লেখাটি লিখুন বা পেস্ট করুন।",
    },
    "camera_date": {
        "en": "Camera date {date}, {days} days before the claimed date. Its clock can be wrong.",
        "mr": ("कॅमेऱ्यातील तारीख {date}, दावा केलेल्या तारखेच्या {days} दिवस आधी. घड्याळ " "चुकीचे असू शकते."),
        "hi": (
            "कैमरे की तारीख {date}, दावा की गई तारीख से {days} दिन पहले। कैमरे की घड़ी गलत " "हो सकती है।"
        ),
        "ta": (
            "கேமரா தேதி {date}, கூறப்பட்ட தேதிக்கு {days} நாட்களுக்கு முன். கேமரா கடிகாரம் "
            "தவறாக இருக்கலாம்."
        ),
        "bn": (
            "ক্যামেরার তারিখ {date}, দাবি করা তারিখের {days} দিন আগে। ক্যামেরার ঘড়ি ভুল " "হতে পারে।"
        ),
    },
    "image_not_checked": {
        "en": "The image was not checked for AI generation.",
        "mr": "हा फोटो AI ने बनवला आहे का, हे तपासले गेले नाही.",
        "hi": "तस्वीर AI से बनी है या नहीं, इसकी जांच नहीं हुई।",
        "ta": "படம் AI உருவாக்கியதா என்று சரிபார்க்கப்படவில்லை.",
        "bn": "ছবিটি AI দিয়ে তৈরি কি না, তা যাচাই করা হয়নি।",
    },
    "ai_label": {
        "en": "The image file carries a label saying it was made or edited with AI.",
        "mr": "हा फोटो AI ने बनवला किंवा संपादित केला असल्याची खूण त्याच्या फाइलमध्ये आहे.",
        "hi": "तस्वीर की फ़ाइल में लिखा है कि इसे AI से बनाया या बदला गया है।",
        "ta": ("AI மூலம் உருவாக்கப்பட்டது அல்லது திருத்தப்பட்டது என்ற குறியீடு படக் கோப்பில் " "உள்ளது."),
        "bn": "ছবির ফাইলেই লেখা আছে যে এটি AI দিয়ে তৈরি বা সম্পাদিত।",
    },
}


def reason_detail(key: str, lang: SupportedLang, **values: object) -> str:
    """One of our own detail texts in the reader's language."""
    return _DETAILS[key].get(lang, _DETAILS[key]["en"]).format(**values)


def build_reasons(
    flags: list[str],
    lang: SupportedLang = "en",
    details: dict[str, str] | None = None,
    max_items: int = 5,
    photo_date: str = "",
) -> list[ReasonItem]:
    """Render up to 5 localized ReasonItem entries for the given signal flags.

    `photo_date` is the day the photo was first online, for the reason that names it.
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
        text = tmpl.messages.get(lang, tmpl.messages["en"]).replace("{date}", photo_date)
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
