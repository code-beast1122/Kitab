"""
Study aids: summaries, flashcards and quizzes generated from a notebook.

Same rule as chat -- everything comes from the user's own sources. The
difference is that nobody asks a question here, so instead of retrieving
by similarity we sample across the whole notebook.
"""

import json
import re

from backend.db import queries as q
from backend.services import llm, settings_store

# How much source text to hand the model. Enough to be representative,
# small enough to fit a modest context window.
MAX_CHUNKS = 60
MAX_CHARS = 24_000


# ==================== PROMPTS ====================

SUMMARY_PROMPT = """Write a summary of the documents below.

- Open with one sentence saying what this material is.
- Then 4-6 bullet points covering the main ideas, in the order the material presents them.
- Plain language. No preamble, no "this document discusses", no closing line.
- Use only what is in the sources. If they are thin, keep the summary short rather than padding it."""

FLASHCARDS_PROMPT = """Create study flashcards from the documents below.

Return ONLY a JSON array, nothing else:
[{"front": "question or term", "back": "the answer"}]

- 8 to 12 cards.
- Front: a specific question or term. Back: a complete but short answer, one or two sentences.
- Cover the material broadly rather than crowding around one section.
- Facts must come from the sources. Invent nothing."""

QUIZ_PROMPT = """Write a multiple-choice quiz on the documents below.

Return ONLY a JSON array, nothing else:
[{"question": "...", "options": ["a", "b", "c", "d"], "answer": 0, "why": "one line explaining the right answer"}]

- 6 to 10 questions, 4 options each.
- "answer" is the index (0-3) of the correct option.
- Wrong options must be plausible and on-topic -- no filler.
- Everything must be answerable from the sources alone."""

SOURCE_SUMMARY_PROMPT = """In one or two sentences, say what this document is about.
Plain and specific. No preamble, no "this document". Under 30 words."""

# Budgets are generous on purpose: reasoning models spend a chunk of them
# thinking before a single visible word appears.
KINDS = {
    "summary":    ("Summary", SUMMARY_PROMPT, "text", 2000),
    "flashcards": ("Flashcards", FLASHCARDS_PROMPT, "json", 4000),
    "quiz":       ("Quiz", QUIZ_PROMPT, "json", 5000),
}


# ==================== CONTEXT ====================

def _sample(chunks: list, limit: int = MAX_CHUNKS) -> list:
    """
    Take an evenly spread sample so a long document is represented from
    beginning to end, not just its first few pages.
    """
    if len(chunks) <= limit:
        return chunks
    step = len(chunks) / limit
    return [chunks[int(i * step)] for i in range(limit)]


def notebook_context(nb_id: str, source_ids: list[str] | None = None) -> str:
    rows = q.fetch_notebook_chunks(nb_id, source_ids)
    if not rows:
        return ""

    blocks, size = [], 0
    for row in _sample(list(rows)):
        block = f"[{row['source_title']}] {row['text']}"
        if size + len(block) > MAX_CHARS:
            break
        blocks.append(block)
        size += len(block)

    return "\n\n".join(blocks)


# ==================== JSON PARSING ====================

def _strip_fence(text: str) -> str:
    """Pull the payload out of a ```json ... ``` block if there is one."""
    fence = re.search(r"```(?:json)?\s*(.+?)(?:```|$)", text, re.S)
    return fence.group(1).strip() if fence else text.strip()


def _trailing_commas(text: str) -> str:
    """`{"a": 1,}` and `[1, 2,]` are invalid JSON but models write them constantly."""
    return re.sub(r",(\s*[}\]])", r"\1", text)


def _split_objects(text: str) -> list[str]:
    """
    Walk the text and pull out every balanced {...} block.

    This is the salvage path. It survives a truncated array (the model hit its
    token limit mid-list), stray prose around the JSON, and a broken entry in
    the middle -- we simply keep the objects that do parse.
    """
    out: list[str] = []
    depth = start = 0
    in_string = escaped = False

    for i, ch in enumerate(text):
        if in_string:
            if escaped:
                escaped = False
            elif ch == "\\":
                escaped = True
            elif ch == '"':
                in_string = False
            continue

        if ch == '"':
            in_string = True
        elif ch == "{":
            if depth == 0:
                start = i
            depth += 1
        elif ch == "}" and depth:
            depth -= 1
            if depth == 0:
                out.append(text[start:i + 1])

    return out


def parse_json_array(raw: str):
    """
    Get a list of objects out of whatever the model actually sent.

    Models wrap JSON in prose, add trailing commas, and run out of tokens
    halfway through a list. Strict parsing throws all of that away over one
    bad character, so we fall back to rescuing the entries that are intact.
    """
    text = _trailing_commas(_strip_fence(raw))

    # 1. the happy path: it really is a JSON array
    start, end = text.find("["), text.rfind("]")
    if start != -1 and end > start:
        try:
            data = json.loads(text[start:end + 1])
            if isinstance(data, list) and data:
                return data
        except json.JSONDecodeError:
            pass   # fall through and salvage

    # 2. rescue whatever objects survived
    salvaged = []
    for blob in _split_objects(text):
        try:
            item = json.loads(blob)
        except json.JSONDecodeError:
            continue
        if isinstance(item, dict):
            salvaged.append(item)

    if not salvaged:
        raise ValueError("The model did not return anything we could read as cards")
    return salvaged


def validate(kind: str, data: list) -> list:
    """Drop malformed entries rather than showing the user a broken card."""
    if kind == "flashcards":
        return [
            {"front": str(d["front"]).strip(), "back": str(d["back"]).strip()}
            for d in data
            if isinstance(d, dict) and d.get("front") and d.get("back")
        ]

    if kind == "quiz":
        out = []
        for d in data:
            if not isinstance(d, dict):
                continue
            options = d.get("options")
            answer = d.get("answer")
            if not (d.get("question") and isinstance(options, list) and len(options) >= 2):
                continue
            if not isinstance(answer, int) or not 0 <= answer < len(options):
                continue
            out.append({
                "question": str(d["question"]).strip(),
                "options": [str(o).strip() for o in options],
                "answer": answer,
                "why": str(d.get("why", "")).strip(),
            })
        return out

    return data


# ==================== GENERATION ====================

async def generate(kind: str, nb_id: str, source_ids: list[str] | None = None) -> dict:
    """Build one study aid. Returns {kind, title, format, content}."""
    if kind not in KINDS:
        raise ValueError(f"Unknown study aid: {kind}")

    title, prompt, fmt, max_tokens = KINDS[kind]
    cfg, model = settings_store.active_config()

    context = notebook_context(nb_id, source_ids)
    if not context:
        raise ValueError("This notebook has no readable sources yet")

    messages = [
        {"role": "system", "content": "You make study material from documents. Use only what the documents say."},
        {"role": "user", "content": f"{prompt}\n\n---\n\nDOCUMENTS\n\n{context}"},
    ]

    if fmt == "text":
        raw = await llm.complete(cfg, model, messages, max_tokens=max_tokens)
        return {"kind": kind, "title": title, "format": "text",
                "content": raw.strip(), "model": model}

    # Structured output is the flaky part, so give it a second attempt before
    # showing the user an error.
    items, last_error = [], None
    for attempt in range(2):
        try:
            raw = await llm.complete(cfg, model, messages, max_tokens=max_tokens)
            items = validate(kind, parse_json_array(raw))
            if items:
                break
        except ValueError as e:
            last_error = e
        if attempt == 0:
            print(f"[Kitab] {kind}: unreadable reply, retrying once")

    if not items:
        raise ValueError(
            f"The model's reply could not be turned into usable {kind}. "
            f"Try again, or pick a different model." + (f" ({last_error})" if last_error else "")
        )

    return {"kind": kind, "title": title, "format": "json",
            "content": items, "model": model}


async def summarise_source(chunks: list[str]) -> str:
    """A one-line description shown under a source in the panel."""
    cfg, model = settings_store.active_config()
    sample = "\n\n".join(chunks[:6])[:6000]

    reply = await llm.complete(
        cfg, model,
        [{"role": "user", "content": f"{SOURCE_SUMMARY_PROMPT}\n\n---\n\n{sample}"}],
        max_tokens=600,
    )
    return reply.strip().strip('"')
