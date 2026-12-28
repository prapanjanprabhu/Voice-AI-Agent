"""Keyword rules for Hindi, English and Hindi written in Latin letters.

Two uses:
1. Replies that match is_urgent or is_opt_out are read here and never sent to
   the model. Safety and consent must not depend on a language model.
2. extract() replaces the model when LLM_MODEL=offline, so the project runs
   without an API key.
"""
import re

from app.models import SLOTS, CustomerReply


def _rx(*parts: str) -> re.Pattern:
    return re.compile("|".join(parts), re.IGNORECASE)


# A false alarm only costs a human a minute, so these lean towards matching.
URGENT = _rx(r"\bburning\b", r"\bburnt\b", r"\bsmok(e|ing)\b", r"\bspark", r"\b(on|caught|catch(ing|es)?) fire\b",
             r"\belectric(al)? shock", r"\bgas leak", r"\bjal(ne|a)? (ki|rah[ai]|gay[ai])", r"\bdhu?an?\b",
             r"\bchingari", r"\bcurrent (lag|maar)", "जलने", "जल रह", "जल गय", "धुआं", "धुआँ", "चिंगारी", "करंट", "आग लग")
# "Don't call before 10" is a time preference, not an opt-out.
OPT_OUT = _rx(r"\b(do not|don['’]?t|never) (ever )?call\b(?! (me |us )?(before|after|until|till|at)\b)",
              r"\bstop calling\b", r"\bremove my number\b", r"\b(call|phone) mat\b",
              "(कॉल|फोन|फ़ोन) (मत|नहीं|न) कर")

CANCEL = _rx(r"\bcancel", r"\bradd\b", r"\balready (fixed|repaired)\b", r"\bdo(n['’]t| not) need\b", "रद्द", "कैंसिल", "कैंसल")
NOT_HOME = _rx(r"\b(not|won['’]t) be (at )?(home|there|available)\b", r"\b(not|nobody|no one)( is)? (at )?home\b",
               r"\bout of town\b", r"\bghar (par |pe )?nah?in?\b", "घर (पर |में )?नहीं")
RESCHEDULE = _rx(r"\breschedul", r"\b(change|different|another|other) (the )?(time|slot)\b", r"\btime badal", "समय बदल", "दूसरा समय")
YES = _rx(r"^\W*(yes|yeah|yep|ok|okay|sure|fine|haan?|ji|theek|thik)\b", r"\bsame (time|slot)\b", r"^\W*(हाँ|हां|जी|ठीक)")
QUESTION = _rx(r"\?", r"^\W*(how|what|when|which|who|why|do you|is there|are you)\b", r"\bkitn[aei]\b", "कितन", "^क्या")
OTHER_DAY = _rx(r"\bday after\b", r"\bnext (week|month)\b", r"\b(mon|tues|wednes|thurs|fri|satur|sun)day\b",
                r"\bpars(o|on)\b", r"\bagle hafte\b", "परसों", "अगले (हफ्ते|सप्ताह)", "सोमवार", "मंगलवार", "बुधवार",
                "गुरुवार", "शुक्रवार", "शनिवार", "रविवार")
LANDMARK = _rx(r"\b(near|opposite|behind|next to|beside|in front of)\b", r"\bke (paas|pass|samne|piche|peeche)\b",
               "के पास", "के सामने", "के पीछे", "के बगल")
HEDGE = _rx(r"\bmaybe\b", r"\bperhaps\b", r"\bnot sure\b", r"\bany ?time\b", r"\bsome ?time\b", r"\bshayad\b",
            r"\bkabhi bhi\b", r"\b(before|by|until)\b", r"\bse pehle\b", "शायद", "कभी भी", "से पहले", "तक")
HINGLISH = _rx(r"\b(hai|nahi|nahin|haan|mein|baje|kal|ghar|ke paas|karo|kitna|mat|aaiye|theek)\b")

# Parts of the day and the slots each could mean.
DAY_PARTS = [
    (_rx(r"\bafter lunch\b", r"\bafternoon\b", r"\bdopahar\b", "दोपहर"), ["14-16", "16-18"]),
    (_rx(r"\bmorning\b", r"\bsubah\b", "सुबह"), ["09-11", "11-13"]),
    (_rx(r"\bevening\b", r"\bsha?am\b", "शाम"), ["16-18"]),
]

NIGHT = _rx(r"\bnight\b", r"\braat\b", "रात")

NUMBER_WORDS = {
    "एक": 1, "दो": 2, "तीन": 3, "चार": 4, "पांच": 5, "पाँच": 5, "नौ": 9, "दस": 10, "ग्यारह": 11, "बारह": 12,
    "ek": 1, "do": 2, "teen": 3, "char": 4, "chaar": 4, "paanch": 5, "nau": 9, "das": 10, "gyarah": 11, "barah": 12,
    "nine": 9, "ten": 10, "eleven": 11, "twelve": 12, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5,
}
HOUR_TO_SLOT = {9: "09-11", 10: "09-11", 11: "11-13", 12: "11-13", 14: "14-16", 15: "14-16", 16: "16-18", 17: "16-18"}
_HOUR = r"(\d{1,2}|" + "|".join(NUMBER_WORDS) + r")"
# A number counts as a time only next to a time word or inside a range, so
# "gate 2" in an address is not read as 2 o'clock.
CLOCK = re.compile(
    rf"(?<!\w){_HOUR}(?::\d\d)?\s*(?:(am|pm|a\.m\.|p\.m\.|o['’]?clock|baje|बजे)|(?:to|-|–|and|se|से)\s*{_HOUR}(?!\w))",
    re.IGNORECASE)


def is_urgent(text: str) -> bool:
    return bool(URGENT.search(text))


def is_opt_out(text: str) -> bool:
    return bool(OPT_OUT.search(text))


def find_language(text: str) -> str:
    return "hi" if re.search(r"[\u0900-\u097F]", text) or HINGLISH.search(text) else "en"


def find_slots(text: str) -> tuple[str | None, list[str]]:
    """Return (one clear slot or None, slots that a vague time could mean)."""
    slots: list[str] = []
    if clock := CLOCK.search(text):
        word = clock.group(1).lower()
        hour = int(word) if word.isdigit() else NUMBER_WORDS[word]
        suffix = (clock.group(2) or "").lower()
        evening = suffix.startswith("p") or NIGHT.search(text)
        # Without am or pm, 1 to 7 means the afternoon: nobody books a repair at 4 am.
        if hour < 12 and (evening or (hour < 8 and not suffix.startswith("a"))):
            hour += 12
        slots = [HOUR_TO_SLOT[hour]] if hour in HOUR_TO_SLOT else []
    if not slots:
        slots = next((options for pattern, options in DAY_PARTS if pattern.search(text)), [])
    if len(slots) == 1 and not HEDGE.search(text):
        return slots[0], []
    if not slots and re.search(r"any ?time|kabhi bhi|कभी भी", text, re.IGNORECASE):
        return None, list(SLOTS)
    return None, list(slots)


def _find_intent(text: str, has_time: bool) -> str:
    if is_opt_out(text):
        return "opt_out"
    if NOT_HOME.search(text):
        return "not_home"
    if QUESTION.search(text) and not has_time:   # "Can you come at 4?" is a time, not a question
        return "question"
    if CANCEL.search(text):
        return "cancel"
    if RESCHEDULE.search(text):
        return "reschedule"
    if YES.search(text):
        return "confirm"
    return "provide_details"


def extract(inputs: dict) -> CustomerReply:
    """Offline replacement for the model. `inputs` matches the prompt variables in app/llm.py."""
    text, asked = inputs["reply"].strip(), inputs["asked"]
    slot, possible = find_slots(text)
    other_day = OTHER_DAY.search(text)
    intent = _find_intent(text, bool(slot or possible))
    reply = CustomerReply(
        intent=intent, urgent=is_urgent(text), language=find_language(text),
        preferred_slot=None if other_day else slot, possible_slots=[] if other_day else possible,
        other_day=other_day.group(0) if other_day else None,
        question=text if intent == "question" else None)
    if intent in ("provide_details", "confirm", "reschedule"):
        # "Fridge not cooling, near SBI bank, 4 pm" answers three questions at once.
        for part in (p.strip(" .") for p in re.split(r"[,;।]", text)):
            if LANDMARK.search(part):
                reply.landmark = reply.landmark or part
            elif len(part) > 2 and not (YES.search(part) or CLOCK.search(part) or any(find_slots(part))):
                if asked == "problem":
                    reply.problem = reply.problem or part
                elif asked == "landmark":
                    reply.landmark = reply.landmark or part
    if reply.urgent and not reply.problem:
        reply.problem = text
    if intent == "provide_details" and not any(
            (reply.problem, reply.landmark, slot, possible, other_day, reply.urgent)):
        reply.intent = "unclear"
    return reply
