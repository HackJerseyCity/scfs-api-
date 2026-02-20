"""Fetch a single issue and its comments from the SeeClickFix v2 API."""

from __future__ import annotations

import asyncio
import logging
import time
from typing import Optional

import httpx

from src.models.schema import APIComment, APICommenter, APIIssue

log = logging.getLogger(__name__)

BASE_URL = "https://seeclickfix.com/api/v2"
REQUEST_DELAY = 1.0  # lighter rate limiting for ad-hoc single-issue fetches


class RateLimiter:
    def __init__(self, delay: float = REQUEST_DELAY):
        self.delay = delay
        self.last_request: float = 0.0

    async def acquire(self) -> None:
        now = time.monotonic()
        elapsed = now - self.last_request
        if elapsed < self.delay:
            await asyncio.sleep(self.delay - elapsed)
        self.last_request = time.monotonic()


_rate_limiter = RateLimiter()


async def _request(client: httpx.AsyncClient, url: str) -> dict | None:
    """Make a rate-limited request with retry on 429/5xx."""
    await _rate_limiter.acquire()

    for attempt in range(5):
        try:
            resp = await client.get(url)

            if resp.status_code == 429:
                retry_after = int(resp.headers.get("Retry-After", 60))
                log.warning("Rate limited. Waiting %ds...", retry_after)
                await asyncio.sleep(retry_after)
                continue

            if resp.status_code >= 500:
                wait = min(2 ** (attempt + 1), 60)
                log.warning("Server error %d. Retrying in %ds...", resp.status_code, wait)
                await asyncio.sleep(wait)
                continue

            resp.raise_for_status()
            return resp.json()

        except httpx.TimeoutException:
            wait = min(2 ** (attempt + 1), 60)
            log.warning("Timeout. Retrying in %ds...", wait)
            await asyncio.sleep(wait)
        except httpx.HTTPStatusError as e:
            log.error("HTTP error: %s", e)
            return None

    log.error("Max retries exceeded for %s", url)
    return None


async def fetch_issue(issue_id: int) -> Optional[APIIssue]:
    """Fetch a single issue by ID."""
    async with httpx.AsyncClient(
        timeout=30.0,
        headers={"User-Agent": "SCFS-API/0.1"},
    ) as client:
        data = await _request(client, f"{BASE_URL}/issues/{issue_id}")
        if not data:
            return None
        return APIIssue(**data)


async def fetch_comments(issue_id: int) -> list[APIComment]:
    """Fetch all comments for an issue."""
    async with httpx.AsyncClient(
        timeout=30.0,
        headers={"User-Agent": "SCFS-API/0.1"},
    ) as client:
        data = await _request(client, f"{BASE_URL}/issues/{issue_id}/comments")
        if not data:
            return []
        raw_comments = data.get("comments", [])
        return [APIComment(**c) for c in raw_comments]
