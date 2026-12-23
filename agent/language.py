"""Detect Bangla script, Banglish (Bangla in Latin letters) and English."""
import re
from typing import Optional

BANGLA_DIGITS = str.maketrans("০১২৩৪৫৬৭৮৯", "0123456789")

# Common Banglish words. Left out: words that English messages use too, such as
# ache, eta, rate and chai.
_BANGLISH = set(
    """
    ami atai etai amar amake amra amader tumi tomar tomake tomra tomader apni apnar apnake
    tui tor ota ekta ekti ektu achhe achi achho acho nei nai kothay kothae
    kobe keno kivabe kibhabe kemon kamon koto kon kar kake kichu kichhu shob
    bhalo valo bhai dada didi koro korbo korba korben korchi korcho korche korchhi
    kore korte korle koris hobe hobena hoyeche hoyechhe hocche hochhe hoy hoye
    jabo jabe jacchi jachhi gechi gelo bolo bolun bolbo bole bolte bolchi dao
    dekho dekhao dekhabo din debo dite chao lagbe lagche parbo parbe parba
    paro paren parchi parchhi jani janina jano janen bujhlam bujhte bujhchi
    ekhon akhon aaj ajke ajker kal kalke kalker shokal sokal dupur bikel shondha
    raat ebar abar tarpor taile tahole kintu ebong othoba jonno jonyo sathe
    shathe theke diye niye mone rakho rekho koriye khabar khabo khete ghum
    onek beshi shudhu sudhu kaj kaaj banglay hae haan dhonnobad
    nomoskar nomoshkar assalamu
    """.split()
)


def clean_text(text: str) -> str:
    """Drop NUL and lone surrogates, which SQLite and HTTP cannot store."""
    return text.replace("\0", "").encode("utf-8", "ignore").decode("utf-8")


def parse_id(value: str) -> Optional[int]:
    """'5', '#5' or '৫' -> 5; None for anything else."""
    value = value.strip().lstrip("#")
    return int(value) if value.isdecimal() and len(value) <= 15 else None


def detect_language(text: str, default: str = "bn") -> str:
    """Return 'bn', 'banglish' or 'en'; `default` when there are no letters."""
    bangla = sum("\u0980" <= c <= "\u09ff" and not c.isdigit() for c in text)
    latin = sum(c.isascii() and c.isalpha() for c in text)
    if not bangla and not latin:
        return default
    if bangla * 3 >= latin:  # mixed text such as "Python কোড লেখো" is Bangla
        return "bn"
    words = re.findall(r"[a-z]+", text.lower())
    hits = sum(word in _BANGLISH for word in words)
    if hits >= 2 or (hits and hits * 5 >= len(words)):
        return "banglish"
    return "en"
