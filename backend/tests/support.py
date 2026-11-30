"""Shared fixtures: an in-memory database and Banner-shaped rows. No test uses the network."""
import sys
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

import app.ingestion.ingest as ingest
from app import catalog, explore, terms
from app.database import Base, get_db
from app.main import app
from app.scraper.parser import parse_section

TERM = "202710"
DAY_FIELDS = dict(zip("MTWRFSU", ("monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday")))


def meeting(days="MWF", begin="1000", end="1050", building="CHUNG", start="01/04/2027", finish="03/12/2027"):
    return {"meetingTime": dict(
        {field: letter in days for letter, field in DAY_FIELDS.items()}, beginTime=begin, endTime=end,
        building=building, buildingDescription=f"{building} Hall", room="138", meetingType="LEC",
        startDate=start, endDate=finish)}


def row(crn="12345", code="CS111", kind="Lecture", link="L1", meetings=None, teacher=None, enrolled=10,
        capacity=30, **changes):
    subject = code.rstrip("ABCDEFGHIJKLMNOPQRSTUVWXYZ").rstrip("0123456789")
    data = dict(courseReferenceNumber=crn, term=TERM, sequenceNumber="001", scheduleTypeDescription=kind,
                linkIdentifier=link, maximumEnrollment=capacity, enrollment=enrolled,
                seatsAvailable=capacity - enrolled,
                faculty=[{"displayName": teacher, "primaryIndicator": True}] if teacher else [],
                meetingsFaculty=[meeting()] if meetings is None else meetings,
                waitCapacity=10, waitCount=0, waitAvailable=10, reservedSeatSummary=None, subject=subject,
                subjectDescription="Computer Science", courseNumber=code[len(subject):], subjectCourse=code,
                courseTitle="Discrete &amp; Structures", creditHours=4, creditHourLow=0, creditHourHigh=4,
                creditHourIndicator="OR", instructionalMethodDescription="In-Person")
    data.update(changes)
    return data


def section(*args, **kwargs):
    return parse_section(row(*args, **kwargs))


def reserved(unreserved=0, reserved=20, wait=0):
    return dict(maximumEnrollmentReserved=20, maximumEnrollmentUnreserved=10,
                seatsAvailableReserved=reserved, seatsAvailableUnreserved=unreserved,
                waitAvailableReserved=5, waitCapacityReserved=5,
                waitAvailableUnreserved=wait, waitCapacityUnreserved=10)


class DatabaseTest(unittest.TestCase):
    def setUp(self):
        self.engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
        Base.metadata.create_all(self.engine)
        self.sessions = sessionmaker(bind=self.engine, autoflush=False)
        self.db = Session(self.engine, autoflush=False)
        app.dependency_overrides[get_db] = lambda: self.db
        self.client = TestClient(app)
        self.banner = MagicMock()
        self.offerings = []
        self.banner.search_courses.side_effect = lambda codes, term: [
            r for r in self.offerings if r["subjectCourse"] in codes and r["term"] == term]
        ingest._fetched.clear()
        explore._recent.clear()
        catalog._state.clear()
        for target, value in {
            "app.ingestion.ingest.client_for": lambda _: self.banner,
            "app.routes.courses.client_for": lambda _: self.banner,
            "app.explore.client_for": lambda _: self.banner,
            "app.terms.client_for": lambda _: self.banner,
            "app.serialize.get_matrix": lambda db: None,
            "app.catalog.crawl": lambda term: None,
            "app.professors.requests.get": MagicMock(side_effect=AssertionError("network")),
        }.items():
            patcher = patch(target, value)
            patcher.start()
            self.addCleanup(patcher.stop)

    def tearDown(self):
        app.dependency_overrides.clear()
        self.db.close()
        self.engine.dispose()

    def schedule(self, *courses, expect=200, prefs=None, **extra):
        body = dict(term=TERM, use_rmp=False, preferences=prefs or {},
                    courses=[c if isinstance(c, dict) else {"code": c} for c in courses], **extra)
        response = self.client.post("/api/schedule", json=body)
        self.assertEqual(response.status_code, expect, response.text)
        return response.json()

    def courses(self, *codes, expect=200, **extra):
        response = self.client.post("/api/courses", json=dict(term=TERM, codes=codes, use_rmp=False, **extra))
        self.assertEqual(response.status_code, expect, response.text)
        return response.json()
