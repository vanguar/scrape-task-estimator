from __future__ import annotations

import json
import logging
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from app.schemas_builder import ApiFieldMap

logger = logging.getLogger(__name__)

_SYSTEM_PROMPT = """\
You are a precise field-mapping assistant for web scraping pipelines.
Given a list of desired output field names and the actual key names from a JSON API response,
return a JSON object mapping each desired field to the best matching API key.

Rules:
- Only use keys from the provided sample_keys list. Never invent keys.
- Prefer exact matches first, then semantic matches (e.g. "description"→"summary", "author"→"writer").
- If no reasonable match exists, set the value to null.
- Return only valid JSON with no explanation or markdown fences.\
"""


def _build_user_message(
    desired_fields: list[str],
    sample_keys: list[str],
    task_text: str | None,
) -> str:
    parts: list[str] = []
    if task_text:
        parts.append(f"Task context: {task_text.strip()[:400]}")
    parts.append(f"Desired fields: {json.dumps(desired_fields)}")
    parts.append(f"API sample keys: {json.dumps(sample_keys)}")
    parts.append("Return JSON mapping:")
    return "\n".join(parts)


async def map_fields_with_llm(
    desired_fields: list[str],
    sample_keys: list[str],
    task_text: str | None = None,
    api_key: str = "",
) -> dict[str, str | None] | None:
    """
    Call OpenAI GPT to semantically map desired_fields → sample_keys.
    Returns None on any error so callers can fall back gracefully.
    """
    if not api_key:
        return None

    if not desired_fields or not sample_keys:
        return None

    try:
        from openai import AsyncOpenAI
    except ImportError:
        logger.debug("openai package not installed; LLM field mapping skipped")
        return None

    try:
        client = AsyncOpenAI(api_key=api_key)

        response = await client.chat.completions.create(
            model="gpt-4o-mini",
            max_tokens=256,
            temperature=0,
            messages=[
                {"role": "system", "content": _SYSTEM_PROMPT},
                {"role": "user", "content": _build_user_message(desired_fields, sample_keys, task_text)},
            ],
        )

        raw = (response.choices[0].message.content or "").strip()

        # strip optional markdown fences the model might include anyway
        if raw.startswith("```"):
            raw = raw.split("```")[1]
            if raw.startswith("json"):
                raw = raw[4:]
            raw = raw.strip()

        mapping: dict = json.loads(raw)

        # validate: only keep keys that exist in sample_keys, reject hallucinations
        sample_keys_lower = {k.lower(): k for k in sample_keys}
        result: dict[str, str | None] = {}
        for field in desired_fields:
            raw_val = mapping.get(field)
            if raw_val is None:
                result[field] = None
            else:
                matched = sample_keys_lower.get(str(raw_val).lower())
                result[field] = matched  # None if LLM hallucinated a key

        return result

    except Exception as exc:
        logger.debug("LLM field mapping failed: %s", exc)
        return None


async def enrich_field_maps_with_llm(
    field_maps: list[ApiFieldMap],
    sample_keys: list[str],
    task_text: str | None,
    api_key: str,
    config_notes: list[str],
) -> list[ApiFieldMap]:
    """
    Improve heuristically self-mapped fields using the LLM.
    Fields where field_name == source_key AND the key isn't in sample_keys
    are the ones the heuristic missed — those are the candidates.
    """
    from app.schemas_builder import ApiFieldMap as _ApiFieldMap

    if not api_key or not sample_keys:
        return field_maps

    sample_keys_lower = {k.lower() for k in sample_keys}

    unmapped_fields = [
        fm.field_name
        for fm in field_maps
        if fm.field_name.lower() == fm.source_key.lower()
        and fm.field_name.lower() not in sample_keys_lower
    ]

    if not unmapped_fields:
        return field_maps

    llm_result = await map_fields_with_llm(
        desired_fields=unmapped_fields,
        sample_keys=sample_keys,
        task_text=task_text,
        api_key=api_key,
    )

    if not llm_result:
        return field_maps

    improved: list[ApiFieldMap] = []
    llm_hits: list[str] = []
    for fm in field_maps:
        suggestion = llm_result.get(fm.field_name)
        if suggestion is not None and fm.field_name in unmapped_fields:
            improved.append(_ApiFieldMap(field_name=fm.field_name, source_key=suggestion))
            llm_hits.append(f"{fm.field_name}->{suggestion}")
        else:
            improved.append(fm)

    if llm_hits:
        config_notes.append("LLM field mapping improved: " + ", ".join(llm_hits))

    return improved
