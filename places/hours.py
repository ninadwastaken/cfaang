"""
Read OSM opening_hours tags well enough to tell if a place is open now.

The full opening_hours format is huge (holidays, months, sunrise, week
numbers...). We only handle the common shapes NYC places actually use:

    24/7
    Mo-Fr 08:00-18:00; Sa,Su 10:00-16:00
    Tu-Su 11:00-15:00,17:00-23:00; Mo off
    18:00-02:00                      (no days means every day)
    Mo-Fr 09:00-17:00; PH off        (holiday rules get skipped)

Anything else comes back as None, meaning we don't know. Better to say
"don't know" than guess wrong and send two people to a closed door.
"""
from datetime import datetime
import re
from zoneinfo import ZoneInfo

NYC_TZ = ZoneInfo('America/New_York')
DAYS = ('Mo', 'Tu', 'We', 'Th', 'Fr', 'Sa', 'Su')
MINUTES_PER_DAY = 24 * 60

DAY_RE = re.compile(r'^(Mo|Tu|We|Th|Fr|Sa|Su)(?:-(Mo|Tu|We|Th|Fr|Sa|Su))?$')
TIME_RE = re.compile(r'^(\d{1,2}):(\d{2})-(\d{1,2}):(\d{2})$')


def now_in_nyc():
    """
    Current time in NYC, since every place we have is there.
    """
    return datetime.now(NYC_TZ)


def parse_days(text):
    """
    Turn 'Mo-Fr,Su' into a set of day numbers (Mo is 0).
    Ranges can wrap past Sunday, like Fr-Mo.
    Returns None if any part isn't a day we know.
    """
    days = set()
    for part in text.split(','):
        match = DAY_RE.match(part.strip())
        if not match:
            return None
        start = DAYS.index(match.group(1))
        end = DAYS.index(match.group(2)) if match.group(2) else start
        day = start
        days.add(day)
        while day != end:
            day = (day + 1) % 7
            days.add(day)
    return days


def parse_times(text):
    """
    Turn '11:00-15:00,17:00-02:00' into [(660, 900), (1020, 1560)],
    minutes after midnight. An end at or before the start runs past
    midnight, so it gets a day added. Returns None if it can't parse.
    """
    spans = []
    for part in text.split(','):
        match = TIME_RE.match(part.strip())
        if not match:
            return None
        h1, m1, h2, m2 = map(int, match.groups())
        if h1 > 24 or h2 > 24 or m1 > 59 or m2 > 59:
            return None
        start, end = h1 * 60 + m1, h2 * 60 + m2
        if start >= MINUTES_PER_DAY or end > MINUTES_PER_DAY:
            return None
        if end <= start:
            end += MINUTES_PER_DAY
        spans.append((start, end))
    return spans


def parse_rule(rule):
    """
    Split one rule like 'Mo-Fr 08:00-18:00' into (days, spans).
    No days means every day. 'off' or 'closed' means no spans.
    Returns None if it can't parse.
    """
    parts = rule.split(None, 1)
    if DAY_RE.match(parts[0].split(',')[0]):
        days = parse_days(parts[0])
        rest = parts[1].strip() if len(parts) > 1 else ''
    else:
        days = set(range(7))
        rest = rule
    if days is None or not rest:
        return None
    if rest in ('off', 'closed'):
        return days, []
    spans = parse_times(rest)
    if spans is None:
        return None
    return days, spans


def weekly_hours(opening_hours):
    """
    Build {day: [(start, end), ...]} for the week, or None if the tag
    has something we can't read. Like OSM says, a later rule replaces
    an earlier one for the days it names.
    """
    # Some tags use an en dash in ranges.
    text = opening_hours.strip().replace('\u2013', '-')
    if text == '24/7':
        return {day: [(0, MINUTES_PER_DAY)] for day in range(7)}
    week = {day: [] for day in range(7)}
    rules = [r.strip() for r in text.split(';') if r.strip()]
    if not any(not r.startswith('PH') for r in rules):
        return None
    for rule in rules:
        # Public holiday rules ('PH off') only matter on holidays, and we
        # don't track those, so skip them instead of giving up.
        if rule.startswith('PH'):
            continue
        parsed = parse_rule(rule)
        if parsed is None:
            return None
        days, spans = parsed
        for day in days:
            week[day] = spans
    return week


def is_open(opening_hours, when=None):
    """
    True if the place is open at `when` (default: now in NYC), False if
    it's closed, None if there's no tag or we can't read it.
    Late-night hours count too, so a bar open Fr 18:00-02:00 is still
    open at 1 AM on Saturday.
    """
    if not isinstance(opening_hours, str) or not opening_hours.strip():
        return None
    week = weekly_hours(opening_hours)
    if week is None:
        return None
    when = when or now_in_nyc()
    day = when.weekday()
    minute = when.hour * 60 + when.minute
    if any(start <= minute < end for start, end in week[day]):
        return True
    # Spill over from last night, like 18:00-02:00.
    yesterday = week[(day - 1) % 7]
    return any(end > MINUTES_PER_DAY and minute < end - MINUTES_PER_DAY
               for _, end in yesterday)
