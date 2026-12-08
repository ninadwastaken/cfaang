"""Places import index tests; no running MongoDB is needed."""
from unittest.mock import MagicMock, call

import pytest
from pymongo.errors import OperationFailure

from data.places.load import fetch_places, replace_places


@pytest.mark.parametrize('payload', [None, [], 'unavailable', 42, True])
def test_fetch_places_rejects_non_object_json(monkeypatch, payload):
    response = MagicMock()
    response.json.return_value = payload
    monkeypatch.setattr('data.places.load.requests.post',
                        MagicMock(return_value=response))

    with pytest.raises(SystemExit, match='database records were not changed'):
        fetch_places('https://example.test/overpass', 'query')


def test_fetch_places_accepts_object_with_elements(monkeypatch):
    payload = {'elements': [{'type': 'node', 'id': 123}]}
    response = MagicMock()
    response.json.return_value = payload
    monkeypatch.setattr('data.places.load.requests.post',
                        MagicMock(return_value=response))

    assert fetch_places('https://example.test/overpass', 'query') == payload


@pytest.fixture
def collections():
    db = MagicMock()
    live = MagicMock()
    staging = MagicMock()
    live.index_information.return_value = {
        '_id_': {'key': [('_id', 1)]},
    }
    db.__getitem__.side_effect = (
        lambda name: live if name == 'places' else staging
    )
    return db, live, staging


@pytest.fixture
def documents():
    return [{
        'osm_id': 1,
        'type': 'Feature',
        'geometry': {
            'type': 'Point',
            'coordinates': [-73.9857, 40.7484],
        },
        'properties': {'amenity': 'cafe'},
    }]


def test_geospatial_index_created_before_replacing_places(
        collections, documents):
    db, live, staging = collections

    result = replace_places(db, documents)

    staging.assert_has_calls([
        call.insert_many(documents),
        call.create_index([('geometry', '2dsphere')]),
        call.rename('places', dropTarget=True),
    ])
    assert result is staging.insert_many.return_value
    live.create_index.assert_not_called()


def test_index_failure_does_not_replace_live_places(collections, documents):
    db, live, staging = collections
    staging.create_index.side_effect = OperationFailure('Index build failed')

    with pytest.raises(OperationFailure, match='Index build failed'):
        replace_places(db, documents)

    staging.rename.assert_not_called()
    live.drop.assert_not_called()
    staging_name = db.__getitem__.call_args_list[0].args[0]
    assert staging_name.startswith('places_import_')
    db.drop_collection.assert_called_once_with(staging_name)
