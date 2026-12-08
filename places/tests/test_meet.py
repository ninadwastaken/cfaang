from datetime import datetime
from unittest.mock import patch

import pytest

import places.hours as hours
import places.meet as meet

WSP = (40.7308, -73.9973)       # Washington Square Park
BARCLAYS = (40.6826, -73.9754)  # Barclays Center


def fake_place(name, lat, lon, osm_type='node', **tags):
    return {'osm_type': osm_type,
            'geometry': {'type': 'Point', 'coordinates': [lon, lat]},
            'properties': {'name': name, **tags}}


def test_distance_same_point():
    assert meet.distance_m(WSP, WSP) == 0


def test_distance_wsp_to_barclays():
    # About 5.6 km as the crow flies.
    assert meet.distance_m(WSP, BARCLAYS) == pytest.approx(5600, rel=0.05)


def test_midpoint():
    assert meet.midpoint((40, -74), (42, -72)) == (41, -73)


def test_find_spots_searches_midpoint():
    with patch('places.query.get_places_near', return_value=[]) as near:
        result = meet.find_spots(WSP, BARCLAYS, category='amenity',
                                 place_type='cafe')
    mid = meet.midpoint(WSP, BARCLAYS)
    # Nothing found, so it widens all the way to the max radius.
    near.assert_called_with(mid[0], mid[1], radius=10000,
                            category='amenity', place_type='cafe',
                            limit=500)
    assert result['midpoint'] == {'lat': mid[0], 'lon': mid[1]}
    assert result['spots'] == []


def test_find_spots_adds_distances_and_sorts():
    near_wsp = fake_place('Near WSP', 40.73, -73.997)
    in_middle = fake_place('Middle', 40.7067, -73.9863)
    with patch('places.query.get_places_near',
               return_value=[near_wsp, in_middle]):
        spots = meet.find_spots(WSP, BARCLAYS, sort='closest')['spots']
    assert [s['name'] for s in spots] == ['Middle', 'Near WSP']
    middle = spots[0]
    assert middle['dist_1'] == round(meet.distance_m(WSP, (40.7067,
                                                           -73.9863)))
    assert middle['lat'] == 40.7067
    assert middle['lon'] == -73.9863


def test_fairness_gap():
    assert meet.fairness_gap({'dist_1': 1200, 'dist_2': 800}) == 400
    assert meet.fairness_gap({'dist_1': 500, 'dist_2': 500}) == 0


def test_walk_minutes():
    assert meet.walk_minutes(0) == 0
    # 800 m straight line is about 1040 m of streets, so 13 minutes.
    assert meet.walk_minutes(800) == 13


def test_find_spots_adds_walk_minutes():
    spot = fake_place('Middle', 40.7067, -73.9863)
    with patch('places.query.get_places_near', return_value=[spot]):
        found = meet.find_spots(WSP, BARCLAYS)['spots'][0]
    assert found['walk_min_1'] == meet.walk_minutes(found['dist_1'])
    assert found['walk_min_2'] == meet.walk_minutes(found['dist_2'])


def test_find_spots_fair_sort():
    # One spot is right at the midpoint, the other is about 1 km north,
    # closer to person 1. The fair sort should put the even one first.
    even = fake_place('Even', 40.7067, -73.9863)
    lopsided = fake_place('Lopsided', 40.7067 + 0.009, -73.9863)
    with patch('places.query.get_places_near',
               return_value=[lopsided, even] * 3):
        spots = meet.find_spots(WSP, BARCLAYS)['spots']
    assert spots[0]['name'] == 'Even'
    assert spots[0]['gap'] < spots[-1]['gap']


def test_find_spots_fair_sort_prefers_near_over_far_even():
    # Far is about 7.5 km from both people (gap ~1 m). Near is next to
    # the midpoint, about 2.8 km from each (gap ~80 m). Near should win.
    near = fake_place('Near', 40.7071, -73.9864)
    far = fake_place('Far', 40.6862, -74.0648)
    with patch('places.query.get_places_near',
               return_value=[far, near] * 3):
        spots = meet.find_spots(WSP, BARCLAYS)['spots']
    assert spots[0]['name'] == 'Near'
    assert spots[0]['gap'] > spots[-1]['gap']


def limited_candidates(places):
    """Model Mongo's nearest-first cursor respecting the retrieval limit."""
    def search(*args, limit, **kwargs):
        return places[:max(1, min(limit, 500))]
    return search


def test_result_limit_applies_after_fair_ranking():
    # The north spot is closer to the midpoint, but farther from the
    # southern person. The east spot gives the shorter longest trip.
    candidates = [fake_place('North', 40.705, -74),
                  fake_place('East', 40.7, -73.99)]
    with patch('places.query.get_places_near',
               side_effect=limited_candidates(candidates)):
        result = meet.find_spots((40.68, -74), (40.72, -74), limit=1)
    assert [spot['name'] for spot in result['spots']] == ['East']


@pytest.mark.parametrize('sort', ['fair', 'closest'])
def test_result_limit_applies_after_deduplication(sort):
    candidates = [fake_place('Park', 40.7, -74),
                  fake_place('Park', 40.7001, -74, osm_type='way'),
                  fake_place('Cafe', 40.701, -74)]
    with patch('places.query.get_places_near',
               side_effect=limited_candidates(candidates)):
        result = meet.find_spots((40.68, -74), (40.72, -74),
                                 limit=2, sort=sort)
    assert [spot['name'] for spot in result['spots']] == ['Park', 'Cafe']


@pytest.mark.parametrize('sort', ['fair', 'closest'])
def test_result_limit_does_not_change_search_radius_or_ranking(sort):
    candidates = [fake_place(f'Place {n}', 40.7 + n * 0.001, -74)
                  for n in range(5)]
    with patch('places.query.get_places_near',
               side_effect=limited_candidates(candidates)):
        small = meet.find_spots((40.68, -74), (40.72, -74),
                                limit=1, sort=sort)
        large = meet.find_spots((40.68, -74), (40.72, -74),
                                limit=5, sort=sort)
    assert small['radius'] == large['radius'] == 1000
    assert small['spots'] == large['spots'][:1]


@pytest.mark.parametrize('limit, expected', [
    (-1, 1), (0, 1), (2, 2), (99999, 500),
])
def test_result_limit_is_clamped(limit, expected):
    candidates = [fake_place(f'Place {n}', 40.7, -74) for n in range(501)]
    with patch('places.query.get_places_near',
               side_effect=limited_candidates(candidates)):
        result = meet.find_spots(WSP, BARCLAYS, limit=limit)
    assert len(result['spots']) == expected


def test_find_spots_widens_when_few_results():
    one = [fake_place('Only one', 40.7067, -73.9863)]
    with patch('places.query.get_places_near', return_value=one) as near:
        result = meet.find_spots(WSP, BARCLAYS, radius=1000)
    radii = [call.kwargs['radius'] for call in near.call_args_list]
    assert radii == [1000, 2000, 4000, 8000, 10000]
    assert result['radius'] == 10000


def test_find_spots_no_widen_when_enough():
    five = [fake_place(f'Spot {n}', 40.7067, -73.9863) for n in range(5)]
    with patch('places.query.get_places_near', return_value=five) as near:
        result = meet.find_spots(WSP, BARCLAYS, radius=1000)
    assert near.call_count == 1
    assert result['radius'] == 1000


def test_find_spots_no_widen_when_candidate_pool_full():
    # 500 candidates fill the retrieval pool, even if duplicates leave
    # only four spots. Widening would return the same closest candidates.
    park_point = fake_place('Park', 40.7067, -73.9863)
    park_area = fake_place('Park', 40.7067, -73.9863, osm_type='way')
    others = [fake_place(f'Spot {n}', 40.7067, -73.9863) for n in range(3)]
    candidates = [park_point] + [park_area] * 496 + others
    with patch('places.query.get_places_near',
               return_value=candidates) as near:
        result = meet.find_spots(WSP, BARCLAYS, radius=1000, limit=5)
    assert near.call_count == 1
    assert result['radius'] == 1000
    assert len(result['spots']) == 4


def test_find_spots_limit_over_max_still_widens():
    # limit=1000 gets capped to 500, so 3 places is not a full search.
    three = [fake_place(f'Spot {n}', 40.7067, -73.9863) for n in range(3)]
    with patch('places.query.get_places_near', return_value=three) as near:
        meet.find_spots(WSP, BARCLAYS, radius=1000, limit=1000)
    assert near.call_count == 5


def test_find_spots_widens_when_duplicates_leave_too_few():
    # 5 places come back, but one park is listed twice, so there are
    # only 4 real spots. It should widen instead of stopping.
    park_point = fake_place('Fort Greene Park', 40.6913, -73.9754)
    park_area = fake_place('Fort Greene Park', 40.6917, -73.9752,
                           osm_type='way')
    others = [fake_place(f'Spot {n}', 40.7067, -73.9863) for n in range(3)]
    more = [fake_place(f'More {n}', 40.7067, -73.9863) for n in range(2)]
    first = [park_point, park_area] + others
    with patch('places.query.get_places_near',
               side_effect=[first, first + more]) as near:
        result = meet.find_spots(WSP, BARCLAYS, radius=1000)
    assert near.call_count == 2
    assert result['radius'] == 2000
    assert len(result['spots']) == 6


def test_find_spots_total_sort():
    # Middle sits on the straight line between the two people.
    # Off Path is out in Williamsburg, so both have to walk farther.
    off_path = fake_place('Off Path', 40.7081, -73.9571)
    middle = fake_place('Middle', 40.7067, -73.9863)
    with patch('places.query.get_places_near',
               return_value=[off_path, middle]):
        spots = meet.find_spots(WSP, BARCLAYS, sort='total')['spots']
    assert [s['name'] for s in spots] == ['Middle', 'Off Path']
    totals = [s['dist_1'] + s['dist_2'] for s in spots]
    assert totals == sorted(totals)


def test_total_sort_breaks_ties_by_gap():
    # Same combined distance, so the more even split wins.
    even = {'dist_1': 1000, 'dist_2': 1000, 'gap': 0}
    lopsided = {'dist_1': 1500, 'dist_2': 500, 'gap': 1000}
    spots = [lopsided, even]
    meet.sort_spots(spots, 'total')
    assert spots == [even, lopsided]


def test_find_spots_bad_sort():
    with pytest.raises(ValueError):
        meet.find_spots(WSP, BARCLAYS, sort='random')


def test_find_spots_drops_duplicates():
    # Same park listed twice, about 50 m apart.
    park_point = fake_place('Fort Greene Park', 40.6913, -73.9754)
    park_area = fake_place('fort greene park ', 40.6917, -73.9752,
                           osm_type='way')
    with patch('places.query.get_places_near',
               return_value=[park_point, park_area]):
        spots = meet.find_spots(WSP, BARCLAYS)['spots']
    assert len(spots) == 1


def test_find_spots_keeps_same_name_far_apart():
    # Two Starbucks a few km apart are different places.
    cafe_1 = fake_place('Starbucks', 40.7067, -73.9863)
    cafe_2 = fake_place('Starbucks', 40.7300, -73.9970)
    with patch('places.query.get_places_near',
               return_value=[cafe_1, cafe_2]):
        spots = meet.find_spots(WSP, BARCLAYS)['spots']
    assert len(spots) == 2


def test_find_spots_keeps_nearby_chain_branches():
    # Two Starbucks points about 150 m apart are separate branches.
    cafe_1 = fake_place('Starbucks', 40.7549, -73.9840)
    cafe_2 = fake_place('Starbucks', 40.7562, -73.9835)
    with patch('places.query.get_places_near',
               return_value=[cafe_1, cafe_2]):
        spots = meet.find_spots(WSP, BARCLAYS)['spots']
    assert len(spots) == 2


def test_find_spots_keeps_different_addresses():
    # A point and an area close together, but at different addresses.
    cafe = fake_place('Starbucks', 40.7549, -73.9840,
                      **{'addr:housenumber': '1500',
                         'addr:street': 'Broadway'})
    building = fake_place('Starbucks', 40.7553, -73.9838, osm_type='way',
                          **{'addr:housenumber': '1540',
                             'addr:street': 'Broadway'})
    with patch('places.query.get_places_near',
               return_value=[cafe, building]):
        spots = meet.find_spots(WSP, BARCLAYS)['spots']
    assert len(spots) == 2


def test_find_spots_drops_same_address_listed_twice():
    cafe = fake_place('Starbucks', 40.7549, -73.9840,
                      **{'addr:housenumber': '1500',
                         'addr:street': 'Broadway'})
    building = fake_place('Starbucks', 40.7551, -73.9839, osm_type='way',
                          **{'addr:housenumber': '1500',
                             'addr:street': 'broadway '})
    with patch('places.query.get_places_near',
               return_value=[cafe, building]):
        spots = meet.find_spots(WSP, BARCLAYS)['spots']
    assert len(spots) == 1


def test_check_point_ok():
    meet.check_point(WSP, 'person 1')


@pytest.mark.parametrize('point', [(91, -73.99), (40.73, -181),
                                   (float('nan'), -73.99)])
def test_check_point_bad(point):
    with pytest.raises(ValueError):
        meet.check_point(point, 'person 1')


def test_find_spots_bad_person_with_ok_midpoint():
    # lat 100 and lat -20 average out to 40, which looks like NYC.
    # It should still fail, and never hit the database.
    with patch('places.query.get_places_near') as near:
        with pytest.raises(ValueError, match='person 1'):
            meet.find_spots((100, -73.99), (-20, -73.97))
    near.assert_not_called()


@pytest.mark.parametrize('point', [
    (40.5795, -74.1502),  # Staten Island Mall
    (40.8448, -73.8648),  # Bronx Zoo
    (40.6413, -73.7781),  # JFK Airport
])
def test_in_nyc_all_boroughs(point):
    assert meet.in_nyc(point)


def test_in_nyc_box_includes_jersey_city():
    # The box is a rectangle, so it can't follow the Hudson.
    # Jersey City gets through, which is fine since it still
    # gets Manhattan results.
    assert meet.in_nyc((40.7178, -74.0431))


@pytest.mark.parametrize('point', [
    (41.8781, -87.6298),  # Chicago
    (40.7357, -73.5000),  # Long Island, past the Queens border
    (41.0340, -73.7629),  # White Plains
])
def test_check_point_outside_nyc(point):
    with pytest.raises(ValueError, match='outside NYC'):
        meet.check_point(point, 'person 2')


def test_find_spots_outside_nyc_skips_db():
    chicago = (41.8781, -87.6298)
    with patch('places.query.get_places_near') as near:
        with pytest.raises(ValueError, match='person 2 is outside NYC'):
            meet.find_spots(WSP, chicago)
    near.assert_not_called()


def test_find_spots_max_walk_drops_long_walks():
    # Middle is about 46 minutes from each person. Near WSP is a
    # short walk for person 1 but over an hour for person 2.
    middle = fake_place('Middle', 40.7067, -73.9863)
    near_wsp = fake_place('Near WSP', 40.73, -73.997)
    with patch('places.query.get_places_near',
               return_value=[middle, near_wsp]):
        spots = meet.find_spots(WSP, BARCLAYS, max_walk=60)['spots']
    assert [s['name'] for s in spots] == ['Middle']
    assert all(max(s['walk_min_1'], s['walk_min_2']) <= 60 for s in spots)


def test_find_spots_max_walk_none_keeps_all():
    middle = fake_place('Middle', 40.7067, -73.9863)
    near_wsp = fake_place('Near WSP', 40.73, -73.997)
    with patch('places.query.get_places_near',
               return_value=[middle, near_wsp]):
        spots = meet.find_spots(WSP, BARCLAYS)['spots']
    assert len(spots) == 2


def test_find_spots_max_walk_widens_when_too_few():
    # 5 places come back, but only 1 is a short enough walk,
    # so it should keep widening, but only as far as anyone can walk.
    middle = [fake_place('Middle', 40.7067, -73.9863)]
    far = [fake_place(f'Far {n}', 40.73, -73.997) for n in range(4)]
    with patch('places.query.get_places_near',
               return_value=middle + far) as near:
        result = meet.find_spots(WSP, BARCLAYS, radius=1000, max_walk=60)
    # 1000, 2000, then capped at the walk reach.
    assert near.call_count == 3
    assert result['radius'] == pytest.approx(meet.walk_reach_m(60))


def test_walk_reach_m_matches_walk_minutes():
    # A spot right at the reach still rounds to max_walk minutes.
    assert meet.walk_minutes(meet.walk_reach_m(20) - 1) == 20
    assert meet.walk_minutes(meet.walk_reach_m(20) + 1) == 21


def test_find_spots_max_walk_caps_search_radius():
    with patch('places.query.get_places_near', return_value=[]) as near:
        result = meet.find_spots(WSP, BARCLAYS, radius=1000, max_walk=50)
    reach = meet.walk_reach_m(50)
    assert result['radius'] == pytest.approx(reach)
    for call in near.call_args_list:
        assert call.kwargs['radius'] <= reach


def test_find_spots_max_walk_caps_starting_radius():
    with patch('places.query.get_places_near', return_value=[]) as near:
        meet.find_spots(WSP, BARCLAYS, radius=5000, max_walk=50)
    assert near.call_count == 1
    assert near.call_args.kwargs['radius'] == pytest.approx(
        meet.walk_reach_m(50))


@pytest.mark.parametrize('max_walk', [0, -5, float('nan')])
def test_find_spots_bad_max_walk(max_walk):
    with patch('places.query.get_places_near') as near:
        with pytest.raises(ValueError, match='max_walk'):
            meet.find_spots(WSP, BARCLAYS, max_walk=max_walk)
    near.assert_not_called()


def test_find_spots_too_far_apart_for_max_walk():
    # WSP to Barclays is about 5.6 km. 15 minutes each way covers
    # under 2 km, so no spot can work.
    with patch('places.query.get_places_near') as near:
        with pytest.raises(ValueError, match='too far apart'):
            meet.find_spots(WSP, BARCLAYS, max_walk=15)
    near.assert_not_called()


def test_find_spots_close_enough_for_max_walk():
    # 60 minutes each way is plenty for WSP to Barclays.
    with patch('places.query.get_places_near', return_value=[]) as near:
        meet.find_spots(WSP, BARCLAYS, max_walk=60)
    near.assert_called()


OPEN_CHECK = datetime(2026, 12, 7, 9, 0, tzinfo=hours.NYC_TZ)  # Mon 9 AM


def hours_places():
    return [
        fake_place('Open Cafe', 40.7067, -73.9863,
                   opening_hours='Mo-Fr 08:00-18:00'),
        fake_place('Closed Cafe', 40.7068, -73.9863,
                   opening_hours='Sa-Su 08:00-18:00'),
        fake_place('No Hours Cafe', 40.7069, -73.9863),
    ]


def test_find_spots_marks_open_now():
    with patch('places.query.get_places_near', return_value=hours_places()):
        spots = meet.find_spots(WSP, BARCLAYS, when=OPEN_CHECK)['spots']
    status = {s['name']: s['open_now'] for s in spots}
    assert status == {'Open Cafe': True, 'Closed Cafe': False,
                      'No Hours Cafe': None}


def test_find_spots_open_now_drops_closed():
    with patch('places.query.get_places_near', return_value=hours_places()):
        spots = meet.find_spots(WSP, BARCLAYS, open_now=True,
                                when=OPEN_CHECK)['spots']
    assert {s['name'] for s in spots} == {'Open Cafe', 'No Hours Cafe'}


def test_find_spots_open_now_widens_past_closed_spots():
    # Five spots nearby, but all closed, so the search should keep going.
    closed = [fake_place(f'Closed {n}', 40.7067, -73.9863 + n * 0.001,
                         opening_hours='Sa-Su 08:00-18:00')
              for n in range(5)]
    with patch('places.query.get_places_near', return_value=closed) as near:
        meet.find_spots(WSP, BARCLAYS, radius=1000, open_now=True,
                        when=OPEN_CHECK)
    assert near.call_args.kwargs['radius'] == 10000
