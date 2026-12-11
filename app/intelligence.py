import re

CATEGORY_TESTS = {
    "Coding": "Write a Python function that returns the second-largest unique integer in a list. Include a short explanation and two edge cases.",
    "Web Development": "Design a small responsive product page. Give semantic HTML structure, CSS layout choices, accessibility considerations, and a concise component outline.",
    "Research": "Explain how to compare two cloud database options. Provide a structured evaluation framework, identify evidence that should be collected, and distinguish facts from assumptions.",
    "Cybersecurity": "Give a defensive security checklist for a small web application. Cover authentication, authorization, input validation, secrets, logging, and dependency updates.",
    "Data Science": "Describe a reliable workflow for cleaning a CSV dataset, exploring missing values, selecting useful summary statistics, and validating a simple prediction model.",
    "Writing": "Write a concise, professional project update email with a subject, progress, one blocker, and next steps.",
    "Reasoning": "A project has three independent workstreams and a fixed deadline. Explain how you would prioritize dependencies, risks, and milestones, with a clear step-by-step plan.",
}

CATEGORY_RULES = {
    "Coding": ["code", "python", "javascript", "bug", "function", "program", "api", "debug"],
    "Web Development": ["website", "web app", "frontend", "backend", "react", "html", "css", "dashboard"],
    "Research": ["research", "compare", "sources", "latest", "investigate", "summarize"],
    "Cybersecurity": ["security", "vulnerability", "secure", "threat", "defensive", "audit"],
    "Data Science": ["data", "dataset", "sql", "statistics", "analysis", "chart", "machine learning"],
    "Writing": ["write", "email", "article", "essay", "rewrite", "content", "story"],
    "Reasoning": ["plan", "strategy", "solve", "logic", "explain", "architecture", "design"],
}

def classify(prompt: str) -> str:
    text = prompt.lower()
    scores = {cat: sum(1 for term in terms if term in text) for cat, terms in CATEGORY_RULES.items()}
    best = max(scores, key=scores.get)
    return best if scores[best] else "Reasoning"

def categories_for_model(model_id: str) -> list[str]:
    """Metadata hints only. They are not treated as verified capabilities."""
    name = model_id.lower()
    categories = ["Reasoning", "Writing"]
    if any(x in name for x in ["coder", "code", "dev"]): categories += ["Coding", "Web Development"]
    if any(x in name for x in ["vision", "llava"]): categories += ["Data Science"]
    return list(dict.fromkeys(categories))

def screening_score(response: str, elapsed_seconds: float, category: str) -> float:
    """Transparent heuristic screening score, not a substitute for expert evaluation."""
    text = response.strip()
    if not text: return 0.0
    score = 25.0
    words = len(re.findall(r"\w+", text))
    score += min(words / 5, 25)
    if len(text) > 80: score += 10
    if any(mark in text for mark in ["\n- ", "\n1.", "```", "**"]): score += 10
    if category == "Coding" and any(x in text.lower() for x in ["def ", "function", "return"]): score += 15
    if category == "Writing" and any(x in text.lower() for x in ["subject:", "dear ", "regards"]): score += 15
    if category in ("Research", "Reasoning") and any(x in text.lower() for x in ["however", "assumption", "trade-off", "evidence"]): score += 10
    if elapsed_seconds < 8: score += 5
    elif elapsed_seconds > 45: score -= 5
    return round(max(0, min(100, score)), 1)

# Stable agent taxonomy used by the automatic capability map and later agent factory.
AGENT_SPECIALTIES = {
    "Coding": {"agent": "Software Engineer", "focus": "Algorithms, implementation, debugging, code review", "instructions": "Implement maintainable code, explain trade-offs, and include focused tests."},
    "Web Development": {"agent": "Web Developer", "focus": "Frontend, backend APIs, UI architecture and accessibility", "instructions": "Design accessible responsive interfaces and reliable web application components."},
    "Research": {"agent": "Research Analyst", "focus": "Web research, source comparison, evidence and synthesis", "instructions": "Separate sourced facts from assumptions and identify evidence gaps."},
    "Cybersecurity": {"agent": "Defensive Security Analyst", "focus": "Secure design, threat modeling and defensive validation", "instructions": "Focus on authorized defensive analysis, mitigations and safe verification."},
    "Data Science": {"agent": "Data Analyst", "focus": "Data cleaning, SQL, statistics, visualization and ML workflows", "instructions": "Validate data quality, avoid leakage, and explain methods and limitations."},
    "Writing": {"agent": "Writer and Editor", "focus": "Clear writing, editing, documentation and communication", "instructions": "Match the requested audience and format; prioritize clarity and accuracy."},
    "Reasoning": {"agent": "Reasoning Strategist", "focus": "Planning, decomposition, logic and complex problem solving", "instructions": "Make assumptions explicit, reason step by step, and verify conclusions."},
}


def capability_profile(model_id: str, metadata_categories: list[str] | None,
                        heuristic_scores: dict[str, float] | None = None,
                        benchmark_scores: dict[str, float] | None = None,
                        benchmark_samples: dict[str, int] | None = None) -> dict:
    """Build an explainable specialty profile; metadata alone is never called verified."""
    heuristic_scores = heuristic_scores or {}
    benchmark_scores = benchmark_scores or {}
    benchmark_samples = benchmark_samples or {}
    metadata_categories = metadata_categories if isinstance(metadata_categories, list) else []
    categories = []
    for category, role in AGENT_SPECIALTIES.items():
        has_benchmark = category in benchmark_scores
        has_heuristic = category in heuristic_scores
        if has_benchmark:
            score = float(benchmark_scores[category])
            if has_heuristic:
                score = score * 0.8 + float(heuristic_scores[category]) * 0.2
            samples = max(1, int(benchmark_samples.get(category, 1)))
            evidence = "benchmark-rubric" if not has_heuristic else "benchmark-rubric+screening"
            confidence = min(0.95, 0.55 + 0.1 * min(samples, 4))
        elif has_heuristic:
            score = float(heuristic_scores[category])
            samples = 1
            evidence = "heuristic-screen"
            confidence = 0.4
        elif category in metadata_categories:
            score = 25.0
            samples = 0
            evidence = "model-metadata-estimate"
            confidence = 0.1
        else:
            continue
        categories.append({"category": category, "agent_name": role["agent"],
            "focus": role["focus"], "agent_instructions": role["instructions"],
            "score": round(max(0.0, min(100.0, score)), 1),
            "confidence": round(confidence, 2), "evidence": evidence,
            "samples": samples})
    categories.sort(key=lambda item: (item["score"] * item["confidence"], item["score"]), reverse=True)
    verified = [x for x in categories if x["evidence"].startswith("benchmark")]
    return {"model_id": model_id, "specialties": categories,
            "best_fit": categories[0]["category"] if categories else None,
            "benchmark_verified": bool(verified),
            "profile_status": "benchmark-screened" if verified else ("screened" if categories and any(x["evidence"] == "heuristic-screen" for x in categories) else "metadata-estimate" if categories else "unclassified")}
