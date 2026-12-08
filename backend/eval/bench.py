"""AmberBench (start): score a requirement reader against hand-labelled answer keys.

For each labelled requirement we ask two questions (ExtractBench-style):
  value correct     same kind of value (dimension / scale / standard), same value, same operator
  citation correct  ...and the prediction cites the SAME PAGE and its quote covers the labelled words
Scores:
  score             labels with value AND citation correct / all labels      (gate: >= 90%)
  value_only        labels with the value correct (citation ignored)
  fabricated        predictions whose quote is NOT on the cited page          (gate: 0)
  extra             predictions that match no label (shown, not gated - a spec may hold more than we labelled)

Run it:  backend> .venv\\Scripts\\python -m eval.bench            (rules reader, on a throwaway database)
"""
import json
import re
from pathlib import Path

from app.citations import grounded, normalise
from app.extraction.units import UnitError, dimension, to_base

LABELS = Path(__file__).with_name("labels")


def load_labels() -> list[dict]:
    return [json.loads(p.read_text(encoding="utf-8")) for p in sorted(LABELS.glob("*.json"))]


def _kind(x: dict) -> tuple[str, float | str | None]:
    """(dimension, comparable value) for a label or a prediction."""
    if x["operator"] == "yes":
        return "standard", str(x["value"]).lower().replace(" ", "")
    if x.get("scale"):
        return f"scale:{x['scale']}", str(x["value"]).lower()
    unit = x.get("unit") or ""
    try:
        value = float(str(x["value"]).replace(",", ""))
    except ValueError:
        return "?", None
    if not unit:
        return "ratio", value
    try:
        return dimension(unit), to_base(value, unit)
    except UnitError:
        return "?", None


def _same_value(a, b) -> bool:
    if isinstance(a, float) and isinstance(b, float):
        return abs(a - b) <= 1e-6 * max(1.0, abs(a))
    return a == b


def _same_passage(label_quote: str, quote: str) -> bool:
    """The same words, give or take a clause number or a trailing ', minimum' (the quote is separately
    required to be really on the page - see `fabricated`)."""
    a, b = normalise(label_quote), normalise(quote)
    if a in b or b in a:
        return True
    ta, tb = set(re.findall(r"[a-z0-9]+", a)), set(re.findall(r"[a-z0-9]+", b))
    return len(ta & tb) >= 0.6 * len(ta)


def score(predictions: list[dict], labels: list[dict], text: str) -> dict:
    preds = [{**p, "_k": _kind(p)} for p in predictions]
    used: set[int] = set()
    rows, value_ok, both_ok = [], 0, 0
    for lab in labels:
        lk = _kind(lab)
        match = None
        for i, p in enumerate(preds):
            if i in used or p["_k"][0] != lk[0] or not _same_value(p["_k"][1], lk[1]):
                continue
            match = i
            if p["operator"] == lab["operator"]:
                break
        if match is None:
            rows.append({"label": lab["label"], "result": "missed"})
            continue
        p = preds[match]
        used.add(match)
        if p["operator"] != lab["operator"]:
            rows.append({"label": lab["label"], "result": f"wrong operator ({p['operator']} vs {lab['operator']})"})
            continue
        value_ok += 1
        cite = p["page"] == lab["page"] and _same_passage(lab["quote"], p["quote"])
        both_ok += cite
        rows.append({"label": lab["label"], "result": "correct" if cite else f"value ok, citation wrong (p.{p['page']})"})
    fabricated = [p for p in predictions if not grounded(text, p.get("page"), p.get("quote"))]
    n = len(labels)
    return {"labels": n, "score": both_ok / n if n else 0.0, "value_only": value_ok / n if n else 0.0,
            "fabricated": len(fabricated), "extra": len(predictions) - len(used), "rows": rows}


def run(db, read) -> dict:
    """Score `read(text) -> requirements` on every labelled document. Returns overall + per-document results."""
    from app.models import ProjectDocument

    per_doc, total, both, fabricated = {}, 0, 0.0, 0
    for key in load_labels():
        doc = db.get(ProjectDocument, key["document_id"])
        result = score(read(doc.content_text), key["requirements"], doc.content_text)
        per_doc[doc.filename] = result
        total += result["labels"]
        both += result["score"] * result["labels"]
        fabricated += result["fabricated"]
    return {"score": both / total if total else 0.0, "labels": total, "fabricated": fabricated, "documents": per_doc}


if __name__ == "__main__":  # pragma: no cover - manual run
    import os
    import sys
    import tempfile

    tmp = Path(tempfile.mkdtemp(prefix="amberbench-"))
    os.environ.update({"AMBER_DATA_DIR": str(tmp), "DATABASE_URL": f"sqlite:///{(tmp / 'bench.db').as_posix()}",
                       "DEMO_MODE": "true", "LLM_PROVIDER": "demo"})
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
    from app.database import SessionLocal
    from app.extraction.requirements import rules_requirements
    from app.reset_demo import main as reset

    reset()
    with SessionLocal() as session:
        out = run(session, rules_requirements)
    for name, res in out["documents"].items():
        print(f"{name}: {res['score']:.0%} correct (value only {res['value_only']:.0%}), "
              f"{res['fabricated']} fabricated, {res['extra']} extra")
        for row in res["rows"]:
            if row["result"] != "correct":
                print(f"    {row['label']}: {row['result']}")
    print(f"OVERALL: {out['score']:.1%} of {out['labels']} labelled requirements, {out['fabricated']} fabricated")
