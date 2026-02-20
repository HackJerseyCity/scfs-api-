"""Core scoring logic — fetch, extract, analyze, cache."""

from __future__ import annotations

import logging
from datetime import datetime, timezone

from src.extraction import is_auto_generated, parse_employee_name, SYSTEM_NAMES
from src.models.database import get_db
from src.models.schema import (
    APIComment,
    APIIssue,
    CommentInfo,
    EmployeeInfo,
    ScoreResponse,
    SentimentDimension,
    SentimentLabel,
)
from src.seeclickfix import fetch_comments, fetch_issue
from src.sentiment import DEFAULT_MODEL, analyze_sentiment

log = logging.getLogger(__name__)


def _get_cached(issue_id: int) -> ScoreResponse | None:
    """Return cached score if available."""
    conn = get_db()
    try:
        row = conn.execute(
            "SELECT * FROM issue_sentiment WHERE issue_id = ?", (issue_id,)
        ).fetchone()
        if not row:
            return None

        issue = conn.execute(
            "SELECT * FROM issues WHERE id = ?", (issue_id,)
        ).fetchone()
        if not issue:
            return None

        comments = conn.execute(
            "SELECT * FROM comments WHERE issue_id = ? ORDER BY created_at",
            (issue_id,),
        ).fetchall()

        # Rebuild employee list from comments
        employees = _extract_employees(comments)

        return ScoreResponse(
            issue_id=issue_id,
            status=issue["status"],
            summary=issue["summary"],
            description=issue["description"],
            address=issue["address"],
            request_type=issue["request_type"],
            department=_infer_department(comments),
            html_url=issue["html_url"],
            created_at=issue["created_at"],
            closed_at=issue["closed_at"],
            interaction=SentimentDimension(
                label=SentimentLabel(row["interaction_label"]),
                confidence=row["interaction_confidence"],
                reasoning=row["interaction_reasoning"] or "",
            ),
            outcome=SentimentDimension(
                label=SentimentLabel(row["outcome_label"]),
                confidence=row["outcome_confidence"],
                reasoning=row["outcome_reasoning"] or "",
            ),
            employees=employees,
            comments=[
                CommentInfo(
                    id=c["id"],
                    comment=c["comment"],
                    created_at=c["created_at"],
                    commenter_name=c["commenter_name"],
                    commenter_role=c["commenter_role"],
                    is_auto_generated=bool(c["is_auto_generated"]),
                )
                for c in comments
            ],
            cached=True,
        )
    finally:
        conn.close()


def _extract_employees(comments) -> list[EmployeeInfo]:
    """Extract unique employees from comment rows (dicts or sqlite3.Row)."""
    seen: set[int] = set()
    employees: list[EmployeeInfo] = []

    for c in comments:
        role = c["commenter_role"]
        name = c["commenter_name"]
        cid = c["commenter_id"]

        if role != "Verified Official" or not cid or not name:
            continue
        if name in SYSTEM_NAMES:
            continue
        if cid in seen:
            continue
        seen.add(cid)

        parsed = parse_employee_name(name)
        if parsed["is_system"]:
            continue

        employees.append(
            EmployeeInfo(
                commenter_id=cid,
                name_raw=parsed["name_raw"],
                name_parsed=parsed["name_parsed"],
                title_parsed=parsed["title_parsed"],
                department=parsed["department"],
            )
        )

    return employees


def _infer_department(comments) -> str | None:
    """Infer the primary department from employee names in comments."""
    for c in comments:
        role = c["commenter_role"]
        name = c["commenter_name"]

        if role == "Verified Official" and name and name not in SYSTEM_NAMES:
            parsed = parse_employee_name(name)
            if parsed["department"]:
                return parsed["department"]
    return None


def _store_issue(issue: APIIssue, api_comments: list[APIComment]) -> None:
    """Cache issue and comments in the database."""
    conn = get_db()
    try:
        rt = None
        dept = None
        if issue.request_type:
            rt = issue.request_type.get("title")
            org = issue.request_type.get("organization")
            if org:
                dept = org

        conn.execute(
            """INSERT OR REPLACE INTO issues
               (id, status, summary, description, lat, lng, address,
                created_at, updated_at, closed_at, acknowledged_at,
                request_type, department, html_url, comment_count,
                reporter_id, reporter_name)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                issue.id, issue.status, issue.summary, issue.description,
                issue.lat, issue.lng, issue.address,
                issue.created_at, issue.updated_at, issue.closed_at,
                issue.acknowledged_at, rt, dept, issue.html_url,
                issue.comment_count,
                issue.reporter.id if issue.reporter else None,
                issue.reporter.name if issue.reporter else None,
            ),
        )

        # Clear old comments and re-insert
        conn.execute("DELETE FROM comments WHERE issue_id = ?", (issue.id,))
        for c in api_comments:
            conn.execute(
                """INSERT INTO comments
                   (scf_id, issue_id, comment, created_at, updated_at,
                    commenter_id, commenter_name, commenter_role, is_auto_generated)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (
                    c.id, issue.id, c.comment, c.created_at, c.updated_at,
                    c.commenter.id if c.commenter else None,
                    c.commenter.name if c.commenter else None,
                    c.commenter.role if c.commenter else None,
                    1 if is_auto_generated(c.comment) else 0,
                ),
            )

        conn.commit()
    finally:
        conn.close()


def _store_sentiment(issue_id: int, result: dict) -> None:
    """Cache sentiment scores."""
    conn = get_db()
    try:
        conn.execute(
            """INSERT OR REPLACE INTO issue_sentiment
               (issue_id, interaction_label, interaction_confidence, interaction_reasoning,
                outcome_label, outcome_confidence, outcome_reasoning,
                scored_by, scored_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                issue_id,
                result["interaction"]["label"],
                result["interaction"]["confidence"],
                result["interaction"]["reasoning"],
                result["outcome"]["label"],
                result["outcome"]["confidence"],
                result["outcome"]["reasoning"],
                f"llm:{DEFAULT_MODEL}",
                datetime.now(timezone.utc).isoformat(),
            ),
        )
        conn.commit()
    finally:
        conn.close()


def _get_stored_comment_count(issue_id: int) -> int | None:
    """Return the stored comment count for an issue, or None if not stored."""
    conn = get_db()
    try:
        row = conn.execute(
            "SELECT comment_count FROM issues WHERE id = ?", (issue_id,)
        ).fetchone()
        return row["comment_count"] if row else None
    finally:
        conn.close()


async def score_issue(issue_id: int, force: bool = False) -> ScoreResponse:
    """Fetch, analyze, cache, and return a scored issue.

    If force=True, re-fetches and re-scores even if cached.
    Skips LLM analysis if comment count hasn't changed since last scoring.
    """
    # Check cache first
    if not force:
        cached = _get_cached(issue_id)
        if cached:
            return cached

    # Fetch from SeeClickFix
    issue = await fetch_issue(issue_id)
    if not issue:
        raise ValueError(f"Issue {issue_id} not found on SeeClickFix")

    api_comments = await fetch_comments(issue_id)

    # Check if comments have changed since last scoring
    stored_count = _get_stored_comment_count(issue_id)
    comments_changed = stored_count is None or stored_count != issue.comment_count

    # Store raw data (always update issue/comments regardless)
    _store_issue(issue, api_comments)

    # Build comment dicts for analysis
    comment_dicts = []
    for c in api_comments:
        comment_dicts.append({
            "comment": c.comment,
            "created_at": c.created_at,
            "commenter_name": c.commenter.name if c.commenter else None,
            "commenter_role": c.commenter.role if c.commenter else None,
            "commenter_id": c.commenter.id if c.commenter else None,
            "is_auto_generated": is_auto_generated(c.comment),
        })

    # Skip LLM if comment count is unchanged and we have existing scores
    if not comments_changed:
        cached = _get_cached(issue_id)
        if cached:
            log.info("Issue %d: comment count unchanged (%d), skipping LLM", issue_id, stored_count)
            cached.cached = True
            return cached

    # Run LLM analysis
    result = analyze_sentiment(
        summary=issue.summary or "",
        status=issue.status or "",
        comments=comment_dicts,
    )

    # Cache scores
    _store_sentiment(issue_id, result)

    # Extract employees
    employees = _extract_employees(comment_dicts)

    # Infer department from request_type org or employee names
    dept = None
    if issue.request_type:
        dept = issue.request_type.get("organization")
    if not dept:
        dept = _infer_department(comment_dicts)

    return ScoreResponse(
        issue_id=issue.id,
        status=issue.status,
        summary=issue.summary,
        description=issue.description,
        address=issue.address,
        request_type=issue.request_type.get("title") if issue.request_type else None,
        department=dept,
        html_url=issue.html_url,
        created_at=issue.created_at,
        closed_at=issue.closed_at,
        interaction=SentimentDimension(
            label=SentimentLabel(result["interaction"]["label"]),
            confidence=result["interaction"]["confidence"],
            reasoning=result["interaction"]["reasoning"],
        ),
        outcome=SentimentDimension(
            label=SentimentLabel(result["outcome"]["label"]),
            confidence=result["outcome"]["confidence"],
            reasoning=result["outcome"]["reasoning"],
        ),
        employees=employees,
        comments=[
            CommentInfo(
                id=c.id,
                comment=c.comment,
                created_at=c.created_at,
                commenter_name=c.commenter.name if c.commenter else None,
                commenter_role=c.commenter.role if c.commenter else None,
                is_auto_generated=is_auto_generated(c.comment),
            )
            for c in api_comments
        ],
        cached=False,
    )
