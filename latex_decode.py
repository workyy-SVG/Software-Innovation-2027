"""Conservative LaTeX comparison and reference-free beam ranking."""

from collections import Counter
from difflib import SequenceMatcher
from evaluate_formula import tokens

ALIASES = {
    r"\le": r"\leq",
    r"\ge": r"\geq",
    r"\ne": r"\neq",
    r"\to": r"\rightarrow",
    r"\gets": r"\leftarrow",
    r"\dfrac": r"\frac",
    r"\tfrac": r"\frac",
}


def canonical(text):
    seq = tokens(text)
    result = []
    for i, t in enumerate(seq):
        if (
            i
            and seq[i - 1] in ("^", "_")
            and len(t) == 1
            and t.isascii()
            and t.isalnum()
        ):
            result.extend(["{", t, "}"])
        else:
            result.append(ALIASES.get(t, t))
    return tuple(result)


def balanced(text):
    depth = 0
    for t in tokens(text):
        depth += (t == "{") - (t == "}")
        if depth < 0:
            return False
    return depth == 0


def rank(strings):
    # Preserve model order among equally well-formed alternatives.
    result = {}
    for text in sorted(strings, key=lambda t: not balanced(t)):
        if text.strip():
            result.setdefault(canonical(text), text.strip())
    return list(result.values())


def candidates(model, x, tokenizer, width=4):
    import torch

    with torch.inference_mode():
        prompt = torch.full((len(x), 1), 2, device=x.device)
        rows = model.eval().decoder.generate(
            input_ids=prompt,
            attention_mask=torch.ones_like(prompt),
            encoder_hidden_states=model.encode(x),
            num_beams=width,
            num_return_sequences=width,
            max_new_tokens=128,
            use_cache=True,
            eos_token_id=2,
            pad_token_id=0,
            do_sample=False,
            length_penalty=1.0,
        )
        groups = []
        for batch in rows[:, 1:].reshape(len(x), width, -1).tolist():
            groups.append(
                rank(
                    [tokenizer.decode(row[: row.index(2)]) for row in batch if 2 in row]
                )
            )
        return groups


def analyze(pairs):
    counts, changes = Counter(), Counter()
    for ref, pred in pairs:
        a, b = tokens(ref), tokens(pred)
        if a == b:
            counts["exact"] += 1
            continue
        edits = [
            (tuple(a[i:j]), tuple(b[k:end]))
            for op, i, j, k, end in SequenceMatcher(
                None, a, b, autojunk=False
            ).get_opcodes()
            if op != "equal"
        ]
        changes.update(edits)
        if len(edits) > 1:
            counts["multiple"] += 1
        elif len(edits[0][0]) == len(edits[0][1]) == 1:
            left, right = edits[0]
            counts["case" if left[0].lower() == right[0].lower() else "single"] += 1
        else:
            counts["one_span"] += 1
    return counts, changes.most_common(15)


def benchmark(model, data, tokenizer, predict, complex_formula):
    stats = Counter()
    for x, _, labels in data.batches(16):
        greedy = predict(model, x, tokenizer)
        beams = candidates(model, x, tokenizer)
        for ref, one, group in zip(labels, greedy, beams, strict=True):
            target = canonical(ref)
            stats["total"] += 1
            stats["covered"] += any(canonical(t) == target for t in group)
            stats["complex"] += complex_formula(ref)
            for name, text in (("greedy", one), ("beam", group[0] if group else "")):
                exact = tokens(ref) == tokens(text)
                stats[name + "_exact"] += exact
                stats[name + "_normalized"] += canonical(text) == target
                stats[name + "_complex_exact"] += exact and complex_formula(ref)
                stats[name + "_empty"] += not text
    print(dict(stats), flush=True)
