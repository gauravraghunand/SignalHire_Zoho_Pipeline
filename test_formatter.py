"""
tests/test_formatter.py — Unit tests for the candidate formatter.

These tests are pure Python — no network, no Zoho, no SignalHire.
Run with: pytest tests/
"""
from __future__ import annotations

import pytest

from src.models.signalhire import (
    Candidate, Certification, Contact, Course, Education,
    Experience, HonorAward, Language, Location, Organization,
    Patent, Photo, Project, Publication, Social,
)
from src.tools.formatter import format_candidate


# ── Fixtures ──────────────────────────────────────────────────────────────────

def _make_candidate(**kwargs) -> Candidate:
    """Build a Candidate with sensible defaults; override with kwargs."""
    defaults = dict(
        uid="abc123",
        fullName="Jane Smith",
        gender="Female",
        headLine="Staff Engineer at Acme",
        summary="Passionate engineer.",
        photo=Photo(url="https://cdn.example.com/photo.jpg"),
        locations=[Location(name="San Francisco, CA, United States")],
        skills=["Python", "Kafka", "GCP"],
        experience=[
            Experience(
                position="Staff Engineer",
                company="Acme Corp",
                started="2020-03-01T00:00:00+00:00",
                ended=None,
                current=True,
                location="Remote",
                summary="Led platform work.",
                industry="Software",
            ),
            Experience(
                position="Senior Engineer",
                company="Beta Inc",
                started="2017-01-01T00:00:00+00:00",
                ended="2020-02-28T00:00:00+00:00",
                current=False,
                location=None,
                summary=None,
                industry=None,
            ),
        ],
        education=[
            Education(
                faculty="Computer Science",
                university="MIT",
                startedYear=2011,
                endedYear=2015,
                degree=["Bachelor of Science"],
            ),
        ],
        certification=[
            Certification(
                name="GCP Professional Data Engineer",
                license="GCP-12345",
                authority="Google",
            )
        ],
        publication=[
            Publication(
                name="Distributed Systems at Scale",
                issue="IEEE",
                date="June 2022",
                description="Survey of modern approaches.",
            )
        ],
        patent=[
            Patent(
                name="Efficient Data Routing",
                issue="US",
                patentNumber="US12345678",
                date="January 2023",
            )
        ],
        honorAward=[
            HonorAward(
                name="Best Paper Award",
                issue="VLDB",
                date="2022",
                description="For excellence in database research.",
            )
        ],
        project=[
            Project(
                name="OpenStream",
                description="Open-source streaming library.",
                startDate="March 2021",
                endDate=None,
            )
        ],
        course=[Course(name="Advanced Kafka"), Course(name="GCP Architecture")],
        organization=[
            Organization(
                name="ACM",
                position="Member",
                startDate="January 2018",
                endDate=None,
            )
        ],
        language=[Language(name="English", proficiency="Native")],
        contacts=[
            Contact(type="email", value="jane@acme.com", rating="100", subType="work"),
            Contact(type="phone", value="+1 555 000 1234", rating="80", subType="mobile"),
        ],
        social=[
            Social(type="li", link="https://linkedin.com/in/janesmith"),
        ],
    )
    defaults.update(kwargs)
    return Candidate(**defaults)


# ── Tests ─────────────────────────────────────────────────────────────────────

class TestBasicFields:
    def test_full_name(self):
        c = _make_candidate(fullName="Jane Smith")
        assert format_candidate(c)["Full_Name"] == "Jane Smith"

    def test_gender(self):
        c = _make_candidate(gender="Female")
        assert format_candidate(c)["Gender"] == "Female"

    def test_headline(self):
        c = _make_candidate(headLine="Staff Engineer at Acme")
        assert format_candidate(c)["Headline"] == "Staff Engineer at Acme"

    def test_location_from_first_entry(self):
        c = _make_candidate(locations=[Location(name="New York, NY"), Location(name="London, UK")])
        assert format_candidate(c)["Location"] == "New York, NY"

    def test_photo_url(self):
        c = _make_candidate(photo=Photo(url="https://cdn.example.com/photo.jpg"))
        assert format_candidate(c)["Photo_URL"] == "https://cdn.example.com/photo.jpg"

    def test_profile_uid(self):
        c = _make_candidate(uid="abc123")
        assert format_candidate(c)["Profile_UID"] == "abc123"

    def test_summary(self):
        c = _make_candidate(summary="Passionate engineer.")
        assert format_candidate(c)["Summary"] == "Passionate engineer."

    def test_skills_comma_joined(self):
        c = _make_candidate(skills=["Python", "Kafka", "GCP"])
        assert format_candidate(c)["Skills"] == "Python, Kafka, GCP"


class TestExperience:
    def test_current_job_shows_present(self):
        c = _make_candidate()
        result = format_candidate(c)["Experience"]
        assert "Present" in result
        assert "Staff Engineer @ Acme Corp" in result

    def test_past_job_shows_end_year(self):
        c = _make_candidate()
        result = format_candidate(c)["Experience"]
        assert "2020" in result  # end year of Beta Inc role
        assert "Senior Engineer @ Beta Inc" in result

    def test_experience_blocks_separated_by_blank_line(self):
        c = _make_candidate()
        result = format_candidate(c)["Experience"]
        assert "\n\n" in result

    def test_experience_includes_location(self):
        c = _make_candidate()
        result = format_candidate(c)["Experience"]
        assert "Remote" in result

    def test_experience_includes_summary(self):
        c = _make_candidate()
        result = format_candidate(c)["Experience"]
        assert "Led platform work." in result

    def test_empty_experience(self):
        c = _make_candidate(experience=[])
        assert format_candidate(c)["Experience"] == ""


class TestEducation:
    def test_degree_university_years(self):
        c = _make_candidate()
        result = format_candidate(c)["Education"]
        assert "MIT" in result
        assert "2011" in result
        assert "2015" in result
        assert "Computer Science" in result
        assert "Bachelor of Science" in result

    def test_multiple_degrees_separated(self):
        c = _make_candidate(education=[
            Education(faculty="Law", university="NYU", startedYear=2005, endedYear=2008, degree=["JD"]),
            Education(faculty="Political Science", university="Harvard", startedYear=2000, endedYear=2004, degree=["Bachelor of Arts"]),
        ])
        result = format_candidate(c)["Education"]
        assert "NYU" in result
        assert "Harvard" in result
        assert "\n\n" in result

    def test_empty_education(self):
        c = _make_candidate(education=[])
        assert format_candidate(c)["Education"] == ""


class TestCertifications:
    def test_cert_name_and_authority(self):
        c = _make_candidate()
        result = format_candidate(c)["Certifications"]
        assert "GCP Professional Data Engineer" in result
        assert "Google" in result

    def test_cert_license_included(self):
        c = _make_candidate()
        result = format_candidate(c)["Certifications"]
        assert "GCP-12345" in result

    def test_empty_certifications(self):
        c = _make_candidate(certification=[])
        assert format_candidate(c)["Certifications"] == ""


class TestPublications:
    def test_publication_name_and_issuer(self):
        c = _make_candidate()
        result = format_candidate(c)["Publications"]
        assert "Distributed Systems at Scale" in result
        assert "IEEE" in result

    def test_publication_date_included(self):
        c = _make_candidate()
        result = format_candidate(c)["Publications"]
        assert "June 2022" in result


class TestPatents:
    def test_patent_name(self):
        c = _make_candidate()
        result = format_candidate(c)["Patents"]
        assert "Efficient Data Routing" in result

    def test_patent_number_included(self):
        c = _make_candidate()
        result = format_candidate(c)["Patents"]
        assert "US12345678" in result


class TestAwards:
    def test_award_name_and_issuer(self):
        c = _make_candidate()
        result = format_candidate(c)["Awards"]
        assert "Best Paper Award" in result
        assert "VLDB" in result

    def test_award_description_included(self):
        c = _make_candidate()
        result = format_candidate(c)["Awards"]
        assert "excellence in database research" in result


class TestProjects:
    def test_project_name(self):
        c = _make_candidate()
        result = format_candidate(c)["Projects"]
        assert "OpenStream" in result

    def test_project_no_end_date_shows_present(self):
        c = _make_candidate()
        result = format_candidate(c)["Projects"]
        assert "Present" in result

    def test_project_description(self):
        c = _make_candidate()
        result = format_candidate(c)["Projects"]
        assert "Open-source streaming library" in result


class TestOrganizations:
    def test_org_name_and_position(self):
        c = _make_candidate()
        result = format_candidate(c)["Organizations"]
        assert "ACM" in result
        assert "Member" in result


class TestLanguages:
    def test_language_and_proficiency(self):
        c = _make_candidate()
        result = format_candidate(c)["Languages"]
        assert "English" in result
        assert "Native" in result


class TestContacts:
    def test_email_and_phone_present(self):
        c = _make_candidate()
        result = format_candidate(c)["Contacts"]
        assert "jane@acme.com" in result
        assert "+1 555 000 1234" in result

    def test_confidence_rating_shown(self):
        c = _make_candidate()
        result = format_candidate(c)["Contacts"]
        assert "100%" in result

    def test_subtype_shown(self):
        c = _make_candidate()
        result = format_candidate(c)["Contacts"]
        assert "work" in result


class TestSocials:
    def test_linkedin_url(self):
        c = _make_candidate()
        result = format_candidate(c)["Socials"]
        assert "linkedin.com/in/janesmith" in result
        assert "li:" in result


class TestNullHandling:
    def test_all_none_fields_produce_empty_strings(self):
        c = Candidate(uid=None, fullName=None, gender=None)
        fields = format_candidate(c)
        for key, val in fields.items():
            assert isinstance(val, str), f"Field {key} is not a string"

    def test_missing_photo_is_empty_string(self):
        c = _make_candidate(photo=None)
        assert format_candidate(c)["Photo_URL"] == ""

    def test_missing_location_is_empty_string(self):
        c = _make_candidate(locations=None)
        assert format_candidate(c)["Location"] == ""

    def test_none_gender_is_empty_string(self):
        c = _make_candidate(gender=None)
        assert format_candidate(c)["Gender"] == ""
