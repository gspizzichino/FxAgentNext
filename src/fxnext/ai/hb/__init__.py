"""H-B (hb-cbcomm-002): change in central bank communication measured by the AI.

Protocol: ``docs/M15-prereg-hb-cbcomm-002.md`` (draft until frozen). It replaces
``hb-cbcomm-001``, frozen and tested but never started (``docs/M15-hb-cbcomm-001-
archivio.md``): the 001 archive ``data/ai/hb-cbcomm-001/`` is kept as it is and never
counts for 002. Separate from the shadow AI of M7 (no shared store, prompt or
evaluation) and from the engine (import-linter). Nothing here places orders or reads
holdout data.
"""

EXPERIMENT_ID = "hb-cbcomm-002"
ARCHIVED = {
    # id: (sha256 of the frozen document, prompt+schema sha of the tested code, commit)
    "hb-cbcomm-001": (
        "6a36f0cfe8d7399a565e78a31f0a9de66d1fda10af8407d5a20589bb5c15d987",
        "9d1aa000f7d4fa7cde699a7b6143fc360dd995c097b69a689945c6c1722f5411",
        "a30c4fcf78abcd03eed979a2fdfaf57cad60350b",
    ),
}
FROZEN_DOC_SHA = ARCHIVED["hb-cbcomm-001"][0]  # the 001 document must never change
