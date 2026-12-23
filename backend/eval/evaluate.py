"""Evaluation script measuring retrieval recall, citation accuracy, and hallucination rate.

Usage:
  Offline deterministic benchmark (no DB/API needed):
      python eval/evaluate.py --offline

  Live benchmark against running API (requires seeded contracts + LLM key):
      python eval/evaluate.py --base-url http://localhost:8000 --email demo@legalease.ai --password DemoPass123!
"""

from __future__ import annotations

import argparse
import asyncio
import json
import re
from pathlib import Path
from typing import Any

EVAL_DIR = Path(__file__).parent
CONTRACTS_DIR = EVAL_DIR / "contracts"
BENCHMARK_PATH = EVAL_DIR / "qa_benchmark.json"


def _tokenize(text: str) -> set[str]:
    return set(re.findall(r"[a-z0-9]+", text.lower()))


def run_offline_eval(top_k: int = 3) -> dict[str, Any]:
    """Benchmark clause segmentation + lexical retrieval recall@K offline."""
    import sys

    backend_root = EVAL_DIR.parent
    if str(backend_root) not in sys.path:
        sys.path.insert(0, str(backend_root))

    from app.services.clauses.segmenter import segment_pages_into_clauses

    benchmark = json.loads(BENCHMARK_PATH.read_text(encoding="utf-8"))
    clauses_by_contract: dict[str, list[dict[str, Any]]] = {}

    for path in sorted(CONTRACTS_DIR.glob("*.txt")):
        raw = path.read_text(encoding="utf-8")
        segmented = segment_pages_into_clauses(
            [{"page_number": 1, "text": raw, "spans_json": []}]
        )
        clauses_by_contract[path.name] = [
            {
                "clause_number": s.clause_number,
                "heading": s.heading,
                "content": s.original_text,
            }
            for s in segmented
        ]

    answerable = [q for q in benchmark if q["answerable"]]
    hits = 0
    for item in answerable:
        clauses = clauses_by_contract[item["contract"]]
        q_tokens = _tokenize(item["question"])
        ranked = sorted(
            clauses,
            key=lambda c: len(q_tokens & _tokenize(c["content"])),
            reverse=True,
        )[:top_k]
        if any(str(c["clause_number"]) == str(item["expected_clause_number"]) for c in ranked):
            hits += 1

    recall = hits / max(len(answerable), 1)
    summary = {
        "mode": "offline",
        "contracts_evaluated": len(clauses_by_contract),
        "answerable_questions": len(answerable),
        f"recall_at_{top_k}": round(recall, 4),
    }
    print(json.dumps(summary, indent=2))
    return summary


async def run_live_eval(base_url: str, email: str, password: str) -> dict[str, Any]:
    """Benchmark live API for citation verbatim accuracy, refusal rate, and hallucination rate."""
    import httpx

    benchmark = json.loads(BENCHMARK_PATH.read_text(encoding="utf-8"))

    async with httpx.AsyncClient(base_url=base_url, timeout=90.0) as client:
        login = await client.post(
            "/api/v1/auth/login",
            json={"email": email, "password": password},
        )
        login.raise_for_status()
        headers = {"Authorization": f"Bearer {login.json()['access_token']}"}

        docs_resp = await client.get("/api/v1/documents", headers=headers)
        docs_resp.raise_for_status()
        doc_by_name = {d["filename"]: d["id"] for d in docs_resp.json()}

        ans_total = 0
        ans_with_verified_citation = 0
        ans_keyword_hit = 0
        unans_total = 0
        unans_correct_refusal = 0
        total_verified = 0
        total_dropped = 0

        for item in benchmark:
            doc_id = doc_by_name.get(item["contract"])
            if not doc_id:
                print(f"SKIP {item['id']}: contract '{item['contract']}' not found in account.")
                continue

            resp = await client.post(
                "/api/v1/chat/ask",
                headers=headers,
                json={"question": item["question"], "document_ids": [doc_id]},
            )
            resp.raise_for_status()
            data = resp.json()
            msg = data["assistant_message"]
            ver = data["verification"]
            total_verified += ver["verified_claim_count"]
            total_dropped += ver["dropped_claim_count"]

            if item["answerable"]:
                ans_total += 1
                if not msg["not_found"] and len(msg["citations_json"]) > 0:
                    ans_with_verified_citation += 1
                content_low = msg["content"].lower()
                if any(kw.lower() in content_low for kw in item["expected_keywords"]):
                    ans_keyword_hit += 1
            else:
                unans_total += 1
                if msg["not_found"]:
                    unans_correct_refusal += 1

        total_claims = total_verified + total_dropped
        summary = {
            "mode": "live",
            "answerable_evaluated": ans_total,
            "citation_accuracy": round(ans_with_verified_citation / max(ans_total, 1), 4),
            "answer_keyword_recall": round(ans_keyword_hit / max(ans_total, 1), 4),
            "unanswerable_evaluated": unans_total,
            "refusal_accuracy": round(unans_correct_refusal / max(unans_total, 1), 4),
            "dropped_hallucination_rate": round(total_dropped / max(total_claims, 1), 4),
        }
        print(json.dumps(summary, indent=2))
        return summary


def main() -> None:
    parser = argparse.ArgumentParser(description="Evaluate LegalEaseAI retrieval & QA grounding.")
    parser.add_argument("--offline", action="store_true", help="Run offline retrieval recall eval.")
    parser.add_argument("--top-k", type=int, default=3)
    parser.add_argument("--base-url", default="http://localhost:8000")
    parser.add_argument("--email", default="demo@legalease.ai")
    parser.add_argument("--password", default="DemoPass123!")
    args = parser.parse_args()

    if args.offline:
        run_offline_eval(top_k=args.top_k)
    else:
        asyncio.run(run_live_eval(args.base_url, args.email, args.password))


if __name__ == "__main__":
    main()
