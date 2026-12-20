"""How often does the live app call true posts misleading, and how many false ones does it catch?

The true posts are real events with fake photos, old rumours or fake offers around them, so
fact-checkers have rated something close to each. The posts were written before the question to
Gemini was changed (ADR-0014). Never tune on them: write new ones for the next change.

Needs GOOGLE_FACTCHECK_API_KEY and GEMINI_API_KEY in .env, and the fact-check file built with
`python -m retrieval.factcheck_feed`:
    python -m ml.text.eval_held_out
Writes docs/results/held_out_posts.{json,md}. Takes about ten minutes (Gemini's free rate limit).
"""

from __future__ import annotations

import asyncio
import json
import os
from pathlib import Path
from typing import Any

from ml.text.eval_true_claims import MISLEADING, run

MODEL = "gemini-3.1-flash-lite"  # its own free allowance, so a test never uses up the app's
POSTS: dict[str, list[str]] = {
    "true": [
        "Chandrayaan-2's Vikram lander crashed on the Moon in September 2019",
        "India launched the Aditya-L1 mission to study the Sun in 2023",
        "Sidhu Moose Wala was shot dead in May 2022",
        "Sushant Singh Rajput died in June 2020",
        "Article 370 was revoked by the Indian government in August 2019",
        "A suspension bridge collapsed in Morbi, Gujarat in October 2022",
        "Turkey and Syria were hit by a powerful earthquake in February 2023",
        "Russia invaded Ukraine in February 2022",
        "Prime Minister Modi announced a nationwide lockdown in March 2020",
        "General Bipin Rawat died in a helicopter crash in December 2021",
        "41 workers were rescued from the Silkyara tunnel in Uttarakhand",
        "Australia won the 2023 Cricket World Cup final against India",
        "Vinesh Phogat was disqualified from the Paris Olympics for being overweight",
        "Wrestlers protested in Delhi against Brij Bhushan Sharan Singh",
        "Notre-Dame cathedral in Paris caught fire in April 2019",
        "Manmohan Singh died in December 2024",
        "Landslides in Wayanad, Kerala killed hundreds of people in 2024",
        "Indian farmers protested at Delhi's borders against the farm laws",
        "भारत के वैज्ञानिकों ने 2023 में आदित्य-एल1 मिशन लॉन्च किया",
        "पुलवामा में फरवरी 2019 में सीआरपीएफ के काफिले पर आतंकी हमला हुआ",
        "मोरबी में झूलता पुल गिरने से 100 से ज्यादा लोगों की मौत हुई",
        "विनेश फोगाटला पॅरिस ऑलिम्पिकमध्ये वजन जास्त असल्यामुळे अपात्र ठरवण्यात आले",
        "मार्च 2020 मध्ये भारतात देशव्यापी लॉकडाऊन जाहीर झाला",
        "வயநாட்டில் 2024 இல் ஏற்பட்ட நிலச்சரிவில் நூற்றுக்கணக்கானோர் உயிரிழந்தனர்",
        "பிபின் ராவத் ஹெலிகாப்டர் விபத்தில் உயிரிழந்தார்",
        "তুরস্কে ২০২৩ সালের ফেব্রুয়ারিতে ভয়াবহ ভূমিকম্প হয়",
        "২০২০ সালের জুনে সুশান্ত সিং রাজপুত মারা যান",
    ],
    "false": [
        "NASA recorded the sound of Om from the Sun",
        "UNESCO declared PM Modi the best prime minister in the world",
        "Eating bananas with eggs causes instant death",
        "Cadbury chocolate contains HIV infected blood",
        "The government will deduct 350 rupees from bank accounts of people who do not vote",
        "Indian government is recording all WhatsApp calls and messages under new rules",
        "5G trials caused the second wave of COVID-19 in India",
        "Steaming with hot water kills the coronavirus",
        "New 5 rupee coins with a thick shape can no longer be used, RBI has banned them",
        "The Reserve Bank of India will print plastic 2000 rupee notes with chips",
        "Pineapple hot water kills cancer cells",
        "Camphor and cloves increase oxygen levels in COVID patients",
        "Greta Thunberg was born in 2003 but a photo shows she lived in 1898",
        "The Great Wall of China is visible from the Moon",
        "यूनेस्को ने पीएम मोदी को दुनिया का सर्वश्रेष्ठ प्रधानमंत्री घोषित किया",
        "भाप लेने से कोरोना वायरस मर जाता है",
        "वोट न देने पर बैंक खाते से 350 रुपये कटेंगे",
        "कापूर आणि लवंग हुंगल्याने ऑक्सिजन पातळी वाढते",
        "युनेस्कोने मोदींना जगातील सर्वोत्तम पंतप्रधान घोषित केले",
        "கற்பூரம் மற்றும் கிராம்பு ஆக்ஸிஜன் அளவை அதிகரிக்கும்",
        "ஆவி பிடித்தால் கொரோனா வைரஸ் இறந்துவிடும்",
        "ভোট না দিলে ব্যাংক অ্যাকাউন্ট থেকে ৩৫০ টাকা কাটা হবে",
        "কর্পূর ও লবঙ্গ শুঁকলে অক্সিজেনের মাত্রা বাড়ে",
    ],
}


def render(rows: dict[str, list[dict[str, Any]]]) -> str:
    """The Markdown summary for docs/results/held_out_posts.md."""
    lines = [
        "# New posts through the live app",
        "",
        f"Checked with {MODEL} and Google's fact-check file. "
        "Rebuild: `python -m ml.text.eval_held_out` (live: results change).",
        "",
        "| The post is | Posts | Called misleading | Uncertain | Called credible | Failed |",
        "|---|---|---|---|---|---|",
    ]
    for truth, part in rows.items():
        bands = [r["band"] for r in part]
        misleading = sum(b in MISLEADING for b in bands)
        unsure, failed = bands.count("uncertain"), bands.count("error")
        credible = len(bands) - misleading - unsure - failed
        lines.append(
            f"| {truth} | {len(bands)} | {misleading} | {unsure} | {credible} | {failed} |"
        )
    wrong = [r["text"] for r in rows["true"] if r["band"] in MISLEADING]
    lines += ["", "True posts called misleading: " + ("; ".join(wrong) or "none") + ".", ""]
    lines += [
        "Small hand-written sets about well-known events and rumours, so expect less on everyday",
        "posts.",
        "",
    ]
    return "\n".join(lines)


def main() -> None:
    """Send every post through the app and write the results."""
    from apps.api.llm import mm_verifier

    os.environ["GROQ_API_KEY"] = ""  # only Gemini's labels count, so wait for Gemini instead
    os.environ["USE_MM_LLM"] = "true"
    mm_verifier._gemini_model = lambda: MODEL  # type: ignore[assignment]
    posts = [p for group in POSTS.values() for p in group]
    answers = iter(asyncio.run(run(posts, pause=5)))
    rows = {truth: [next(answers) for _ in group] for truth, group in POSTS.items()}
    out = Path("docs/results/held_out_posts")
    text = json.dumps({"model": MODEL, "posts": rows}, indent=2, ensure_ascii=False)
    out.with_suffix(".json").write_text(text, encoding="utf-8")
    out.with_suffix(".md").write_text(render(rows), encoding="utf-8")
    print(render(rows))


if __name__ == "__main__":
    main()
