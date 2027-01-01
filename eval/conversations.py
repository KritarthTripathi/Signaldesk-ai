"""Persisted multi-turn regression suite; synthetic rules-mode development data."""
import argparse
import json
import tempfile
from pathlib import Path

from signaldesk.config import Settings
from signaldesk.domain import LeadEvent
from signaldesk.service import Service


def run(output=Path("eval/results")):
    cases = json.loads(Path(__file__).with_name("conversations.json").read_text())
    rows = []
    with tempfile.TemporaryDirectory() as tmp:
        svc = Service(Settings("sqlite:///" + tmp + "/conversations.sqlite", {
            "eval": {"operator": "synthetic-eval-operator", "intake": "synthetic-eval-intake"}
        }))
        svc.init()
        for case in cases:
            lid = None
            for index, turn in enumerate(case["turns"], 1):
                event = LeadEvent(
                    event_id=f'{case["id"]}-{index}',
                    email=None if case.get("phone") else case["id"] + "@example.test",
                    phone=case.get("phone"),
                    channel=turn.get("channel", "website"),
                    message=turn["message"],
                    consent=turn.get("consent", True),
                )
                svc.submit("eval", event)
                processed = svc.process_one("eval")
                state = svc.event("eval", event.channel, event.event_id)
                result = state["result"] or {}
                actual_id = result.get("lead_id")
                if index == 1:
                    lid = actual_id
                facts = svc.detail("eval", actual_id)["facts"] if actual_id else {}
                checks = {
                    "processed": processed and state["status"] == "done",
                    "route": result.get("route") == turn["route"],
                    "score": result.get("score") == turn["score"],
                    "context_mode": result.get("qualification", {}).get("mode") == turn["mode"],
                    "same_identity": bool(lid) and actual_id == lid,
                    "replay": svc.submit("eval", event)["replay"],
                }
                checks.update({f"fact.{key}": actual_id is not None and facts.get(key) == value
                               for key, value in turn.get("facts", {}).items()})
                rows.append({
                    "scenario": case["id"], "turn": index, "checks": checks,
                    "expected": {k: turn[k] for k in ("route", "score", "mode")},
                    "actual": {"route": result.get("route"), "score": result.get("score"),
                               "mode": result.get("qualification", {}).get("mode")},
                })
        audit = svc.audit("eval")["chain"]["valid"]
    checks = [passed for row in rows for passed in row["checks"].values()]
    report = {
        "mode": "rules", "scenarios": len(cases), "turns": len(rows),
        "turns_passed": sum(all(row["checks"].values()) for row in rows),
        "assertions": len(checks), "assertions_passed": sum(checks), "audit_ok": audit,
        "qualification": "Synthetic development regression; not a holdout or live-model benchmark.",
        "results": rows,
    }
    output.mkdir(parents=True, exist_ok=True)
    (output / "conversations.json").write_text(json.dumps(report, indent=2) + "\n")
    lines = [
        "# Conversation evaluation", "",
        f'{report["turns_passed"]}/{report["turns"]} turns passed across {report["scenarios"]} scenarios.',
        f'{report["assertions_passed"]}/{report["assertions"]} assertions passed. Audit valid: {audit}.', "",
        "| Scenario | Turn | Passed | Route | Score | Context |",
        "|---|---:|---|---|---:|---|",
    ]
    for row in rows:
        actual = row["actual"]
        lines.append(f'| {row["scenario"]} | {row["turn"]} | {all(row["checks"].values())} | '
                     f'{actual["route"]} | {actual["score"]} | {actual["mode"]} |')
    lines += ["", report["qualification"]]
    (output / "conversations.md").write_text("\n".join(lines) + "\n")
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, default=Path("eval/results"))
    report = run(parser.parse_args().output)
    print(json.dumps({k: v for k, v in report.items() if k != "results"}, indent=2))
    if report["assertions_passed"] != report["assertions"] or not report["audit_ok"]:
        raise SystemExit("Conversation regression failed: inspect saved report")
