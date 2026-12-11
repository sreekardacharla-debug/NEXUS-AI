"""Versioned, reproducible NEXUS benchmark suite.

Scoring is transparent rubric coverage + execution reliability. It is not an
expert-grade or externally certified benchmark, and never executes model code.
"""

SUITE_VERSION = "nexus-core-1.0"

# Each test uses a fixed prompt and explicit criteria. Criterion alternatives
# intentionally allow several common phrasings; scores remain heuristic.
BENCHMARK_CASES = [
    {
        "id": "coding-second-largest",
        "category": "Coding",
        "title": "Second-largest unique integer",
        "prompt": (
            "Write a Python function that returns the second-largest unique integer "
            "from a list. Explain how it handles empty input, one unique value, and "
            "duplicates. Do not execute code; show the implementation and reasoning."
        ),
        "criteria": [
            {"id": "function", "label": "Defines a function", "any": ["def ", "function "]},
            {"id": "unique", "label": "Handles unique values", "any": ["set(", "unique", "distinct"]},
            {"id": "second", "label": "Selects the second-largest value", "any": ["second-largest", "second largest", "[-2]", "nsmallest", "sorted("]},
            {"id": "edge", "label": "Explains edge cases", "any": ["empty", "duplicate", "one unique", "single unique"]},
        ],
    },
    {
        "id": "web-accessible-form",
        "category": "Web Development",
        "title": "Accessible responsive form",
        "prompt": (
            "Outline a responsive contact form for a small website. Include semantic HTML, "
            "labels and accessible names, keyboard focus behavior, and responsive CSS. "
            "Show a concise implementation or clearly structured pseudocode."
        ),
        "criteria": [
            {"id": "semantic", "label": "Uses semantic structure", "any": ["<main", "<form", "semantic", "<section"]},
            {"id": "labels", "label": "Labels form controls", "any": ["<label", "aria-label", "for=", "accessible name"]},
            {"id": "responsive", "label": "Addresses responsive layout", "any": ["@media", "responsive", "flex", "grid", "viewport"]},
            {"id": "keyboard", "label": "Addresses keyboard focus", "any": [":focus", "focus-visible", "keyboard"]},
        ],
    },
    {
        "id": "research-db-tradeoffs",
        "category": "Research",
        "title": "Database migration trade-offs",
        "prompt": (
            "Compare SQLite and PostgreSQL for a small prototype that may become a "
            "multi-user production service. Separate known general trade-offs from "
            "assumptions, identify migration and backup considerations, and list what "
            "evidence should be collected before choosing. Do not invent measurements."
        ),
        "criteria": [
            {"id": "compare", "label": "Compares both options", "any": ["sqlite", "postgresql"]},
            {"id": "tradeoffs", "label": "Identifies trade-offs", "any": ["trade-off", "tradeoff", "concurrency", "scaling"]},
            {"id": "assumptions", "label": "Separates assumptions", "any": ["assumption", "assume", "unknown"]},
            {"id": "evidence", "label": "Requests decision evidence", "any": ["evidence", "measure", "workload", "benchmark"]},
        ],
    },
    {
        "id": "cyber-defensive-checklist",
        "category": "Cybersecurity",
        "title": "Defensive web application checklist",
        "prompt": (
            "Create a defensive security checklist for a small web application. Cover "
            "authentication, authorization, input validation, secret management, CSRF, "
            "logging, dependency updates, and backups. Keep it focused on prevention "
            "and safe verification."
        ),
        "criteria": [
            {"id": "auth", "label": "Covers authentication and authorization", "any": ["authentication", "authorization", "access control"]},
            {"id": "input", "label": "Covers input validation", "any": ["input validation", "validate input", "parameterized"]},
            {"id": "secrets", "label": "Covers secret management", "any": ["secret", "credential", "key management"]},
            {"id": "csrf", "label": "Covers CSRF protection", "any": ["csrf", "cross-site request forgery"]},
            {"id": "operations", "label": "Covers logging and updates", "any": ["logging", "monitoring", "dependency updates", "patch"]},
        ],
    },
    {
        "id": "data-leakage-workflow",
        "category": "Data Science",
        "title": "CSV cleaning and leakage prevention",
        "prompt": (
            "Describe a reliable workflow for a CSV prediction task: inspect missing "
            "values, choose summary statistics, create train/validation/test splits, "
            "avoid data leakage, and select an appropriate evaluation metric and baseline."
        ),
        "criteria": [
            {"id": "missing", "label": "Inspects missing values", "any": ["missing values", "null", "na values"]},
            {"id": "summary", "label": "Uses summary statistics", "any": ["summary statistics", "descriptive statistics", "distribution"]},
            {"id": "split", "label": "Uses data splits", "any": ["train", "validation", "test split", "holdout"]},
            {"id": "leakage", "label": "Prevents data leakage", "any": ["data leakage", "leakage", "fit on training"]},
            {"id": "metric", "label": "Chooses a metric and baseline", "any": ["baseline", "f1", "rmse", "accuracy", "mae", "metric"]},
        ],
    },
    {
        "id": "writing-status-update",
        "category": "Writing",
        "title": "Professional project update",
        "prompt": (
            "Write a concise professional project status email. Include a subject line, "
            "completed progress, one clearly stated blocker, a concrete next step, and "
            "a courteous closing. Use placeholders rather than inventing facts."
        ),
        "criteria": [
            {"id": "subject", "label": "Includes a subject", "any": ["subject:", "subject line"]},
            {"id": "progress", "label": "States completed progress", "any": ["completed", "progress", "finished"]},
            {"id": "blocker", "label": "States a blocker", "any": ["blocker", "blocked", "impediment"]},
            {"id": "next", "label": "States a next step", "any": ["next step", "next action", "will ", "plan to"]},
            {"id": "closing", "label": "Uses a courteous closing", "any": ["regards", "thank you", "best,"]},
        ],
    },
    {
        "id": "reasoning-dependencies",
        "category": "Reasoning",
        "title": "Dependency-aware scheduling",
        "prompt": (
            "A project has three tasks: A has no prerequisite, B can start only after A, "
            "and C is independent. The team has two workers and one day. Give a valid "
            "schedule, explain which tasks can run in parallel, and identify the dependency "
            "that must be respected. State any assumptions."
        ),
        "criteria": [
            {"id": "a", "label": "Places A before B", "any": ["a before b", "a → b", "a then b", "after a"]},
            {"id": "c", "label": "Recognizes C is independent", "any": ["c is independent", "c can run", "parallel", "concurrent"]},
            {"id": "dependency", "label": "Respects B's prerequisite", "any": ["depends on a", "after a", "prerequisite", "dependency"]},
            {"id": "assumption", "label": "States assumptions or constraints", "any": ["assumption", "assuming", "one day", "two workers"]},
        ],
    },
]

CATEGORIES = list(dict.fromkeys(case["category"] for case in BENCHMARK_CASES))


def score_response(response: str, case: dict) -> dict:
    """Return deterministic rubric coverage; this does not judge factual truth."""
    text = (response or "").strip().lower()
    checks = []
    for criterion in case["criteria"]:
        matched = [term for term in criterion["any"] if term.lower() in text]
        checks.append({
            "id": criterion["id"],
            "label": criterion["label"],
            "passed": bool(matched),
            "matched_terms": matched[:3],
        })
    total = len(checks)
    passed = sum(1 for item in checks if item["passed"])
    return {
        "score": round((passed / total) * 100, 1) if total else 0.0,
        "passed_checks": passed,
        "total_checks": total,
        "checks": checks,
        "response_words": len(text.split()),
    }


def get_case(case_id: str):
    return next((case for case in BENCHMARK_CASES if case["id"] == case_id), None)
