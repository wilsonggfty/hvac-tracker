"""Business rules, kept separate from Flask so they are easy to test."""

from datetime import date, timedelta


def extra_gas(pipe_length_m, precharge_m, g_per_m):
    """Extra refrigerant in grams for pipe runs longer than the pre-charge length.

    Returns None when any value is missing, so the form can stay empty
    instead of showing a wrong number.
    """
    if pipe_length_m is None or precharge_m is None or g_per_m is None:
        return None
    extra_m = max(0.0, pipe_length_m - precharge_m)
    return round(extra_m * g_per_m, 1)


def delta_t(air_in_c, air_out_c):
    """Temperature difference between return air and supply air."""
    if air_in_c is None or air_out_c is None:
        return None
    return round(abs(air_in_c - air_out_c), 1)


def add_days(iso_date, days):
    """Add days to an ISO date string ('2026-12-08') and return a string."""
    return (date.fromisoformat(iso_date) + timedelta(days=days)).isoformat()


def due_status(next_due, today):
    """Classify a due date as 'overdue', 'this_week' or 'later'."""
    days_left = (date.fromisoformat(next_due) - today).days
    if days_left < 0:
        return "overdue", days_left
    if days_left <= 7:
        return "this_week", days_left
    return "later", days_left
