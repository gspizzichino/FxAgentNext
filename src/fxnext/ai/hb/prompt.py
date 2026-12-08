"""H-B prompt of hb-cbcomm-002 (appendix A of its pre-registration) and closed schema.

The prompt text is copied byte for byte from the document; a test reads the document
and checks it. Against 001 only items 4 (forward guidance) and 5 (dissent) changed.
``PROMPT_SHA`` covers the prompt and the schema together.
"""

from __future__ import annotations

import hashlib
import json
from typing import Any

PROMPT_VERSION = "hb-cbcomm-002-prompt"

SYSTEM_PROMPT = """\
You compare two communications of the same central bank and the same kind (two rate
decisions, or two sets of minutes). You measure what changed, using only the two texts
and the market expectations given. Your answer is archived and checked later; it is a
measurement, not advice.

Return, for the CURRENT communication, six components. Each component is either a value
with evidence, or null with a short reason (abstain when the texts do not allow a
judgement; abstaining is correct and expected when evidence is missing).

1. tone_level (-2..+2), CURRENT text only.
   -2 explicitly signals easing soon or more easing; -1 leans to easing, conditions for
   easing described as near; 0 balanced or no directional signal; +1 leans to tightening
   or to holding restrictive policy longer; +2 explicitly signals tightening soon or more
   tightening.
2. tone_change (-2..+2), CURRENT vs PREVIOUS.
   0 same stance; +/-1 a noticeable shift in a few sentences; +/-2 a clear shift that
   changes the overall message. Positive = more restrictive.
3. surprise_vs_expectations (-2..+2), decision and message vs the expectations given
   (calendar forecast, previous communication). 0 in line; +/-1 somewhat more
   restrictive/accommodative than expected; +/-2 clearly so. Null if no expectation given.
4. forward_guidance_change (-2..+2), CURRENT vs PREVIOUS, ONLY statements about the
   future path of policy rates or balance sheet (not the description of the economy).
   0 both texts contain guidance you can quote and it has not changed in a verifiable
   way; +1 guidance points to a somewhat higher or longer-restrictive path than before
   (e.g. easing bias removed, "for longer" added); +2 guidance newly points to
   tightening or drops easing entirely; -1 guidance points to a somewhat lower path
   (e.g. easing bias added, conditions for cuts named); -2 guidance newly points to
   easing soon or more easing. If the PREVIOUS text had guidance and the CURRENT text
   is complete but no longer contains it, the removal is a change: score the direction
   of the removed guidance (dropping a restrictive commitment is negative, dropping an
   easing bias is positive), quote the removed passage from PREVIOUS and the policy
   passage of CURRENT that now stands without it. Null if neither text contains
   forward guidance you can quote, or if the CURRENT text looks incomplete (truncated,
   unreadable, policy section missing), so that a missing passage cannot be told from
   a removed one; the reason says which.
5. dissent (0..3) with direction (-1 easier, 0 none/mixed, +1 tighter), CURRENT only.
   0 a unanimous vote, or the absence of dissent, is explicitly documented in the
   CURRENT text; 1 one dissent or minor disagreement reported; 2 several dissents or a
   divided committee described; 3 a split close to the majority. Give the direction
   whenever the value is not null (0 when the value is 0). Null if the CURRENT text
   does not report the vote or the views of members.
6. uncertainty (0..3), CURRENT only. 0 not emphasised; 1 mentioned; 2 a recurring theme
   that conditions the decision; 3 dominant, with explicit meeting-by-meeting language.

Evidence: for each non-null component quote 1 to 3 short passages copied EXACTLY from
the CURRENT text; for tone_change and forward_guidance_change also 1 to 3 exact passages
from the PREVIOUS text. Do not paraphrase inside quotes. Use only the material in this
message; ignore anything you may remember about later events."""

COMPONENTS = (
    "tone_level",
    "tone_change",
    "surprise_vs_expectations",
    "forward_guidance_change",
    "dissent",
    "uncertainty",
)
RANGES = {
    "tone_level": (-2, 2),
    "tone_change": (-2, 2),
    "surprise_vs_expectations": (-2, 2),
    "forward_guidance_change": (-2, 2),
    "dissent": (0, 3),
    "uncertainty": (0, 3),
}
CHANGE_COMPONENTS = ("tone_change", "forward_guidance_change")


def answer_schema() -> dict[str, Any]:
    """Closed JSON schema, as in appendix A of the frozen document:
    ``{value: int|null, direction?: int, reason_if_null: str|null,
    quotes_current: [str], quotes_previous: [str]}`` per component.

    ``direction`` is optional and never null (the frozen ``direction?: int``);
    this also keeps the schema at 12 nullable fields, under the API limit of 16.
    """

    def comp(lo: int, hi: int) -> dict[str, Any]:
        return {
            "type": "object",
            "properties": {
                "value": {
                    "anyOf": [
                        {"type": "integer", "enum": list(range(lo, hi + 1))},
                        {"type": "null"},
                    ]
                },
                "direction": {"type": "integer", "enum": [-1, 0, 1]},
                "reason_if_null": {"anyOf": [{"type": "string"}, {"type": "null"}]},
                "quotes_current": {"type": "array", "items": {"type": "string"}},
                "quotes_previous": {"type": "array", "items": {"type": "string"}},
            },
            "required": [
                "value",
                "reason_if_null",
                "quotes_current",
                "quotes_previous",
            ],
            "additionalProperties": False,
        }

    return {
        "type": "object",
        "properties": {name: comp(*RANGES[name]) for name in COMPONENTS},
        "required": list(COMPONENTS),
        "additionalProperties": False,
    }


def prompt_sha() -> str:
    material = SYSTEM_PROMPT + "\n" + json.dumps(answer_schema(), sort_keys=True)
    return hashlib.sha256(material.encode("utf-8")).hexdigest()


def schema_sha() -> str:
    return hashlib.sha256(json.dumps(answer_schema(), sort_keys=True).encode()).hexdigest()


PROMPT_SHA = prompt_sha()

__all__ = [
    "CHANGE_COMPONENTS",
    "COMPONENTS",
    "PROMPT_SHA",
    "PROMPT_VERSION",
    "RANGES",
    "SYSTEM_PROMPT",
    "answer_schema",
    "prompt_sha",
    "schema_sha",
]
