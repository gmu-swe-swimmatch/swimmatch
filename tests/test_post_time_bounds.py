"""Recruiting target times must fit the selected event and course."""
import pytest

from backend.app import format_swim_time
from backend.validation import EVENT_TIME_BOUNDS_BY_COURSE, grad_year_choices, validate_post


def post_form(course, event, seconds):
    return {
        "program_name": "Sprint recruiting", "division": "NCAA D1", "course": course,
        "grad_year": str(grad_year_choices()[0]), "message": "Recruiting for next season.",
        f"event_{event}": "on", f"time_{event}": format_swim_time(seconds),
    }


@pytest.mark.parametrize(("course", "event", "bounds"), [
    (course, event, bounds) for course, events in EVENT_TIME_BOUNDS_BY_COURSE.items() for event, bounds in events.items()
])
def test_target_bounds_are_inclusive(course, event, bounds):
    low, high = bounds
    for seconds in (low, high):
        data, errors = validate_post(post_form(course, event, seconds))
        assert errors == {} and data["target_times"][event] == seconds
    for seconds in (low - 0.01, high + 0.01):
        _, errors = validate_post(post_form(course, event, seconds))
        assert "outside the realistic range" in errors["events"]


def test_500_free_is_yards_only():
    _, errors = validate_post(post_form("LCM", "500_FREE", 300))
    assert "yards-only" in errors["events"]
