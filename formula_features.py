"""Offline-only review outputs. Never join them into real-time predictors."""

from collections import Counter
from formula_service import fixed, valid_formulas


def views(attempt, cutoff):
    result = []
    written = False
    for action in attempt["actions"]:
        if action["t"] >= cutoff:
            break
        if action["type"] == "pen":
            written = True
        elif action["type"] == "formula_view":
            result.append(
                dict(ms=action["t"] - attempt["start"], before_writing=not written)
            )
    return result


def review_rows(a, base):
    if not valid_formulas(a):
        raise ValueError("invalid_formula_log")
    events = a.get("review_events")
    counts = Counter(e["type"] for e in events or [])
    edits = Counter(e["method"] for e in events or [] if e["type"] == "edit")
    confirmed = a.get("formulas", [])
    view_log = views(a, a["end"] + 1)
    summary = dict(
        **base,
        phase="post_submit",
        views=view_log,
        events=events,
        event_counts=dict(counts) if events is not None else None,
        edit_methods=dict(edits) if events is not None else None,
        restore_count=counts["restore"] if events is not None else None,
        history_count=len(a.get("formula_history", [])),
        draft_pending=a.get("formula_draft") is not None,
        confirmed_count=len(confirmed),
        manual_count=sum(f["source"] == "manual" for f in confirmed),
    )
    pairs = []
    for i, entry in enumerate(confirmed, 1):
        candidates = entry["candidates"]
        rank = next(
            (j for j, x in enumerate(candidates, 1) if fixed(x) == entry["latex"]), None
        )
        pairs.append(
            dict(
                **base,
                formula=i,
                box=entry["box"],
                candidates=candidates,
                candidate_count=len(candidates),
                matched_rank=rank,
                model=entry["model"],
                source=entry["source"],
                student_latex=entry["latex"],
                needs_verification=True,
                eligible=False,
            )
        )
    return summary, pairs
