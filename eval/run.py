"""Evaluate real persisted workflows, not provider mocks.
Synthetic development scenarios: not a blinded holdout or conversion benchmark.
"""
import argparse
import json
import statistics
import tempfile
import time
from collections import Counter
from dataclasses import replace
from pathlib import Path
from signaldesk.config import Settings
from signaldesk.domain import LeadEvent
from signaldesk.service import Service

def run(mode="rules",output=Path("eval/results")):
    cases=json.loads(Path(__file__).with_name("cases.json").read_text())
    if mode=="llm":
        import os
        # Explicit trusted endpoint/model; no credentials required by local Ollama.
        base=Settings("sqlite:///unused",{"eval":{"operator":"synthetic-eval-operator","intake":"synthetic-eval-intake"}},
            mode="llm",llm_url=os.environ["SIGNALDESK_LLM_URL"],llm_model=os.environ["SIGNALDESK_LLM_MODEL"],llm_key=os.getenv("SIGNALDESK_LLM_KEY",""),
            llm_schema_mode=os.getenv("SIGNALDESK_LLM_SCHEMA_MODE","json_object"),
            llm_timeout=float(os.getenv("SIGNALDESK_LLM_TIMEOUT","12")),
            llm_max_tokens=int(os.getenv("SIGNALDESK_LLM_MAX_TOKENS","320")))
    else:
        base=Settings("sqlite:///unused",{"eval":{"operator":"synthetic-eval-operator","intake":"synthetic-eval-intake"}})
    results=[];latencies=[]
    with tempfile.TemporaryDirectory() as tmp:
        svc=Service(replace(base,db="sqlite:///"+tmp+"/eval.sqlite"));svc.init()
        for case in cases:
            e=LeadEvent(event_id=case["id"],channel="website",email=case["id"]+"@example.test",message=case["message"],consent=case.get("consent",True))
            start=time.perf_counter()
            svc.submit("eval",e);svc.process_one("eval")
            state=svc.event("eval",e.channel,e.event_id)
            latency=(time.perf_counter()-start)*1000;latencies.append(latency)
            result=state["result"] or {}
            results.append({"id":case["id"],"expected":case["expected"],"actual":result.get("route",state["status"]),
                            "latency_ms":round(latency,3),"provider":result.get("extraction",{})})
        replay=svc.submit("eval",e)["replay"]
        audit=svc.audit("eval")["chain"]["valid"]
    labels=sorted({r["expected"] for r in results}|{r["actual"] for r in results})
    matrix={a:{b:0 for b in labels} for a in labels}
    for r in results:matrix[r["expected"]][r["actual"]]+=1
    per={}
    for label in labels:
        tp=matrix[label][label];actual=sum(matrix[label].values());predicted=sum(matrix[k][label] for k in labels)
        per[label]={"precision":round(tp/predicted,4) if predicted else None,"recall":round(tp/actual,4) if actual else None,"support":actual}
    matches=sum(r["expected"]==r["actual"] for r in results)
    status=Counter(r["provider"].get("status","none") for r in results)
    live=Counter(r["provider"].get("status","none") for r in results if r["provider"].get("mode")=="llm")
    report={"mode":mode,"cases":len(cases),"correct":matches,"accuracy":matches/len(cases),
            "provider_status":dict(status),"live_provider_status":dict(live),
            "mean_ms":round(statistics.mean(latencies),3),"p95_ms":round(sorted(latencies)[max(0,(95*len(latencies)+99)//100-1)],3),
            "replay_ok":replay,"audit_ok":audit,"confusion":matrix,"per_class":per,"results":results,
            "qualification":"Synthetic development suite; not a holdout, model benchmark, or conversion claim."}
    output.mkdir(parents=True,exist_ok=True)
    (output/"metrics.json").write_text(json.dumps(report,indent=2)+"\n")
    lines=["# Evaluation report","",f"Mode: **{mode}** · {matches}/{len(cases)} exact route matches ({report['accuracy']:.1%}).","",
           f"Mean / p95 local end-to-end processing: {report['mean_ms']} / {report['p95_ms']} ms.",
           f"Provider outcomes: {dict(status)}. Live provider calls: {dict(live)}.",
           f"Replay check: {replay}. Audit-chain check: {audit}.","",
           "| Route | Precision | Recall | Support |","|---|---:|---:|---:|"]
    for label,v in per.items():
        fmt=lambda x:"N/A" if x is None else f"{x:.1%}"
        lines.append(f"| {label} | {fmt(v['precision'])} | {fmt(v['recall'])} | {v['support']} |")
    lines+=["","## Mismatches",""]
    lines += [f"- {r['id']}: expected {r['expected']}, got {r['actual']}." for r in results if r["expected"]!=r["actual"]] or ["None on this suite."]
    lines+=["","## Limits","",report["qualification"],"Rules mode makes no LLM calls. In LLM mode provider failure is reported separately; fallback is not model success. Timing is one local run and not a throughput claim."]
    (output/"report.md").write_text("\n".join(lines)+"\n")
    return report

if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--mode",choices=["rules","llm"],default="rules");p.add_argument("--output",type=Path,default=Path("eval/results"))
    p.add_argument("--strict",action="store_true",help="Fail on route, replay or audit regression")
    a=p.parse_args();r=run(a.mode,a.output);print(json.dumps({k:r[k] for k in ("mode","cases","correct","accuracy","provider_status","mean_ms","p95_ms","audit_ok","replay_ok")},indent=2))
    if a.mode=="llm" and (not r["live_provider_status"].get("ok") or r["live_provider_status"].get("failed") or not r["replay_ok"] or not r["audit_ok"] or r["provider_status"].get("none")): raise SystemExit("Live evaluation incomplete: inspect saved report")

    if a.strict and (r["correct"] != r["cases"] or not r["replay_ok"] or not r["audit_ok"]): raise SystemExit("Evaluation regression: inspect saved report")
