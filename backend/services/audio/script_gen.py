"""
Turn a notebook into a two-host podcast script.

The hard part is not the facts -- it is making them sound like people
talking. A model asked to "summarise as a conversation" writes two
narrators reading bullet points at each other, so the prompt pushes hard
on interruptions, reactions and plain speech.
"""

from backend.services import llm, settings_store, study

HOSTS: dict[str, tuple[str, str]] = {
    "en": ("Maya", "Sam"),       # A: curious guide, B: expert
    "ur": ("Zara", "Bilal"),
    "hi": ("Ananya", "Kabir"),
}

FALLBACK_TITLES: dict[str, str] = {
    "en": "Audio Overview",
    "ur": "آڈیو خلاصہ",
    "hi": "ऑडियो सारांश",
}

SYSTEM = "You write podcast dialogue from source documents. You never invent facts."


def hosts_for(language: str) -> tuple[str, str]:
    return HOSTS.get(language, HOSTS["en"])


def _build_prompt(language: str) -> str:
    host_a, host_b = hosts_for(language)

    base = f"""Write a podcast conversation about the documents below.

Two hosts:
- {host_a} (speaker "A") -- curious guide. Asks the questions a smart newcomer would ask. Reacts, pushes back, asks for examples.
- {host_b} (speaker "B") -- the expert. Explains clearly, uses analogies, never lectures for long.

Return ONLY a JSON array, nothing else:
[{{"speaker": "A", "line": "..."}}, {{"speaker": "B", "line": "..."}}]

Rules:
- 14 to 20 turns, alternating, starting with {host_a}.
- This is speech. Short sentences. No bullet points, no headings, no markdown, no stage directions, no "[laughs]".
- Every fact must come from the documents. If the material is thin, make the episode shorter rather than inventing content.
- Open by naming the subject in the first line. Close with one line that wraps up -- no "thanks for listening".
- Never write a speaker's name inside a line."""

    if language == "ur":
        return base + """
- Language: Write the entire dialogue strictly in Urdu script (Perso-Arabic / نستعلیق), NEVER in Roman Urdu (Latin letters).
- Use natural spoken Pakistani Urdu. English technical nouns or well-known terms (like API, software, AI, database) may appear naturally only where normal in spoken Pakistani Urdu, but keep the conversation and grammar in Urdu script.
- Use natural Urdu conversational fillers and reactions instead of English ones: e.g. "اچھا، واقعی؟", "ہاں بالکل", "تو پھر...", "مطلب یہ کہ...", "صحیح، لیکن...", "واہ".
- Write all numbers, dates, and percentages in pronounceable spoken Urdu form (e.g. "تقریباً اسی فیصد", not "~80%")."""

    if language == "hi":
        return base + """
- Language: Write the entire dialogue strictly in Devanagari script (हिन्दी), NEVER in Hinglish or Latin characters.
- Use natural spoken Hindi. English technical nouns may appear only where normal in everyday spoken Hindi, written naturally, while keeping the conversation and grammar in Devanagari Hindi.
- Use natural Hindi conversational fillers and reactions instead of English ones: e.g. "अच्छा, सच में?", "हाँ बिल्कुल", "तो फिर...", "मतलब ये कि...", "सही है, लेकिन...", "अरे वाह".
- Write all numbers, dates, and percentages in pronounceable spoken Hindi form (e.g. "लगभग अस्सी प्रतिशत", not "~80%")."""

    return base + """
- Use contractions and natural spoken English.
- Real reactions belong in the line itself: "wait, really?", "okay, so...", "huh".
- No numbers or symbols that are awkward to say aloud. Write "about 80 percent", not "~80%"."""


def _title_prompt(script: list[dict], language: str) -> str:
    opening = " ".join(t["line"] for t in script[:4])[:600]
    if language == "ur":
        return (
            "اس پوڈکاسٹ قسط کے لیے اردو رسم الخط (Perso-Arabic) میں ایک مختصر عنوان دیں۔ "
            "چار سے سات الفاظ، بغیر واوین، بغیر کولن، بغیر ذیلی عنوان۔ صرف عنوان لکھیں:\n\n"
            + opening
        )
    if language == "hi":
        return (
            "इस पॉडकास्ट एपिसोड के लिए देवनागरी हिन्दी में एक छोटा शीर्षक दें। "
            "चार से सात शब्द, बिना उद्धरण चिह्न, बिना कोलन, बिना उपशीर्षक। केवल शीर्षक लिखें:\n\n"
            + opening
        )
    return (
        "Give this podcast episode a short title. Four to seven words, "
        "no quotes, no colon, no subtitle. Reply with the title only.\n\n" + opening
    )


async def generate(
    nb_id: str, source_ids: list[str] | None = None, language: str = "en"
) -> tuple[list[dict], str, str]:
    """
    Build the script.

    Returns (script, title, model).
    """
    cfg, model = settings_store.active_config()

    context = study.notebook_context(nb_id, source_ids)
    if not context:
        raise ValueError("This notebook has no readable sources yet")

    prompt = _build_prompt(language)
    messages = [
        {"role": "system", "content": SYSTEM},
        {"role": "user", "content": f"{prompt}\n\n---\n\nDOCUMENTS\n\n{context}"},
    ]

    # Dialogue is long, and reasoning models spend budget before writing.
    script = []
    for attempt in range(2):
        raw = await llm.complete(cfg, model, messages, max_tokens=6000)
        script = _validate(study.parse_json_array(raw))
        if len(script) >= 4:
            break
        print(f"[Kitab] script attempt {attempt + 1} gave {len(script)} usable turns")

    if len(script) < 4:
        raise ValueError(
            "The model could not produce a usable script. Try again, or pick a different model."
        )

    return script, await _title(cfg, model, script, language), model


def _validate(items: list) -> list[dict]:
    """Keep only turns we can actually speak."""
    out = []
    for item in items:
        if not isinstance(item, dict):
            continue
        speaker = str(item.get("speaker", "")).strip().upper()[:1]
        line = str(item.get("line", "")).strip()
        if speaker in ("A", "B") and line:
            out.append({"speaker": speaker, "line": line})
    return out


async def _title(cfg, model, script: list[dict], language: str = "en") -> str:
    try:
        raw = await llm.complete(
            cfg,
            model,
            [{"role": "user", "content": _title_prompt(script, language)}],
            max_tokens=400,
        )
        title = raw.strip().strip('"').strip("«»“”'").strip()
        if title and len(title) < 90:
            return title
    except Exception:                                        # noqa: BLE001
        pass
    return FALLBACK_TITLES.get(language, FALLBACK_TITLES["en"])


def script_text(script: list[dict], language: str = "en") -> str:
    """A readable transcript, for saving to a note."""
    host_a, host_b = hosts_for(language)
    names = {"A": host_a, "B": host_b}
    return "\n\n".join(f"{names[t['speaker']]}: {t['line']}" for t in script)
