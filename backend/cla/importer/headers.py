"""Tab and header alias table.

This is the one place to add aliases when the sheet's author renames a tab or
a header. Matching is case-insensitive with surrounding whitespace trimmed.
"""

TAB_DETAILS = "Activity details"
TAB_MAP = "Activity map"
TAB_SLOTS = "List of log slots"
TAB_ACTIVITIES = "List of activities"
TAB_CHANGELOG = "Change log and credits"

# Tabs whose absence rejects the import. List of activities is only used by
# the parity tests and is not required.
REQUIRED_TABS = (TAB_DETAILS, TAB_MAP, TAB_SLOTS, TAB_CHANGELOG)

HEADERS: dict[str, dict[str, list[str]]] = {
    TAB_DETAILS: {
        "idx": ["Index"],
        "name": ["Activity name"],
        "cph_main": ["Completions/hr (main)"],
        "cph_iron": ["Completions/hr (iron)"],
        "extra_hours": ["Extra time to first completion (hours)"],
        "tags": ["Tags"],
        "notes": ["Notes"],
        "source": ["Verification source"],
    },
    TAB_MAP: {
        "activity_idx": ["Activity index"],
        "item_id": ["Item ID"],
        "requires_previous": ["Requires previous"],
        "exact": ["Exact"],
        "independent": ["Independent"],
        "drop_rate": ["Drop rate (attempts)"],
    },
    TAB_SLOTS: {
        "item_id": ["Item ID"],
        "name": ["Slot name"],
        "difficulty": ["Slot Difficulty"],
    },
}

# Fields that may be absent from a tab without rejecting the import.
OPTIONAL_FIELDS: dict[str, set[str]] = {
    TAB_DETAILS: {"notes", "source"},
}
