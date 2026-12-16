from datetime import datetime

import pytest

import places.hours as hours

# Dec 7, 2026 is a Monday.
MON_9AM = datetime(2026, 12, 7, 9, 0, tzinfo=hours.NYC_TZ)
MON_10PM = datetime(2026, 12, 7, 22, 0, tzinfo=hours.NYC_TZ)
SAT_1_30AM = datetime(2026, 12, 12, 1, 30, tzinfo=hours.NYC_TZ)
SAT_9AM = datetime(2026, 12, 12, 9, 0, tzinfo=hours.NYC_TZ)


@pytest.mark.parametrize('tag, when, expected', [
    ('Mo-Fr 08:00-18:00', MON_9AM, True),
    ('Mo-Fr 08:00-18:00', MON_10PM, False),
    ('Mo-Fr 08:00-18:00', SAT_9AM, False),
    ('Sa,Su 08:00-18:00', SAT_9AM, True),
    ('24/7', SAT_1_30AM, True),
    ('07:00-19:00', SAT_9AM, True),
    ('Mo-Su 08:00-18:00; Mo off', MON_9AM, False),
    ('Mo-Su 08:00-18:00; Sa closed', SAT_9AM, False),
    ('Mo 07:00-08:30,08:45-12:00', MON_9AM, True),
    ('Mo 07:00-08:30,09:30-12:00', MON_9AM, False),
    ('Fr-Mo 08:00-18:00', MON_9AM, True),
    ('Mo-Fr 08:00–18:00', MON_9AM, True),
    ('Mo-Fr 08:00-18:00; PH off', MON_9AM, True),
    ('Mo-Su 00:00-24:00', MON_10PM, True),
])
def test_is_open(tag, when, expected):
    assert hours.is_open(tag, when) is expected


def test_is_open_past_midnight():
    # A Friday night bar is still open early Saturday morning.
    assert hours.is_open('Fr 18:00-02:00', SAT_1_30AM) is True
    # But a Monday night one isn't open early Saturday.
    assert hours.is_open('Mo 18:00-02:00', SAT_1_30AM) is False


@pytest.mark.parametrize('tag', [
    None, '', '   ', 'sunrise-sunset', 'Jan-Mar 09:00-17:00',
    'Mo-Fr 09:00+', 'by appointment', 'Mo-Fr 25:00-26:00',
    'Mo-Fr 09:00-17:00, Sa 10:00-14:00', 'PH off', 'Mo-Fr',
])
def test_is_open_unknown(tag):
    assert hours.is_open(tag, MON_9AM) is None


def test_is_open_defaults_to_now():
    # No `when` means now in NYC. 24/7 is open whenever this runs.
    assert hours.is_open('24/7') is True
