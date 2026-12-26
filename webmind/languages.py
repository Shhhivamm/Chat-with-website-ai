"""Answer language preferences shared by chat and comparison requests."""
from typing import Literal

Language = Literal["auto", "en", "hi", "hinglish"]

INSTRUCTIONS = {
    "auto": (
        "Use the language explicitly requested in the latest question, otherwise match that "
        "question's language and script. Hindi in Devanagari requires Hindi throughout, "
        "including ALL follow-up questions. For Hindi typed in Latin letters use Hinglish."
    ),
    "en": "Respond in English.",
    "hi": "Respond in natural Hindi using Devanagari script.",
    "hinglish": "Respond in conversational Hinglish, mixing Hindi grammar and English terms using Latin letters only. Example style: Iska main purpose examples dena hai.",
}

# Localized table labels and the message for a question with no evidence.
LABELS = {
    "en": ("Topic", "No evidence found", "I couldn't find enough information in the retrieved passages to answer that."),
    "hi": ("विषय", "जानकारी नहीं मिली", "इस सवाल का जवाब देने के लिए स्रोतों में पर्याप्त जानकारी नहीं मिली।"),
    "hinglish": ("Topic", "Jaankari nahi mili", "Is sawaal ka jawab dene ke liye sources mein enough information nahi mili."),
}


def language_prompt(language: Language):
    return (INSTRUCTIONS[language] + " Apply this to the answer, table topics and cells, suggested questions "
            "and chat title, regardless of the source language. Preserve names, code and JSON keys. "
            "Add a JSON field language containing en, hi, or hinglish for these languages, "
            "or the ISO language code otherwise. ")


def labels(language, result):
    code = result.get("language") if language == "auto" and isinstance(result, dict) else language
    return LABELS.get(code, LABELS["en"]) if isinstance(code, str) else LABELS["en"]
