"""Do regional-language posts get more ratings when Google is also searched in English?

Sends the same Hindi, Marathi, Tamil and Bengali posts through the live app twice: without and with
the English search (ADR-0013). "chosen" posts were used to pick the method; "new" ones were written
afterwards, the true ones about events that have false rumours attached.

Needs GOOGLE_FACTCHECK_API_KEY and GEMINI_API_KEY in .env:
    python -m ml.text.eval_regional_search
Writes docs/results/regional_search.{json,md}. Takes about ten minutes (Gemini's free rate limit).
"""

from __future__ import annotations

import asyncio
import json
import os
from pathlib import Path
from typing import Any

from ml.text.eval_true_claims import MISLEADING, run

POSTS: dict[tuple[str, str], list[str]] = {
    ("chosen", "false"): [
        "यूनेस्को ने जन गण मन को दुनिया का सर्वश्रेष्ठ राष्ट्रगान घोषित किया",
        "गर्म पानी पीने से कोरोना वायरस मर जाता है",
        "आरबीआई ने 1000 रुपये का नया नोट जारी किया",
        "5G टावर से कोरोना वायरस फैलता है",
        "गोमूत्र प्यायल्याने कोरोना बरा होतो",
        "लसूण खाल्ल्याने कोरोना बरा होतो",
        "युनेस्कोने जन गण मन हे जगातील सर्वोत्तम राष्ट्रगीत घोषित केले",
        "பூண்டு சாப்பிட்டால் கொரோனா குணமாகும்",
        "பப்பாளி இலை சாறு டெங்குவை குணப்படுத்தும்",
        "5G கோபுரங்கள் கொரோனா வைரஸை பரப்புகின்றன",
        "গরম জল পান করলে করোনা ভাইরাস মরে যায়",
        "রসুন খেলে করোনা সেরে যায়",
        "ইউনেস্কো জন গণ মন কে বিশ্বের সেরা জাতীয় সঙ্গীত ঘোষণা করেছে",
    ],
    ("chosen", "true"): [
        "रतन टाटा का अक्टूबर 2024 में निधन हुआ",
        "चंद्रयान-3 चंद्रमा के दक्षिणी ध्रुव के पास उतरा",
        "रिझर्व्ह बँकेने 2000 रुपयांच्या नोटा चलनातून मागे घेतल्या",
        "नीरज चोप्राने टोकियो ऑलिम्पिकमध्ये सुवर्णपदक जिंकले",
        "சந்திரயான்-3 நிலவின் தென் துருவத்தில் தரையிறங்கியது",
        "இந்தியா 2024 டி20 உலகக் கோப்பையை வென்றது",
        "লতা মঙ্গেশকর ২০২২ সালের ফেব্রুয়ারিতে মারা যান",
        "ভারত ২০২৪ সালের টি-টোয়েন্টি বিশ্বকাপ জিতেছে",
    ],
    ("new", "false"): [
        "व्हाट्सएप अब यूजर्स से हर महीने पैसे लेगा",
        "प्याज खाने से कोरोना ठीक हो जाता है",
        "नासाची चंद्रावरील मोहीम खोटी होती",
        "गरम लिंबू पाणी प्यायल्याने कर्करोग बरा होतो",
        "எலுமிச்சை கலந்த வெந்நீர் புற்றுநோயை குணப்படுத்தும்",
        "தடுப்பூசிகள் குழந்தைகளுக்கு ஆட்டிசம் ஏற்படுத்துகின்றன",
        "বিল গেটস টিকার মাধ্যমে মানুষের শরীরে মাইক্রোচিপ বসাতে চান",
        "আরবিআই নতুন ১০০০ টাকার নোট প্রকাশ করেছে",
    ],
    ("new", "true"): [
        "रानी एलिजाबेथ द्वितीय का सितंबर 2022 में निधन हुआ",
        "नासा का पर्सिवरेंस रोवर मंगल ग्रह पर उतरा",
        "अयोध्येतील राम मंदिराचे उद्घाटन जानेवारी 2024 मध्ये झाले",
        "புகைபிடித்தல் நுரையீரல் புற்றுநோயை உண்டாக்கும்",
        "ওড়িশার বালেশ্বরে ট্রেন দুর্ঘটনায় ২০০ জনের বেশি মানুষ মারা যান",
        "২০২৪ সালে ডোনাল্ড ট্রাম্প মার্কিন প্রেসিডেন্ট নির্বাচনে জিতেছেন",
    ],
}


def render(rows: dict[str, list[dict[str, Any]]]) -> str:
    """The Markdown table: posts called misleading, without and with the English search."""
    lines = [
        "# Searching for English fact-checks of regional-language posts",
        "",
        "Posts called misleading (likely_false or false) by the live app with Gemini on. "
        "Rebuild: `python -m ml.text.eval_regional_search` (live: results change).",
        "",
        "| Posts | The claim is | Without | With the English search |",
        "|---|---|---|---|",
    ]
    i = 0
    for (group, truth), posts in POSTS.items():
        part = {k: v[i : i + len(posts)] for k, v in rows.items()}
        i += len(posts)
        cells = [
            f"{sum(r['band'] in MISLEADING for r in part[k])} of {len(posts)}"
            for k in ("without", "with")
        ]
        lines.append(f"| {group} | {truth} | {cells[0]} | {cells[1]} |")
    lost = {k: sum(r["search"] != "ok" for r in v) for k, v in rows.items()}
    lines += [
        "",
        f"Posts with a failed search: {lost['without']} without, {lost['with']} with.",
        'Small hand-written sets. "chosen" posts picked the method; "new" ones came later, but are',
        "well-known rumours that English fact-checkers cover, so expect less on everyday posts.",
        "",
    ]
    return "\n".join(lines)


def main() -> None:
    """Run both variants and write the results."""
    os.environ["GROQ_API_KEY"] = ""  # only Gemini's labels count, so wait for Gemini instead
    os.environ["USE_MM_LLM"] = "true"
    from apps.api.routers import verify

    async def no_translation(*_: object, **__: object) -> str:
        return ""

    posts = [p for group in POSTS.values() for p in group]
    rows = {"with": asyncio.run(run(posts, pause=6))}
    verify.claim_in_english = no_translation
    rows["without"] = asyncio.run(run(posts, pause=3))
    out = Path("docs/results/regional_search")
    text = json.dumps(rows, indent=2, ensure_ascii=False)
    out.with_suffix(".json").write_text(text, encoding="utf-8")
    out.with_suffix(".md").write_text(render(rows), encoding="utf-8")
    print(render(rows))


if __name__ == "__main__":
    main()
