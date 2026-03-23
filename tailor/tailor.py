"""Resume tailor module — keyword-based resume tailoring, no external API required."""

import logging
import os
import re
from collections import Counter
from pathlib import Path

import pdfplumber
import yaml

# WeasyPrint needs Homebrew libs on macOS
os.environ.setdefault("DYLD_FALLBACK_LIBRARY_PATH", "/opt/homebrew/lib")
from weasyprint import HTML

logger = logging.getLogger(__name__)

DEFAULT_RESUME_PATH = "~/Downloads/Easwar_s_CV All.pdf"
PROJECT_ROOT = Path(__file__).resolve().parent.parent
CONFIG_PATH = PROJECT_ROOT / "config.yaml"

CSS_STYLE = """
@import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;600;700&display=swap');

@page {
    size: Letter;
    margin: 1.8cm 2.2cm;
}

* {
    margin: 0;
    padding: 0;
    box-sizing: border-box;
}

body {
    font-family: 'Inter', 'Helvetica Neue', Arial, sans-serif;
    font-size: 10pt;
    line-height: 1.4;
    color: #000000;
    background: #ffffff;
}

h1 {
    font-size: 16pt;
    font-weight: 700;
    margin-bottom: 2pt;
}

h2 {
    font-size: 11pt;
    font-weight: 700;
    text-transform: uppercase;
    letter-spacing: 0.5pt;
    border-bottom: 1.5px solid #000000;
    padding-bottom: 2pt;
    margin-top: 10pt;
    margin-bottom: 4pt;
}

h3 {
    font-size: 10pt;
    font-weight: 600;
    margin-top: 6pt;
    margin-bottom: 1pt;
}

p {
    margin: 2pt 0;
}

ul {
    margin: 2pt 0;
    padding-left: 14pt;
    list-style-type: disc;
}

ul ul {
    padding-left: 0;
    list-style-type: disc;
}

li {
    margin-bottom: 1pt;
}

.contact-info {
    font-size: 9pt;
    color: #333333;
    margin-bottom: 6pt;
}

.job-header {
    margin-bottom: 2pt;
}

.job-meta {
    font-size: 9pt;
    color: #444444;
    margin-bottom: 3pt;
}
"""


def _load_config() -> dict:
    """Load config.yaml if it exists, return empty dict otherwise."""
    try:
        if CONFIG_PATH.exists():
            with open(CONFIG_PATH, "r") as f:
                return yaml.safe_load(f) or {}
    except Exception as exc:
        logger.warning("Failed to load config.yaml: %s", exc)
    return {}


def _extract_resume_text(resume_path: Path) -> str:
    """Extract all text from a PDF using pdfplumber."""
    pages_text = []
    with pdfplumber.open(resume_path) as pdf:
        for page in pdf.pages:
            text = page.extract_text()
            if text:
                pages_text.append(text)
    return "\n\n".join(pages_text)


def _sanitize_filename(name: str) -> str:
    """Remove non-alphanumeric characters (except underscores/hyphens) for safe filenames."""
    return re.sub(r"[^a-zA-Z0-9_\-]", "_", name).strip("_")


# ---------------------------------------------------------------------------
# Candidate profile — edit these to match your own resume
# ---------------------------------------------------------------------------
_CANDIDATE = {
    "name": "H. Easwar",
    "email": "easwarharikaran1610@gmail.com",
    "phone": "9789027597",
    "linkedin": "linkedin.com/in/easwarharikaran",
    "location": "Chennai, India | Open to Remote",
    "years_exp": "3",
    "skills": [
        "React Native", "React.js", "Next.js", "JavaScript", "TypeScript",
        "Node.js", "Express.js", "SQL", "PostgreSQL", "MongoDB",
        "HTML5", "CSS3", "Tailwind CSS", "Figma", "Git",
        "REST APIs", "GraphQL", "UI/UX Design", "Agile / Scrum",
    ],
    "experience_bullets": [
        "Built and shipped cross-platform mobile apps with React Native and Expo",
        "Developed full-stack web apps using React, Next.js, and Node.js",
        "Designed and integrated REST APIs with Express.js and PostgreSQL",
        "Collaborated with designers in Figma to deliver pixel-perfect UIs",
        "Reduced app load time by 40% through code splitting and lazy loading",
        "Wrote unit and integration tests with Jest and React Testing Library",
        "Maintained CI/CD pipelines using GitHub Actions",
        "Worked in Agile teams with daily standups, sprints, and code reviews",
        "Integrated third-party services including payment gateways and analytics",
        "Implemented responsive layouts and accessibility improvements",
    ],
}

# ---------------------------------------------------------------------------
# Keyword extraction helpers
# ---------------------------------------------------------------------------
_STOP_WORDS = frozenset({
    "a", "an", "the", "and", "or", "but", "in", "on", "at", "to", "for",
    "of", "with", "by", "from", "is", "are", "was", "were", "be", "been",
    "have", "has", "had", "do", "does", "did", "will", "would", "could",
    "should", "may", "might", "this", "that", "we", "you", "they", "it",
    "our", "your", "their", "its", "as", "if", "when", "where", "not",
    "no", "just", "also", "than", "then", "about", "work", "experience",
    "years", "team", "strong", "good", "excellent", "candidate", "looking",
    "seeking", "position", "role", "job", "ability", "skills", "knowledge",
    "required", "preferred", "plus", "related", "relevant", "various",
    "multiple", "new", "own", "use", "help", "make", "get", "well",
    "including", "provide", "support", "build", "develop", "design",
    "implement", "create", "ensure", "manage", "lead", "drive",
})

_KNOWN_TECH = frozenset({
    "react native", "react.js", "reactjs", "next.js", "nextjs",
    "node.js", "nodejs", "express.js", "expressjs",
    "javascript", "typescript", "python", "java", "kotlin", "swift",
    "golang", "rust", "php", "ruby", "c#", "scala",
    "sql", "postgresql", "mysql", "mongodb", "redis", "sqlite",
    "firebase", "supabase", "dynamodb", "elasticsearch",
    "html", "css", "tailwind", "sass", "scss",
    "redux", "zustand", "mobx", "context api",
    "graphql", "rest", "websocket", "oauth", "jwt",
    "docker", "kubernetes", "aws", "gcp", "azure", "vercel", "netlify",
    "git", "github", "gitlab", "ci/cd", "jenkins", "linux", "nginx",
    "figma", "jest", "cypress", "playwright", "storybook",
    "agile", "scrum", "jira", "confluence",
    "ios", "android", "flutter", "expo",
    "vue", "angular", "svelte", "vite", "webpack",
    "prisma", "orm", "sequelize",
})


def _extract_keywords(description: str) -> list:
    """Return relevant tech and domain keywords from a job description."""
    low = description.lower()
    found = []

    # Multi-word known tech first (longest match wins)
    for kw in sorted(_KNOWN_TECH, key=len, reverse=True):
        if " " in kw and kw in low:
            found.append(kw)

    # Single-word known tech
    for kw in _KNOWN_TECH:
        if " " not in kw and re.search(r"\b" + re.escape(kw) + r"\b", low):
            found.append(kw)

    # Capitalised words not already found (likely tool/framework names)
    for word in re.findall(r"\b[A-Z][a-z]{2,}\b", description):
        if word.lower() not in _STOP_WORDS and word.lower() not in found:
            found.append(word)

    # High-frequency non-stop words as fallback
    words = re.findall(r"\b[a-zA-Z]{3,}\b", description)
    freq = Counter(w.lower() for w in words if w.lower() not in _STOP_WORDS)
    for word, _ in freq.most_common(30):
        if word not in [f.lower() for f in found]:
            found.append(word)
            if len(found) >= 30:
                break

    return list(dict.fromkeys(found))[:30]


# ---------------------------------------------------------------------------
# Pure-Python resume + cover letter builders
# ---------------------------------------------------------------------------
_SECTION_RE = re.compile(
    r"^(summary|profile|about me?|objective"
    r"|skills?|technical skills?|tech stack|technologies|competencies"
    r"|experience|work experience|employment|professional experience"
    r"|education|academics?|qualifications?"
    r"|projects?|portfolio|side projects?"
    r"|certifications?|certificates?|achievements?|awards?)[\s:]*$",
    re.IGNORECASE,
)

_SECTION_NAMES = {
    "summary": "summary", "profile": "summary", "about": "summary", "objective": "summary",
    "skills": "skills", "technical": "skills", "tech": "skills",
    "technologies": "skills", "competencies": "skills",
    "experience": "experience", "employment": "experience", "professional": "experience",
    "education": "education", "academics": "education", "qualifications": "education",
    "projects": "projects", "portfolio": "projects",
    "certifications": "certifications", "certificates": "certifications",
    "achievements": "certifications", "awards": "certifications",
}


def _parse_resume_sections(raw_text: str) -> dict:
    """Split raw resume text into named sections."""
    sections = {}
    current = "header"
    buf = []

    for line in raw_text.splitlines():
        stripped = line.strip()
        if _SECTION_RE.match(stripped):
            sections[current] = "\n".join(buf).strip()
            key = stripped.lower().split()[0]
            current = _SECTION_NAMES.get(key, stripped.lower())
            buf = []
        else:
            buf.append(line)

    sections[current] = "\n".join(buf).strip()
    return sections


def _build_resume_md(sections: dict, company: str, title: str, keywords: list) -> str:
    """Produce a flat-markdown tailored resume."""
    c = _CANDIDATE
    kw_lower = {k.lower() for k in keywords}

    # Reorder skills: matching ones first
    matching_skills = [s for s in c["skills"] if s.lower() in kw_lower
                       or any(s.lower() in k for k in kw_lower)]
    other_skills = [s for s in c["skills"] if s not in matching_skills]
    skills_ordered = matching_skills + other_skills

    # Summary targets this role and company
    top3 = ", ".join(matching_skills[:3]) if matching_skills else "React Native, React.js, and Node.js"
    summary = (
        f"Software Developer with {c['years_exp']}+ years of experience building "
        f"cross-platform mobile apps and full-stack web applications. "
        f"Strong background in {top3}. "
        f"Seeking to bring hands-on product engineering experience to the "
        f"{title} role at {company}."
    )

    # Experience: use parsed PDF section if available, else build from bullets
    experience_raw = sections.get("experience", "").strip()
    if not experience_raw:
        matching_bullets = [b for b in c["experience_bullets"]
                            if any(k in b.lower() for k in kw_lower)]
        other_bullets = [b for b in c["experience_bullets"] if b not in matching_bullets]
        ordered_bullets = (matching_bullets + other_bullets)[:8]
        experience_raw = "### Software Developer | Various Clients | 2021 – Present\n" + \
                         "\n".join(f"- {b}" for b in ordered_bullets)

    parts = [
        f"# {c['name']}",
        f"{c['email']} | {c['phone']} | {c['linkedin']} | {c['location']}",
        "",
        "## Summary",
        summary,
        "",
        "## Technical Skills",
        "- " + "\n- ".join(skills_ordered),
        "",
        "## Experience",
        experience_raw,
    ]

    for section_key, section_title in [("projects", "Projects"),
                                        ("education", "Education"),
                                        ("certifications", "Certifications")]:
        content = sections.get(section_key, "").strip()
        if content:
            parts += ["", f"## {section_title}", content]

    return "\n".join(parts)


def _build_cover_letter_md(company: str, title: str, keywords: list) -> str:
    """Produce a flat-markdown cover letter from a template."""
    c = _CANDIDATE
    kw_lower = {k.lower() for k in keywords}

    tech_matches = [s for s in c["skills"] if s.lower() in kw_lower][:5]
    tech_str = ", ".join(tech_matches) if tech_matches else "React Native, React.js, and Node.js"

    return (
        f"# Cover Letter\n\n"
        f"{c['name']}\n"
        f"{c['email']} | {c['phone']}\n\n"
        f"Hiring Team, {company}\n\n"
        f"Dear Hiring Team,\n\n"
        f"I am writing to express my interest in the {title} position at {company}. "
        f"With {c['years_exp']}+ years of hands-on experience building cross-platform "
        f"mobile and full-stack web applications, I am confident I can contribute "
        f"meaningfully to your engineering team from day one.\n\n"
        f"My core stack — {tech_str} — maps directly to what you are looking for. "
        f"I have shipped production applications end-to-end: from component architecture "
        f"and REST API integration through performance optimisation and design collaboration. "
        f"I write clean, maintainable code and have a strong product and UI/UX sensibility "
        f"that lets me work effectively across the full development lifecycle.\n\n"
        f"{company} stands out to me because of the problems you are solving and the "
        f"engineering quality you hold. I would welcome the opportunity to be part of "
        f"that team. My resume is attached and I am happy to connect at your convenience.\n\n"
        f"Sincerely,\n"
        f"{c['name']}\n"
        f"{c['phone']} | {c['email']}\n"
        f"{c['linkedin']}"
    )


def _tailor_with_gemini(job: dict, master_text: str) -> dict:
    """Tailor resume and cover letter using Gemini Flash. Returns empty dict on failure."""
    from llm import generate_json

    company = job.get("company", "the company")
    title = job.get("title", "the role")
    description = job.get("description", "")

    prompt = (
        "You are a professional resume writer. "
        "Given the master resume and job description below, produce a tailored resume "
        "and cover letter for H. Easwar.\n\n"
        f"TARGET COMPANY: {company}\n"
        f"TARGET ROLE: {title}\n\n"
        f"JOB DESCRIPTION:\n{description}\n\n"
        f"MASTER RESUME:\n{master_text}\n\n"
        "INSTRUCTIONS:\n"
        "1. Rewrite the resume summary targeting this specific role.\n"
        "2. Reorder skills — lead with skills from the job description.\n"
        "3. Inject ATS keywords from the job description into experience bullets naturally.\n"
        "4. Keep all facts true — reorder and reword only, never fabricate.\n"
        "5. Write a 3-paragraph cover letter addressed to the hiring team.\n"
        "6. Format using FLAT markdown only: # for name, ## for sections, "
        "### for job titles, - for bullets. NO nested or indented bullets.\n"
        "7. Return valid JSON with exactly two keys: resume_text and cover_letter_text.\n\n"
        "Return ONLY the JSON object, no other text."
    )

    result = generate_json(prompt)
    if result.get("resume_text") and result.get("cover_letter_text"):
        return result

    logger.warning("Gemini returned incomplete tailoring result")
    return {}


def _tailor_with_python(job: dict, master_text: str) -> dict:
    """Tailor resume and write cover letter using pure Python — no API required."""
    company = job.get("company", "the company")
    title = job.get("title", "the role")
    description = job.get("description", "")

    keywords = _extract_keywords(description)
    sections = _parse_resume_sections(master_text)

    return {
        "resume_text": _build_resume_md(sections, company, title, keywords),
        "cover_letter_text": _build_cover_letter_md(company, title, keywords),
    }


def _text_to_html(text: str, doc_type: str = "resume") -> str:
    """Convert plain text to structured HTML for PDF rendering."""
    lines = text.split("\n")
    html_parts = []
    in_list = False

    for line in lines:
        stripped = line.strip()
        if not stripped:
            if in_list:
                html_parts.append("</ul>")
                in_list = False
            continue

        # Detect markdown-style headings
        if stripped.startswith("### "):
            if in_list:
                html_parts.append("</ul>")
                in_list = False
            html_parts.append(f"<h3>{stripped[4:]}</h3>")
        elif stripped.startswith("## "):
            if in_list:
                html_parts.append("</ul>")
                in_list = False
            html_parts.append(f"<h2>{stripped[3:]}</h2>")
        elif stripped.startswith("# "):
            if in_list:
                html_parts.append("</ul>")
                in_list = False
            html_parts.append(f"<h1>{stripped[2:]}</h1>")
        elif stripped.startswith("- ") or stripped.startswith("* ") or stripped.startswith("• "):
            # All bullets go into a single flat list — no nesting
            bullet_text = re.sub(r"^[-*•]\s+", "", stripped)
            if not in_list:
                html_parts.append("<ul>")
                in_list = True
            html_parts.append(f"<li>{bullet_text}</li>")
        elif stripped.startswith("**") and stripped.endswith("**"):
            # Bold line (often job title or section label)
            if in_list:
                html_parts.append("</ul>")
                in_list = False
            html_parts.append(f"<h3>{stripped.strip('*').strip()}</h3>")
        else:
            if in_list:
                html_parts.append("</ul>")
                in_list = False
            html_parts.append(f"<p>{stripped}</p>")

    if in_list:
        html_parts.append("</ul>")

    body = "\n".join(html_parts)

    return f"""<!DOCTYPE html>
<html>
<head>
<meta charset="utf-8">
<style>
{CSS_STYLE}
</style>
</head>
<body>
{body}
</body>
</html>"""


def _text_to_pdf(text: str, output_path: Path, doc_type: str = "resume") -> None:
    """Build HTML from text and render to PDF with WeasyPrint."""
    html_content = _text_to_html(text, doc_type)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    HTML(string=html_content).write_pdf(str(output_path))
    logger.info("Wrote %s PDF to %s", doc_type, output_path)


def tailor_resume(job: dict, master_resume_path: str = None) -> dict:
    """Tailor a master resume for a specific job posting.

    Args:
        job: Dict with at least 'company', 'title', 'description', and 'job_id' keys.
        master_resume_path: Path to master resume PDF. Falls back to config.yaml
                            resume_path, then to ~/Downloads/Easwar_s_CV All.pdf.

    Returns:
        Dict with 'resume_pdf_path' and 'cover_letter_pdf_path'.
    """
    # --- Resolve master resume path ---
    if master_resume_path is None:
        config = _load_config()
        master_resume_path = config.get("resume_path", DEFAULT_RESUME_PATH)

    resume_path = Path(master_resume_path).expanduser()
    if not resume_path.exists():
        raise FileNotFoundError(f"Master resume not found: {resume_path}")

    company = job.get("company", "Unknown")
    title = job.get("title", "Unknown")
    job_id = job.get("job_id", "unknown")

    # --- Extract master resume text ---
    try:
        master_text = _extract_resume_text(resume_path)
    except Exception as exc:
        logger.error("Failed to extract text from resume PDF: %s", exc)
        raise

    # --- Tailor with Gemini Flash, fall back to pure Python ---
    response = _tailor_with_gemini(job, master_text)
    if not response:
        logger.info("Gemini unavailable — using Python template fallback")
        response = _tailor_with_python(job, master_text)

    resume_text = response.get("resume_text", "")
    cover_letter_text = response.get("cover_letter_text", "")

    if not resume_text or not cover_letter_text:
        raise ValueError("Tailoring produced empty output")

    # --- Generate PDFs ---
    company_clean = _sanitize_filename(company)
    output_dir = Path("resumes/generated") / str(job_id)
    output_dir.mkdir(parents=True, exist_ok=True)

    resume_pdf_path = output_dir / f"resume_Easwar_{company_clean}.pdf"
    cover_letter_pdf_path = output_dir / f"coverletter_Easwar_{company_clean}.pdf"

    try:
        _text_to_pdf(resume_text, resume_pdf_path, doc_type="resume")
        _text_to_pdf(cover_letter_text, cover_letter_pdf_path, doc_type="cover_letter")
    except Exception as exc:
        logger.error("Failed to generate PDFs: %s", exc)
        raise

    logger.info("Tailored resume and cover letter for %s at %s", title, company)
    return {
        "resume_pdf_path": str(resume_pdf_path),
        "cover_letter_pdf_path": str(cover_letter_pdf_path),
    }


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(levelname)s: %(message)s")

    sample_job = {
        "job_id": "test_001",
        "company": "Acme Corp",
        "title": "Senior Frontend Engineer",
        "description": (
            "We are looking for a Senior Frontend Engineer with experience in "
            "React, Next.js, and TypeScript. The ideal candidate has 3+ years of "
            "experience building responsive web applications, strong UI/UX sensibility, "
            "and familiarity with REST APIs and SQL databases."
        ),
    }

    try:
        paths = tailor_resume(sample_job)
        print(f"Resume: {paths['resume_pdf_path']}")
        print(f"Cover letter: {paths['cover_letter_pdf_path']}")
    except Exception as e:
        logger.error("Tailoring failed: %s", e)
