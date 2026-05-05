"""Resume parser tests."""

from __future__ import annotations

from pathlib import Path

import pytest

from ai_recruiter.parsers import parse_directory, parse_resume
from ai_recruiter.parsers.base import _extract_skills, _guess_years_experience


def test_text_parser_extracts_basics(tmp_path: Path):
    p = tmp_path / "candidate.txt"
    p.write_text(
        "Sam Patel\n"
        "Brooklyn, NY · sam@example.com · +1 (555) 123-4567\n\n"
        "8 years of experience in Python and Go.\n"
        "Skills: Python, Go, Postgres, Kafka\n"
    )
    a = parse_resume(p, org_id="o1")
    assert a.name in ("Sam Patel", "Candidate", "candidate")
    assert a.email == "sam@example.com"
    assert "python" in a.skills
    assert a.years_experience == 8.0


def test_pdf_parser(sample_resumes_dir: Path):
    pdfs = [p for p in sample_resumes_dir.iterdir() if p.suffix == ".pdf"]
    assert pdfs, "expected sample PDF resumes"
    a = parse_resume(pdfs[0], org_id="o1")
    assert a.raw_text  # extracted *something*
    assert a.applicant_id  # derived from filename


def test_parse_directory_returns_all(sample_resumes_dir: Path):
    results = parse_directory(sample_resumes_dir, org_id="o1")
    assert len(results) >= 8


def test_extract_skills():
    text = "SKILLS: python, go, postgres; kafka, terraform"
    skills = _extract_skills(text)
    assert "python" in skills
    assert "kafka" in skills
    assert len(skills) == len(set(skills))


def test_years_experience():
    assert _guess_years_experience("9 years of experience") == 9.0
    assert _guess_years_experience("12+ yrs experience") == 12.0
    assert _guess_years_experience("no info") is None


def test_unknown_format_raises(tmp_path: Path):
    p = tmp_path / "thing.bin"
    p.write_bytes(b"\x00\x01\x02")
    with pytest.raises(ValueError):
        parse_resume(p, org_id="o1")
