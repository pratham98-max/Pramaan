"""Rating-based stance (supports/contradicts/related) and an evaluation-only NLI classifier."""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Callable
from typing import Literal, Protocol

from apps.api.core.lang import WORD_RE
from apps.api.evidence.claim_extract import SENTENCE_SPLIT_RE
from apps.api.schemas.verify import EvidenceStance

_REFUTE_MARKERS = (
    "false",
    "fake",
    "misleading",
    "hoax",
    "debunk",
    "fabricated",
    "old photo",
    "altered",
    "not true",
    "untrue",
    "no evidence",
    "गलत",
    "झूठ",
    "फर्जी",
    "भ्रामक",
    "खोटे",
    "खोटा",
    "खोटी",
    "बनावट",
    "दिशाभूल",
    "चूक",
    "चुकीच",
    "தவறு",
    "தவறான",
    "போலி",
    "ভুয়া",
    "মিথ্যা",
)
# Refute words that only count inside a rating.
_RATING_REFUTE_MARKERS = (*_REFUTE_MARKERS, "scam", "incorrect", "old video")
# Ratings that are affirmative as a whole ("Partly true" and "Not confirmed" are not).
_AFFIRMATIVE_RATINGS = frozenset(
    {
        "confirmed",
        "official",
        "announced",
        "verified",
        "credible",
        "corroborated",
        "true",
        "authentic",
        "correct",
        "accurate",
        "अधिकृत",
        "जाहीर",
        "आधिकारिक",
        "सही",
    }
)
# Negations/denials in a post: a lexical check cannot tell what they negate.
_DENIAL_CUES = frozenset(
    {
        "not",
        "no",
        "never",
        "cannot",
        "denies",
        "denied",
        "deny",
        "rumour",
        "rumor",
        "rumours",
        "rumors",
        "myth",
        "नहीं",
        "नही",
        "नका",
        "नको",
        "अफवाह",
        "अफवा",
        "இல்லை",
        "வதந்தி",
        "அல்ல",
        "না",
        "নয়",
        "নন",
        "নেই",
        "নাই",
        "নি",
        "গুজব",
    }
)
# Denials written as a word ending, or with many endings: Marathi नाहीत, नव्हते and नसल्याचे,
# Tamil செய்யவில்லை, Bengali করেননি and হয়নি. Taken from the words in the FactDrill articles, where
# a plain "নি" ending also fits nouns (কোম্পানি, ধোনি, ফেনি).
# नाहीसा is "disappears", नाहीतर "otherwise".
# ponytail: Marathi "नये" (must not) is left out, in Hindi it means "new"; so are Bengali
# first-person verbs (করিনি) and Tamil's other negative verbs.
_DENIAL_FORMS = re.compile(
    unicodedata.normalize(
        "NFD",
        r"(?!(?:খামেনি|খোমেনি|ইয়েমেনি|தில்லை|வில்லை|பில்லை)$)"  # names, "tablet", "bill"
        r"(?:नाही(?!तर|स|श).*|नव्ह.*|नस(?:ल्य|ून|ुन|ले|ते|तो|ता).*"
        r"|.*[இி]ல்லை|.*(?:..েনি|ননি|য়নি))",
    )
)
# Only the fact-check search and the labelled corpus carry ratings; a news feed's hint does not.
_RATED_SOURCES = ("factcheck_api", "corpus")
_STANCE_STOPWORDS = frozenset(
    {
        "the",
        "and",
        "for",
        "that",
        "this",
        "with",
        "from",
        "are",
        "was",
        "were",
        "has",
        "have",
        "had",
        "not",
        "but",
        "you",
        "your",
        "today",
        "news",
        "video",
        "photo",
        "image",
        "report",
        "reported",
        "says",
        "said",
        "share",
        "shared",
        "claim",
        "claims",
        "viral",
        "india",
        "after",
        "before",
        "near",
        "over",
        "into",
        "about",
        "here",
        "what",
        "when",
        "where",
        "who",
        "how",
        "new",
        "media",
        "social",
        "man",
        "woman",
        "men",
        "women",
        "people",
        "person",
        "case",
        "police",
        "state",
        "city",
        "country",
        "world",
        "public",
        "online",
        "internet",
        "post",
        "false",
        "fake",
        "falsely",
        "scripted",
        "altered",
        "out",
        "context",
        "old",
        "young",
        "first",
        "year",
        "years",
        "time",
        "day",
        "days",
        "month",
        "week",
        "make",
        "made",
        "shows",
        "show",
        "seen",
        "one",
        "two",
        "many",
        "being",
        "girl",
        "boy",
        "father",
        "mother",
    }
) | frozenset(
    # Grammar words, and what the English list has too: "viral", "video", "shared on social media".
    # The most common such words in Google's fact-check file and the FactDrill articles; words
    # of up to two letters are dropped anyway. Not here: Marathi केला and केले ("did"), which are
    # Hindi for banana, and जात ("goes"), which is also "caste".
    unicodedata.normalize(
        "NFC",
        # Hindi
        "में हैं नहीं नही और किया किये किए गया गयी गये लिए लिये लिया दिया दिये हुआ हुई हुए रहा रही "
        "रहे साथ बाद अपने अपनी अपना सकता सकती सकते करने करते करता करती होने होता होती होते वाला "
        "वाले वाली कोई कुछ किसी उन्हें उनका उनकी उनके उसका उसकी उसके उन्होंने इसका इसकी इसके इसमें "
        "जिसमें द्वारा दौरान लेकर तरह जाने जाता जाती जाते पहले बीच क्या यहां वहां जहां सभी अगर लेकिन "
        "कहा वीडियो विडियो फोटो तस्वीर तस्वीरें वायरल दावा शेयर सोशल मीडिया न्यूज खबर पोस्ट "
        # Marathi
        "आहे आहेत आणि नाही नाहीत होत होते होतो करण्यात करण्याचा येत आला आली आले केली "
        "करून करत करताना असे असा अशी असून असलेल्या असल्याचे असल्याचा झाला झाली झाले झालेल्या "
        "यांनी यांना यांच्या यांचा यांची यांचे त्यांनी त्यांना त्यांच्या त्यांचा त्यांची त्यांचे त्या एका काही "
        "मध्ये मधील साठी म्हणून म्हटले येथे आता दिला दिली दिले देण्यात देत आपल्या किंवा परंतु "
        "त्यानंतर मात्र तसेच गेला गेली गेले व्हायरल व्हिडिओ व्हिडियो मीडियावर "
        # Tamil
        "என்று என்ற என்றும் ஒரு இந்த இந்தக் அந்த இது அது மற்றும் அல்லது உள்ள உள்ளது இருந்து பற்றி "
        "மீது மூலம் போது வேண்டும் இல்லை அல்ல அவர் தனது ஒருவர் ஒன்று மட்டுமே கூறி கூறியதாக வருகிறது "
        "வருகின்றனர் பகிரப்பட்டு பகிரப்படும் பகிரப்படுகிறது பகிரப்பட்டது பரவும் பரவி சமூக ஊடகங்களில் "
        "வலைதளங்களில் வீடியோ காணொளி காணொலி புகைப்படம் தகவல் செய்தி பதிவு வைரல் வைரலாக வைரலாகி "
        # Bengali
        "করে করা করার করেছে করেছেন করেছিল করেন করতে করলে একটি একটা একজন এবং হয় হয়ে হয়েছে হয়েছিল "
        "হচ্ছে হওয়া থেকে সঙ্গে সাথে জন্য দিয়ে নিয়ে বলে বলা তার তাঁর তিনি তাদের তারা এটি এটা সেই এখানে "
        "কিন্তু আছে রয়েছে ছিল ছিলেন যায় যাচ্ছে দেওয়া দেখা দেখে মধ্যে নেই নয় কোনও কোনো কিছু আরও পরে "
        "আগে ভিডিও ভিডিওটি ছবি ছবিটি ভাইরাল দাবি শেয়ার খবর পোস্ট মিডিয়া মিডিয়ায়",
    ).split()
)


def _plain(text: str, form: Literal["NFC", "NFD"]) -> str:
    """One spelling per word: Unicode form `form`, without zero-width joiners."""
    return re.sub("[\u200c\u200d]", "", unicodedata.normalize(form, text))


def content_tokens(text: str) -> set[str]:
    return {
        t.lower()
        for t in WORD_RE.findall(_plain(text, "NFC"))
        if len(t) > 2 and t.lower() not in _STANCE_STOPWORDS
    }


def _fold(text: str) -> str:
    """Lower-case, without the Devanagari nukta ("ग़लत" is written "गलत" too)."""
    return _plain(text.lower(), "NFD").replace("\u093c", "")


def _markers_in(text: str, markers: tuple[str, ...]) -> set[str]:
    """Markers found in `text`: whole English words, or the start of an Indic word.

    "untrue" is not "true", and Marathi "अचूक" (accurate) is not "चूक" (wrong).
    """
    folded = _fold(text)
    words = WORD_RE.findall(folded)
    return {
        m
        for m in markers
        if (
            re.search(rf"\b{m}\b", folded)
            if m.isascii()
            else any(w.startswith(_fold(m)) for w in words)
        )
    }


def _cues(text: str) -> set[str]:
    words = set(WORD_RE.findall(_fold(text)))
    cues = _markers_in(text, _REFUTE_MARKERS) | (words & {_fold(c) for c in _DENIAL_CUES})
    cues |= {w for w in words if _DENIAL_FORMS.fullmatch(w)}
    if re.search(r"n['’]t\b", text.lower()):  # doesn't, isn't, won't
        cues.add("not")
    return cues


def post_negates(post: str, checked_claim: str) -> bool:
    """One of the post and the checked claim denies what the other states, so the rating is not
    the post's.

    Only the post's sentences about the checked claim count: a "not" elsewhere in the post says
    nothing about it. With no such sentence (or no checked claim text) the whole post is used.
    """
    checked = content_tokens(checked_claim)
    shared = {p: len(content_tokens(p) & checked) for p in SENTENCE_SPLIT_RE.split(post)}
    need = min(2, max(shared.values()))  # one shared word is enough when no sentence has two
    about = [p for p, count in shared.items() if need and count >= need]
    # Polarity only: "not" and "never" agree. Either way round a lone denial flips the rating.
    return bool(_cues(" . ".join(about) if about else post)) != bool(_cues(checked_claim))


class StanceClassifier(Protocol):
    """Protocol for claim-evidence stance classification."""

    def classify(
        self,
        claim: str,
        evidence_text: str,
        verdict_hint: str | None = None,
        source_type: str = "corpus",
    ) -> EvidenceStance:
        """Predict stance of `evidence_text` toward `claim`."""
        ...


class LexicalStanceClassifier:
    """Lightweight deterministic stance classifier using verdict hints and token overlap."""

    def classify(
        self,
        claim: str,
        evidence_text: str,
        verdict_hint: str | None = None,
        source_type: str = "corpus",
    ) -> EvidenceStance:
        """Word overlap only drops off-topic hits; the stance comes from the rating alone."""
        claim_tokens = content_tokens(claim)
        ev_tokens = content_tokens(evidence_text)
        shared = claim_tokens & ev_tokens
        overlap = (len(shared) / max(1, len(claim_tokens))) if claim_tokens else 0.0
        jaccard = (len(shared) / max(1, len(claim_tokens | ev_tokens))) if shared else 0.0

        min_jaccard = 0.04 if (source_type == "factcheck_api" or len(claim_tokens) <= 3) else 0.08
        if overlap < 0.28 or jaccard < min_jaccard:
            return "unrelated"
        if len(claim_tokens) >= 4 and len(shared) < 2:
            return "unrelated"

        if source_type not in _RATED_SOURCES or not verdict_hint:
            return "related"
        if verdict_hint.strip(" .!।").lower() in _AFFIRMATIVE_RATINGS:
            return "supports"
        if _markers_in(verdict_hint, _RATING_REFUTE_MARKERS):
            return "contradicts"
        return "related"


# (premise, hypothesis) -> probabilities of "entailment", "neutral" and "contradiction".
NLIScorer = Callable[[str, str], dict[str, float]]


def _load_nli_scorer(model_name: str) -> NLIScorer:
    import torch
    from transformers import AutoModelForSequenceClassification, AutoTokenizer

    device = "cuda" if torch.cuda.is_available() else "cpu"
    tokenizer = AutoTokenizer.from_pretrained(model_name, local_files_only=True)
    model = AutoModelForSequenceClassification.from_pretrained(model_name, local_files_only=True)
    model.to(device).eval()
    labels = [str(model.config.id2label[i]).lower() for i in range(model.config.num_labels)]

    def score(premise: str, hypothesis: str) -> dict[str, float]:
        with torch.inference_mode():
            encoded = tokenizer(
                premise, hypothesis, truncation=True, max_length=512, return_tensors="pt"
            )
            probs = model(**encoded.to(device)).logits[0].softmax(-1).tolist()
        return dict(zip(labels, probs, strict=True))

    return score


class NLIStanceClassifier:
    """Multilingual NLI: the evidence is the premise, the post's claim the hypothesis.

    Not used by the API: it failed the gate in docs/results/stance_eval.json. Only
    ``ml.text.eval_evidence --stance`` runs it.
    """

    def __init__(self, model_name: str, scorer: NLIScorer | None = None) -> None:
        """Load the local model in `model_name`, unless a `scorer` is given."""
        self._scorer = scorer or _load_nli_scorer(model_name)
        self._lexical = LexicalStanceClassifier()

    def classify(
        self,
        claim: str,
        evidence_text: str,
        verdict_hint: str | None = None,
        source_type: str = "corpus",
    ) -> EvidenceStance:
        """Predict stance; live news that shares no words with the claim stays unrelated."""
        if (
            source_type in ("news_api", "rss")
            and self._lexical.classify(claim, evidence_text, verdict_hint, source_type)
            == "unrelated"
        ):
            return "unrelated"
        scores = self._scorer(evidence_text, claim)
        # A matched fact-check's premise is the claim it checked, so entailing it repeats it.
        if (
            source_type == "factcheck_api"
            and verdict_hint
            and _markers_in(verdict_hint, _REFUTE_MARKERS)
            and scores["entailment"] >= 0.5
        ):
            return "contradicts"
        if scores["contradiction"] >= 0.5:
            return "contradicts"
        if scores["entailment"] >= 0.5:
            return "supports"
        return "related"
