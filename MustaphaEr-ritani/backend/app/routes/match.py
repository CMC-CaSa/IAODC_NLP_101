"""
Matching & Ranking Routes.
Core NLP matching logic: computes similarity scores, ranks candidates.
"""

import logging
from urllib.parse import quote

from fastapi import APIRouter, HTTPException
from fastapi.responses import Response
from bson import ObjectId

from app.database.connection import get_database
from app.models.job import MatchRequest, BulkMatchRequest
from app.services.scoring import best_matches, save_match, score_candidate
from app.services.report_generator import generate_match_report

logger = logging.getLogger(__name__)
router = APIRouter()


async def _get_candidate(db, candidate_id: str) -> dict:
    """Helper to fetch a candidate document."""
    try:
        doc = await db["candidates"].find_one({"_id": ObjectId(candidate_id)})
    except Exception:
        raise HTTPException(status_code=400, detail="Invalid candidate ID")
    if not doc:
        raise HTTPException(status_code=404, detail="Candidate not found")
    return doc


async def _get_job(db, job_id: str) -> dict:
    """Helper to fetch a job document."""
    try:
        doc = await db["jobs"].find_one({"_id": ObjectId(job_id)})
    except Exception:
        raise HTTPException(status_code=400, detail="Invalid job ID")
    if not doc:
        raise HTTPException(status_code=404, detail="Job not found")
    return doc


@router.post("/single")
async def match_single(request: MatchRequest):
    """
    Match a single candidate against a job description.

    Returns:
        match_score, matched_skills, missing_skills
    """
    db = get_database()
    candidate = await _get_candidate(db, request.candidate_id)
    job = await _get_job(db, request.job_id)

    # Validate embeddings exist
    if not candidate.get("embedding"):
        raise HTTPException(status_code=422, detail="Candidate has no embedding. Re-upload CV.")
    if not job.get("embedding"):
        raise HTTPException(status_code=422, detail="Job has no embedding. Re-create job.")

    final_score, matched, missing = score_candidate(candidate, job)
    await save_match(db, request.candidate_id, request.job_id, final_score)

    return {
        "candidate_id": request.candidate_id,
        "candidate_name": candidate["name"],
        "job_id": request.job_id,
        "job_title": job["title"],
        "match_score": final_score,
        "matched_skills": matched,
        "missing_skills": missing,
        "cv_skills": candidate.get("skills", []),
        "job_skills": job.get("required_skills", []),
        "language": candidate.get("language", "en"),
    }


@router.post("/bulk")
async def match_bulk(request: BulkMatchRequest):
    """
    Match multiple candidates (or all) against a job description.
    Returns ranked list of candidates by match score.
    """
    db = get_database()
    job = await _get_job(db, request.job_id)

    if not job.get("embedding"):
        raise HTTPException(status_code=422, detail="Job has no embedding.")

    # Fetch candidates
    if request.candidate_ids:
        # Specific candidates
        object_ids = []
        for cid in request.candidate_ids:
            try:
                object_ids.append(ObjectId(cid))
            except Exception:
                continue
        cursor = db["candidates"].find({"_id": {"$in": object_ids}})
    else:
        # All candidates
        cursor = db["candidates"].find({})

    candidates = []
    async for doc in cursor:
        candidates.append(doc)

    if not candidates:
        return {"job_id": request.job_id, "job_title": job["title"], "rankings": [], "total": 0}

    # Rank candidates
    results = []

    for candidate in candidates:
        if not candidate.get("embedding"):
            continue

        final_score, matched, missing = score_candidate(candidate, job)

        results.append({
            "candidate_id": str(candidate["_id"]),
            "candidate_name": candidate["name"],
            "email": candidate.get("email", ""),
            "match_score": final_score,
            "matched_skills": matched,
            "missing_skills": missing,
            "skill_count": len(candidate.get("skills", [])),
            "language": candidate.get("language", "en"),
        })

        await save_match(db, str(candidate["_id"]), request.job_id, final_score)

    # Sort by score descending
    results.sort(key=lambda x: x["match_score"], reverse=True)

    # Add rank
    for i, r in enumerate(results):
        r["rank"] = i + 1

    return {
        "job_id": request.job_id,
        "job_title": job["title"],
        "rankings": results,
        "total": len(results),
    }


@router.get("/report/{candidate_id}/{job_id}")
async def download_report(candidate_id: str, job_id: str):
    """
    Generate and download a PDF report for a candidate-job match.
    """
    db = get_database()
    candidate = await _get_candidate(db, candidate_id)
    job = await _get_job(db, job_id)

    if not candidate.get("embedding") or not job.get("embedding"):
        raise HTTPException(status_code=422, detail="Missing embeddings for report generation.")

    score, matched, missing = score_candidate(candidate, job)

    match_data = {
        "candidate_name": candidate["name"],
        "job_title": job["title"],
        "match_score": score,
        "matched_skills": matched,
        "missing_skills": missing,
        "language": candidate.get("language", "en"),
    }

    try:
        pdf_bytes = generate_match_report(match_data)
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Report generation failed: {str(e)}")

    filename = f"report_{candidate['name'].replace(' ', '_')}_{job['title'].replace(' ', '_')}.pdf"
    # HTTP headers are latin-1: names in Arabic must use the encoded filename* form (RFC 5987).
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={
            "Content-Disposition": f"attachment; filename=\"report.pdf\"; filename*=UTF-8''{quote(filename, safe='')}"
        },
    )


@router.get("/dashboard/stats")
async def get_dashboard_stats():
    """Get aggregate statistics for the recruiter dashboard."""
    db = get_database()

    total_candidates = await db["candidates"].count_documents({})
    total_jobs = await db["jobs"].count_documents({})

    # Average over all the matches computed so far
    pipeline = [{"$group": {"_id": None, "avg_score": {"$avg": "$score"}}}]
    avg_result = await db["matches"].aggregate(pipeline).to_list(1)
    avg_score = round(avg_result[0]["avg_score"] or 0, 2) if avg_result else 0

    # Top candidates, each with the job it matches best
    top_candidates = []
    for candidate_id, best in list((await best_matches(db)).items())[:5]:
        candidate = await db["candidates"].find_one(
            {"_id": ObjectId(candidate_id)},
            {"embedding": 0, "cleaned_text": 0, "cv_text": 0},
        )
        job = await db["jobs"].find_one({"_id": ObjectId(best["job_id"])}, {"title": 1})
        if not candidate or not job:
            continue
        candidate["id"] = str(candidate.pop("_id"))
        candidate["score"] = best["score"]
        candidate["job_title"] = job["title"]
        top_candidates.append(candidate)

    return {
        "total_candidates": total_candidates,
        "total_jobs": total_jobs,
        "average_score": avg_score,
        "top_candidates": top_candidates,
    }
