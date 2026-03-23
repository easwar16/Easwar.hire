"""Outreach writer — generates personalised LinkedIn DMs and cold emails using templates."""

import logging
import re
from collections import Counter

logger = logging.getLogger(__name__)

_CANDIDATE = {
    "name": "Easwar",
    "full_name": "H. Easwar",
    "phone": "9789027597",
    "email": "easwarharikaran1610@gmail.com",
    "linkedin": "linkedin.com/in/easwarharikaran",
    "years_exp": "3",
    "skills": [
        "React Native", "React.js", "Next.js", "JavaScript", "TypeScript",
        "Node.js", "Express.js", "SQL", "PostgreSQL", "MongoDB",
        "HTML5", "CSS3", "Tailwind CSS", "Figma", "Git",
        "REST APIs", "GraphQL", "UI/UX Design",
    ],
    "highlight": (
        "shipped a production React Native app and a Next.js SaaS platform, "
        "cutting load times by 40% and handling real user traffic"
    ),
}

_STOP_WORDS = frozenset({
    "a", "an", "the", "and", "or", "but", "in", "on", "at", "to", "for",
    "of", "with", "by", "from", "is", "are", "was", "were", "be", "been",
    "have", "has", "had", "do", "does", "did", "will", "would", "could",
    "should", "may", "might", "this", "that", "we", "you", "they", "it",
    "our", "your", "their", "its", "not", "no", "just", "also", "than",
    "work", "experience", "years", "team", "strong", "good", "excellent",
    "candidate", "looking", "seeking", "position", "role", "job", "required",
    "preferred", "related", "relevant", "multiple", "new", "own", "use",
    "help", "make", "get", "including", "provide", "support", "build",
    "develop", "design", "implement", "create", "ensure", "manage", "lead",
})

_KNOWN_TECH = frozenset({
    "react native", "react.js", "reactjs", "next.js", "nextjs",
    "node.js", "nodejs", "express.js", "expressjs",
    "javascript", "typescript", "python", "java", "kotlin", "swift",
    "sql", "postgresql", "mysql", "mongodb", "redis", "firebase",
    "html", "css", "tailwind", "sass",
    "graphql", "rest", "websocket", "docker", "kubernetes",
    "aws", "gcp", "azure", "vercel", "git", "github", "figma",
    "agile", "scrum", "ios", "android", "flutter", "expo",
    "vue", "angular", "svelte", "redux", "zustand",
})


def _extract_keywords(description: str) -> list:
    low = description.lower()
    found = []

    for kw in sorted(_KNOWN_TECH, key=len, reverse=True):
        if " " in kw and kw in low:
            found.append(kw)
    for kw in _KNOWN_TECH:
        if " " not in kw and re.search(r"\b" + re.escape(kw) + r"\b", low):
            found.append(kw)

    for word in re.findall(r"\b[A-Z][a-z]{2,}\b", description):
        if word.lower() not in _STOP_WORDS and word.lower() not in found:
            found.append(word)

    words = re.findall(r"\b[a-zA-Z]{3,}\b", description)
    freq = Counter(w.lower() for w in words if w.lower() not in _STOP_WORDS)
    for word, _ in freq.most_common(20):
        if word not in [f.lower() for f in found]:
            found.append(word)
            if len(found) >= 20:
                break

    return list(dict.fromkeys(found))[:20]


def _write_with_gemini(job: dict, contact: dict) -> dict:
    """Generate outreach copy using Gemini Flash. Returns empty dict on failure."""
    from llm import generate_json

    company = job.get("company", "the company")
    title = job.get("title", "the role")
    description = job.get("description", "")
    contact_name = contact.get("name", "Unknown")
    c = _CANDIDATE

    prompt = (
        f"Write outreach messages for {c['full_name']}, a Software Developer with "
        f"{c['years_exp']}+ years in {', '.join(c['skills'][:5])}.\n\n"
        f"TARGET: {title} at {company}\n"
        f"CONTACT: {contact_name}\n"
        f"JOB DESCRIPTION:\n{description}\n\n"
        "Write:\n"
        "1. LINKEDIN DM — max 300 chars, 5 lines. Reference something specific about "
        "the company. Mention one concrete thing Easwar built. Soft ask + question. "
        "No dear sir/madam, no buzzwords, human-to-human tone.\n\n"
        "2. COLD EMAIL — max 6 lines. Specific subject line. Hook about the company. "
        "What Easwar built with a metric. Ask for 15-min call. "
        f"Sign off: {c['full_name']} | {c['phone']}\n\n"
        "Return valid JSON with exactly three keys: "
        "linkedin_dm, email_subject, email_body.\n"
        "Return ONLY the JSON object."
    )

    result = generate_json(prompt)
    if result.get("linkedin_dm") and result.get("email_subject") and result.get("email_body"):
        return result

    logger.warning("Gemini returned incomplete outreach result")
    return {}


def _write_with_template(job: dict, contact: dict) -> dict:
    """Generate outreach copy using keyword-matched templates (fallback)."""
    company = job.get("company", "the company")
    title = job.get("title", "the role")
    description = job.get("description", "")

    contact_name = contact.get("name", "") or ""
    first_name = contact_name.split()[0] if contact_name and contact_name.lower() != "unknown" else "there"

    c = _CANDIDATE
    keywords = _extract_keywords(description)
    kw_lower = {k.lower() for k in keywords}

    matching = [s for s in c["skills"] if s.lower() in kw_lower
                or any(s.lower() in k for k in kw_lower)][:3]
    tech_str = ", ".join(matching) if matching else "React Native and full-stack JavaScript"
    tech_short = matching[0] if matching else "React Native"

    linkedin_dm = (
        f"Hey {first_name}, I came across the {title} opening at {company} — "
        f"the stack looks like a strong fit.\n"
        f"I've spent {c['years_exp']}+ years building with {tech_str}, "
        f"shipping real products from scratch.\n"
        f"Would love to learn more about the team and what you're working on.\n"
        f"What does a typical sprint look like for this role?"
    )

    email_subject = f"{title} at {company} — {tech_short} dev, {c['years_exp']} yrs"

    email_body = (
        f"Hi {first_name},\n\n"
        f"I've been following {company}'s work and the {title} role caught my eye.\n\n"
        f"I'm a Software Developer with {c['years_exp']}+ years building with {tech_str}. "
        f"I recently {c['highlight']}.\n\n"
        f"Would love a 15-minute call to explore if I'd be a good fit.\n\n"
        f"Resume attached. LinkedIn: {c['linkedin']}\n\n"
        f"{c['full_name']} | {c['phone']}"
    )

    return {
        "linkedin_dm": linkedin_dm,
        "email_subject": email_subject,
        "email_body": email_body,
    }


def write_outreach(job: dict, contact: dict) -> dict:
    """Generate personalised LinkedIn DM and cold email.

    Tries Gemini Flash first, falls back to templates if unavailable.
    """
    result = _write_with_gemini(job, contact)
    if result:
        return result

    logger.info("Gemini unavailable — using template fallback for outreach")
    return _write_with_template(job, contact)


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(levelname)s: %(message)s")

    sample_job = {
        "job_id": "test_001",
        "company": "Acme Corp",
        "title": "Senior Frontend Engineer",
        "description": (
            "Looking for a Senior Frontend Engineer with React, Next.js, TypeScript. "
            "3+ years experience building responsive web apps."
        ),
    }
    sample_contact = {"name": "Jane Smith", "linkedin_url": "https://linkedin.com/in/janesmith"}

    result = write_outreach(sample_job, sample_contact)
    print("LinkedIn DM:\n", result["linkedin_dm"])
    print("\nEmail Subject:", result["email_subject"])
    print("\nEmail Body:\n", result["email_body"])
