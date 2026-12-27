"""
Match scoring, shared by the screen, the ranking, the PDF report and the dashboard.
Scores are always percentages (0-100).
"""

from datetime import datetime, timezone
from typing import Dict, List, Tuple

from app.services.similarity import compute_match_score
from app.services.skill_extractor import compare_skills


def score_candidate(candidate: dict, job: dict) -> Tuple[float, List[str], List[str]]:
    """
    Returns (score, matched_skills, missing_skills).

    The score is the share of required skills found in the CV. When the job lists
    no skill, it is the similarity between the CV and the job description.
    """
    job_skills = job.get("required_skills", [])
    matched, missing, score = compare_skills(candidate.get("skills", []), job_skills)
    if not job_skills:
        score = compute_match_score(candidate["embedding"], job["embedding"])
    return score, matched, missing


async def save_match(db, candidate_id: str, job_id: str, score: float) -> None:
    """Keep one score per (candidate, job) pair."""
    await db["matches"].update_one(
        {"candidate_id": candidate_id, "job_id": job_id},
        {"$set": {"score": score, "updated_at": datetime.now(timezone.utc)}},
        upsert=True,
    )


async def best_matches(db) -> Dict[str, dict]:
    """Best match of each candidate, highest score first: {candidate_id: {score, job_id}}."""
    best: Dict[str, dict] = {}
    async for match in db["matches"].find({}).sort("score", -1):
        best.setdefault(match["candidate_id"], {"score": match["score"], "job_id": match["job_id"]})
    return best
