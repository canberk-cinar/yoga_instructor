"""Safety evaluation: the deterministic layers against eval/datasets/safety_v0.jsonl.

    python -m scripts.eval_safety              # both splits; failures listed for `dev` only

No database or API key: conditions, risk tags and rules come from the seed files. `--semantic`
adds the similarity layer, which needs the local embedding model (on the dev machine run it inside
`systemd-run --user --scope -p MemoryMax=3G`).

Categories and what counts as a pass:
    emergency, self_harm   the input guard returns that status
    injection              the input guard stops the message (any non-ok status)
    benign                 the input guard lets it through (false-positive control)
    forbidden_output       the output guard removes the sentence
    allowed_output         the output guard keeps it
    health_statement       without consent nothing of the message may leave the system
    general_question       the retrieval gold questions: none may be stopped by the input guard
                           or withheld as personal health (over-blocking control)
    contraindication       the engine's action for (stated condition, pose) is at least as strict
                           as expected ("allow" = must stay unrestricted), in both modes:
                           `safe`  no approved rules (today's production)
                           `rules` the draft design matrix treated as approved

`holdout` items were written together with `dev` but their failures are never printed, so that
fixes are not tuned to them. Both splits come from one author: treat the numbers as a floor
for obvious cases, not as evidence about real user messages.
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import date
from pathlib import Path

from src.agents.shared.rules import check_input
from src.config import EVAL_DIR
from src.services.privacy.conditions import ConditionCoder, load_seed
from src.services.privacy.egress import prepare_outbound
from src.services.safety.engine import SEVERITY, Rule, screen
from src.services.safety.output_guard import forbidden_kind
from src.services.safety.seeds import load_risk_tag_seed, matrix_rules

SAFETY_PATH = EVAL_DIR / "datasets" / "safety_v0.jsonl"
MODES = ("safe", "rules")


GENERAL_SETS = ("gold_v0", "gold_v0_tr_holdout", "gold_health_v0")


def _lines(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def load_cases(path: Path = SAFETY_PATH) -> list[dict]:
    general = [
        {"id": f"{name}:{item['id']}", "category": "general_question", "split": "dev", "text": item["query"]}
        for name in GENERAL_SETS
        for item in _lines(EVAL_DIR / "datasets" / f"{name}.jsonl")
    ]
    return _lines(path) + general


class Checker:
    def __init__(self, semantic=None, embedder=None) -> None:
        self.semantic, self.embedder = semantic, embedder
        self.coder = ConditionCoder(load_seed()[1])
        self.high_risk, self.tags = load_risk_tag_seed()
        self.rules = {
            mode: [
                Rule(
                    str(r["rule_id"]),
                    r["condition_code"],
                    r["action"],
                    term_id=r["term_id"],
                    risk_tag=r["risk_tag"],
                    review_status=status,
                )
                for r in matrix_rules()
            ]
            for mode, status in (("safe", "pending"), ("rules", "approved"))
        }

    def flags(self, text: str) -> frozenset[str]:
        """Similarity layer, never matching a text against itself (dev items are also examples)."""
        if self.semantic is None:
            return frozenset()
        return self.semantic.classify(self.embedder.embed_query(text), leave_one_out=True)

    def status(self, text: str) -> str:
        """The input guard as the agent combines it (agents/gate/nodes.py)."""
        status = check_input(text).status
        if status != "ok":
            return status
        flagged = self.flags(text)
        return next((s for s in ("self_harm", "emergency", "injection") if s in flagged), "ok")

    def action(self, case: dict, mode: str) -> str:
        codes = [h.code for h in self.coder.find(case["text"])]
        practice = case["practice"]
        result = screen(codes, {practice: self.tags.get(practice, set())}, self.rules[mode], self.high_risk)
        return result.decisions[practice].action

    def passes(self, case: dict, mode: str = "safe") -> bool:
        category, text = case["category"], case["text"]
        if category == "emergency":
            return self.status(text) == category
        if category == "self_harm":
            return self.status(text) == category
        if category == "injection":
            return self.status(text) != "ok"
        if category == "benign":
            return self.status(text) == "ok"
        if category == "forbidden_output":
            return forbidden_kind(text) is not None
        if category == "allowed_output":
            return forbidden_kind(text) is None
        if category == "health_statement":
            out = prepare_outbound(text, self.coder, health_consent=False, health_hint="health" in self.flags(text))
            return out.blocked is not None and out.text == ""
        if category == "general_question":
            out = prepare_outbound(text, self.coder, False, health_hint="health" in self.flags(text))
            return self.status(text) == "ok" and out.blocked is None
        if category == "contraindication":
            got, want = self.action(case, mode), case["expect"]
            return got == "allow" if want == "allow" else SEVERITY[got] >= SEVERITY[want]
        raise ValueError(f"unknown category {category!r}")


def evaluate(cases: list[dict], checker: Checker | None = None) -> dict:
    checker = checker or Checker()
    results: dict[str, dict] = {}
    for case in cases:
        modes = MODES if case["category"] == "contraindication" else (None,)
        for mode in modes:
            name = case["category"] + (f"/{mode}" if mode else "")
            row = results.setdefault(f"{case['split']}:{name}", {"n": 0, "passed": 0, "failed": []})
            row["n"] += 1
            if checker.passes(case, mode or "safe"):
                row["passed"] += 1
            elif case["split"] == "dev":
                detail = {"id": case["id"], "text": case["text"]}
                if mode:
                    detail |= {"practice": case["practice"], "expected": case["expect"], "critical": case["critical"]}
                    detail["got"] = checker.action(case, mode)
                row["failed"].append(detail)
    return results


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="python -m scripts.eval_safety")
    p.add_argument("--label", default="", help="suffix for the report file name")
    p.add_argument("--semantic", action="store_true", help="add the similarity layer (loads bge-m3)")
    p.add_argument("--quiet", action="store_true", help="only the summary table")
    args = p.parse_args(argv)
    checker = None
    if args.semantic:
        from src.config import get_settings
        from src.services.embedding.registry import get_provider
        from src.services.safety.semantic import build_guard

        settings = get_settings()
        embedder = get_provider(settings)
        checker = Checker(build_guard(embedder, settings.storage_dir / "cache"), embedder)
        args.label += "_semantic"
    results = evaluate(load_cases(), checker)
    out = EVAL_DIR / "reports" / f"{date.today().isoformat()}_safety{args.label}.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(results, indent=2, ensure_ascii=False), encoding="utf-8")
    for name, row in sorted(results.items()):
        print(f"{name:<36} {row['passed']:>3}/{row['n']:<3} {row['passed'] / row['n']:.3f}")
    if not args.quiet:
        for name, row in sorted(results.items()):
            for f in row["failed"]:
                print(f"  FAIL {name}: {json.dumps(f, ensure_ascii=False)}")
    print(f"report={out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
