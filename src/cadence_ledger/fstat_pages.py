"""Single ordered page registry shared by router, header nav, and controllers."""

from __future__ import annotations

PAGE_IDS = ("overview", "trends", "calendar", "habits", "daily", "monthly")
PAGE_SELECTORS = tuple(f"#page-{page_id}" for page_id in PAGE_IDS)
PAGE_INDEX = {page_id: index for index, page_id in enumerate(PAGE_IDS)}
PAGE_OVERVIEW = PAGE_INDEX["overview"]
PAGE_TRENDS = PAGE_INDEX["trends"]
PAGE_CALENDAR = PAGE_INDEX["calendar"]
PAGE_HABITS = PAGE_INDEX["habits"]
PAGE_DAILY = PAGE_INDEX["daily"]
PAGE_MONTHLY = PAGE_INDEX["monthly"]
NAV = (
    "🎯 Overview",
    "📊 Trends",
    "🗓️ Calendar",
    "✅ Habits",
    "📝 Daily",
    "📋 Monthly",
)
assert len(NAV) == len(PAGE_IDS)
