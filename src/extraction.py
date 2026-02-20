"""Employee name/title/department extraction and auto-comment detection.

Ported from ../web/src/extraction/employees.py — pure functions only, no DB access.
"""

from __future__ import annotations

import re

# Patterns for auto-generated comments
AUTO_GENERATED_PATTERNS = [
    re.compile(r"assigned this issue to", re.IGNORECASE),
    re.compile(r"marked as\s+(closed|open|acknowledged)", re.IGNORECASE),
    re.compile(r"changed the status", re.IGNORECASE),
    re.compile(r"reopened this issue", re.IGNORECASE),
    re.compile(r"flagged this issue", re.IGNORECASE),
    re.compile(r"voted for this issue", re.IGNORECASE),
]

# Department keyword mappings (longest-first)
DEPARTMENT_KEYWORDS = [
    ("office of code compliance", "Code Compliance"),
    ("health & human services", "Health & Human Services"),
    ("building & streets", "Building & Streets"),
    ("tenant and landlord", "Tenant & Landlord Services"),
    ("tenant & landlord", "Tenant & Landlord Services"),
    ("code compliance", "Code Compliance"),
    ("code enforcement", "Code Compliance"),
    ("animal control", "Animal Control"),
    ("municipal court", "Municipal Court"),
    ("quality of life", "Quality of Life"),
    ("public works", "DPW"),
    ("construction", "Construction"),
    ("engineering", "Engineering"),
    ("constituent", "Constituent Services"),
    ("infrastructure", "Infrastructure"),
    ("sanitation", "Sanitation"),
    ("recreation", "Recreation"),
    ("traffic", "Traffic"),
    ("parking", "Parking"),
    ("housing", "Housing"),
    ("streets", "Streets"),
    ("zoning", "Zoning"),
    ("health", "Health"),
    ("building", "Building"),
    ("police", "Police"),
    ("water", "Water"),
    ("sewer", "Water/Sewer"),
    ("parks", "Parks"),
    ("noise", "Quality of Life"),
    ("fire", "Fire"),
    ("dpw", "DPW"),
    ("occ", "Code Compliance"),
    ("rrc", "Resident Response Center"),
    ("hhs", "Health & Human Services"),
]

SYSTEM_NAMES = {"Jersey City, NJ", "SeeClickFix", "System"}


def is_auto_generated(comment_text: str) -> bool:
    """Check if a comment is auto-generated (assignment, status change, etc.)."""
    for pattern in AUTO_GENERATED_PATTERNS:
        if pattern.search(comment_text):
            return True
    return False


def parse_employee_name(raw_name: str) -> dict:
    """Parse an employee's raw name into title, name, and department.

    Returns dict with keys: name_raw, name_parsed, title_parsed, department, is_system.
    """
    result = {
        "name_raw": raw_name,
        "name_parsed": None,
        "title_parsed": None,
        "department": None,
        "is_system": False,
    }

    if raw_name in SYSTEM_NAMES:
        result["is_system"] = True
        return result

    split_match = re.split(r'\s*[-–]\s+|\s+[-–]\s*|:\s+', raw_name, maxsplit=1)
    if len(split_match) == 2:
        result["title_parsed"] = split_match[0].strip()
        result["name_parsed"] = split_match[1].strip()
    else:
        name_lower = raw_name.lower()
        matched = False
        for keyword, dept in DEPARTMENT_KEYWORDS:
            if name_lower.startswith(keyword + " "):
                result["title_parsed"] = raw_name[:len(keyword)]
                result["name_parsed"] = raw_name[len(keyword):].strip()
                result["department"] = dept
                matched = True
                break
        if not matched:
            result["name_parsed"] = raw_name

    if result["title_parsed"] and not result["department"]:
        title_lower = result["title_parsed"].lower()
        for keyword, dept in DEPARTMENT_KEYWORDS:
            if keyword in title_lower:
                result["department"] = dept
                break

    return result
