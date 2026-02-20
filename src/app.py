"""FastAPI application — single endpoint to score a SeeClickFix issue."""

from __future__ import annotations

import logging

from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware

from src.config import CORS_ORIGINS
from src.models.schema import ScoreResponse
from src.scorer import score_issue

log = logging.getLogger(__name__)

app = FastAPI(
    title="SCFS API",
    description="Ad-hoc scoring API for SeeClickFix issues",
    version="0.1.0",
)

# CORS — needed for browser extension requests from seeclickfix.com
origins = [o.strip() for o in CORS_ORIGINS.split(",")] if CORS_ORIGINS != "*" else ["*"]
app.add_middleware(
    CORSMiddleware,
    allow_origins=origins,
    allow_methods=["GET"],
    allow_headers=["*"],
)


@app.get("/up")
async def health():
    return "ok"


@app.get("/api/issues/{issue_id}", response_model=ScoreResponse)
async def get_issue_score(
    issue_id: int,
    force: bool = Query(False, description="Re-fetch and re-score even if cached"),
):
    """Fetch a SeeClickFix issue, score interaction/outcome via LLM, and return results.

    Results are cached — subsequent requests for the same issue return instantly.
    Pass ?force=true to re-fetch and re-score.
    """
    try:
        return await score_issue(issue_id, force=force)
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except Exception:
        log.exception("Error scoring issue %d", issue_id)
        raise HTTPException(status_code=500, detail="Internal error scoring issue")
