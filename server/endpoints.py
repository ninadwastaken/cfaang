"""
This is the file containing all of the endpoints for our flask app.
The endpoint called `endpoints` will return all available endpoints.
"""
# import os # used to get environment variables
from datetime import datetime, timezone

from argon2.exceptions import VerificationError
from flask_limiter import Limiter
from flask_limiter.util import get_remote_address

from contextlib import contextmanager
from http import HTTPStatus

from flask import Flask, request
from flask_restx import Resource, Api, fields  # Namespace
from flask_cors import CORS
import pymongo as pm

from sql_db import init_db, ph
from sql_db.transactions import (
    get_user,
    is_username_disabled,
    create_new_user,
    create_new_api_token,
    get_api_token_data,
    get_user_api_tokens,
    set_api_token_revoked_at,
)

from server.extensions import cache

import werkzeug.exceptions as wz

import states.query as sqry
import places.query as pqry
import security.security as sec
import places.meet as meet
import data.db_connect as dbc

app = Flask(__name__)

# rate limiting settings
limiter = Limiter(
    key_func=get_remote_address,
    default_limits=[],
    storage_uri="memory://",
    headers_enabled=True
)

limiter.init_app(app)

app.config["CACHE_TYPE"] = "SimpleCache"
app.config["CACHE_DEFAULT_TIMEOUT"] = 300

cache.init_app(app)

init_db(app)
CORS(app)
api = Api(app)

ENDPOINT_EP = '/endpoints'
ENDPOINT_RESP = 'Available endpoints'
HELLO_EP = '/hello'
HELLO_RESP = 'hello'
STATES_EP = '/states'
STATES_RESP = 'States:'
MESSAGE = 'Message'
PLACES_EP = '/places'
PLACES_RESP = 'Places'
MEET_EP = '/meet'
MEET_RESP = 'Spots'
HEALTH_EP = '/health'
HEALTH_RESP = 'status'
REGISTER_EP = '/register'
TOKEN_EP = '/token'
READY_EP = '/ready'
DATABASE_TIMEOUT_SECONDS = 5
DATABASE_UNAVAILABLE = (
    'Database is temporarily unavailable. Please try again.'
)

USERNAME_PASSWORD_MODEL = api.model('UserRegistration', {
    'username': fields.String(
        required=True,
        min_length=3,
        max_length=32
    ),
    'password': fields.String(
        required=True,
        min_length=12,
        max_length=128
    )
})


def flag(value):
    """
    Read a true/false query param. Missing means false.
    Raises ValueError for anything else.
    """
    if value is None:
        return False
    value = value.strip().lower()
    if value in ('true', '1', 'yes'):
        return True
    if value in ('false', '0', 'no', ''):
        return False
    raise ValueError(f'not a true/false value: {value}')


def can_read(resource):
    """
    Check whether the caller's Authorization header lets them read
    the given resource.
    """
    auth = request.headers.get('Authorization', '')
    return sec.is_permitted(resource, sec.READ, auth)


@contextmanager
def database_request():
    """Share one database time budget across all queries in a request."""
    try:
        with pm.timeout(DATABASE_TIMEOUT_SECONDS):
            yield
    except pm.errors.PyMongoError as err:
        if not (isinstance(err, pm.errors.ConnectionFailure)
                or err.timeout):
            raise
        app.logger.exception('Database request unavailable')
        raise wz.ServiceUnavailable(DATABASE_UNAVAILABLE) from None


@api.route(HELLO_EP)
class HelloWorld(Resource):
    """
    The purpose of the HelloWorld class is to have a simple test to see if the
    app is working at all.
    """
    def get(self):
        """
        A trivial endpoint to see if the server is running.
        """
        return {HELLO_RESP: 'world'}


@api.route(ENDPOINT_EP)
class Endpoints(Resource):
    """
    This class will serve as live, fetchable documentation of what endpoints
    are available in the system.
    """
    def get(self):
        """
        The `get()` method will return a sorted list of available endpoints.
        """
        if not can_read(sec.ENDPOINTS):
            raise wz.Forbidden('Not authorized')

        endpoints = sorted(
            rule.rule for rule in api.app.url_map.iter_rules()
        )
        return {"Available endpoints": endpoints}


@api.route(STATES_EP)
class States(Resource):
    """
    The get method will return a list of all states in the database.
    """
    @api.response(HTTPStatus.OK.value, 'Success')
    @api.response(HTTPStatus.SERVICE_UNAVAILABLE.value, 'Service Unavailable')
    def get(self):
        """
        The get method will return a list of all states in the database.
        """
        states = sqry.get_states()
        if states is None:
            raise wz.ServiceUnavailable('Database may be down.')
        return {STATES_RESP: states}


@api.route(PLACES_EP)
class Places(Resource):
    """
    Get NYC places, optionally filtered by category and type.
    """
    @api.doc(params={
        'category': 'One of: amenity, leisure, tourism, historic, '
                    'natural, shop',
        'type': 'Type within the category, like park or museum',
        'amenity': 'Shortcut for category=amenity&type=<value>',
        'limit': 'Max results to return (default 50, max 500)',
    })
    @api.response(HTTPStatus.OK.value, 'Success')
    @api.response(HTTPStatus.BAD_REQUEST.value, 'Bad query parameters')
    @api.response(HTTPStatus.SERVICE_UNAVAILABLE.value, 'Database unavailable')
    @limiter.limit("30 per minute")
    def get(self):
        """
        Return NYC places, like /places?category=leisure&type=park.
        """
        # check if user is authorized to read places
        if not can_read(sec.PLACES):
            raise wz.Forbidden('Not authorized')

        category = request.args.get('category')
        place_type = request.args.get('type')
        amenity = request.args.get('amenity')
        if amenity:
            category, place_type = 'amenity', amenity
        try:
            limit = int(request.args.get('limit', pqry.DEFAULT_LIMIT))
        except ValueError:
            raise wz.BadRequest('limit must be a number.')
        try:
            with database_request():
                places = pqry.get_places(category=category,
                                         place_type=place_type, limit=limit)
        except ValueError as err:
            raise wz.BadRequest(str(err))
        return {PLACES_RESP: places, 'count': len(places)}


@api.route(MEET_EP)
class Meet(Resource):
    """
    Find places to meet between two people.
    """
    @api.doc(params={
        'lat1': 'Latitude of person 1 (required)',
        'lon1': 'Longitude of person 1 (required)',
        'lat2': 'Latitude of person 2 (required)',
        'lon2': 'Longitude of person 2 (required)',
        'radius': 'Search radius around the midpoint in meters '
                  '(default 1000, max 10000)',
        'category': 'One of: amenity, leisure, tourism, historic, '
                    'natural, shop',
        'type': 'Type within the category, like cafe or park',
        'amenity': 'Shortcut for category=amenity&type=<value>',
        'limit': 'Max results to return (default 50, max 500)',
        'sort': 'fair (shortest longer trip first, default), closest '
                '(closest to the midpoint first), or total (least '
                'combined walking first)',
        'max_walk': 'Skip spots where either person walks more than this '
                    'many minutes (optional)',
        'open_now': 'true to skip spots whose listed hours say they are '
                    'closed right now (spots with no hours stay)',
    })
    @api.response(HTTPStatus.OK.value, 'Success')
    @api.response(HTTPStatus.BAD_REQUEST.value, 'Bad query parameters')
    @api.response(HTTPStatus.SERVICE_UNAVAILABLE.value, 'Database unavailable')
    @limiter.limit("30 per minute")
    def get(self):
        """
        Return spots near the midpoint of two people, like
        /meet?lat1=40.73&lon1=-73.99&lat2=40.68&lon2=-73.97&type=cafe.
        """
        # check if user is authorized to read meet
        if not can_read(sec.MEET):
            raise wz.Forbidden('Not authorized')

        try:
            lat1 = float(request.args['lat1'])
            lon1 = float(request.args['lon1'])
            lat2 = float(request.args['lat2'])
            lon2 = float(request.args['lon2'])
            radius = float(request.args.get('radius',
                                            pqry.DEFAULT_RADIUS_M))
            limit = int(request.args.get('limit', pqry.DEFAULT_LIMIT))
            max_walk = request.args.get('max_walk')
            if max_walk is not None:
                max_walk = float(max_walk)
            open_now = flag(request.args.get('open_now'))
        except KeyError:
            raise wz.BadRequest('lat1, lon1, lat2, and lon2 are required.')
        except ValueError:
            raise wz.BadRequest('Coordinates, radius, limit, and max_walk '
                                'must be numbers, and open_now must be '
                                'true or false.')
        category = request.args.get('category')
        place_type = request.args.get('type')
        amenity = request.args.get('amenity')
        # Same shortcut /places takes, so both endpoints read the same.
        if amenity:
            category, place_type = 'amenity', amenity
        if place_type and not category:
            category = 'amenity'
        try:
            with database_request():
                result = meet.find_spots(
                    (lat1, lon1), (lat2, lon2), radius=radius,
                    category=category, place_type=place_type, limit=limit,
                    sort=request.args.get('sort', 'fair'),
                    max_walk=max_walk, open_now=open_now)
        except ValueError as err:
            raise wz.BadRequest(str(err))
        return {'midpoint': result['midpoint'],
                'radius': result['radius'],
                MEET_RESP: result['spots'],
                'count': len(result['spots'])}


@api.route(HEALTH_EP)
class Health(Resource):
    """
    A simple health check to confirm the server is up.
    """
    def get(self):
        """
        Returns ok if the server is running.
        """
        return {HEALTH_RESP: 'ok'}


# user management endpoints
@api.route(REGISTER_EP)
class Register(Resource):
    '''
    Register (create) new users.
    '''
    @api.expect(USERNAME_PASSWORD_MODEL, validate=True)
    @api.response(HTTPStatus.CREATED.value, 'User created')
    @api.response(HTTPStatus.BAD_REQUEST.value, 'Invalid request')
    @api.response(HTTPStatus.CONFLICT.value, 'Username already exists')
    @api.response(HTTPStatus.INTERNAL_SERVER_ERROR.value,
                  'User creation failed')
    @limiter.limit("3 per hour")
    def post(self):
        data = request.get_json()

        username = data['username']
        password = data['password']

        if is_username_disabled(username):
            raise wz.BadRequest('This username is unavailable.')

        existing_user = get_user(username)

        if existing_user:
            raise wz.Conflict('Username already exists.')

        password_hash = ph.hash(password)

        new_user = create_new_user(username, password_hash)

        if not new_user:
            return (
                {'message': 'Failed to create user.'},
                HTTPStatus.INTERNAL_SERVER_ERROR
            )

        return {
            'message': 'User created successfully.'
        }, HTTPStatus.CREATED


# authentication endpoints
@api.route(TOKEN_EP)
class Token(Resource):
    """
    Authenticate users and manage API tokens.
    """
    @api.response(HTTPStatus.CREATED.value, 'Token created')
    @api.response(HTTPStatus.UNAUTHORIZED.value, 'Invalid credentials')
    @api.response(HTTPStatus.BAD_REQUEST.value, 'Invalid request')
    @api.response(HTTPStatus.INTERNAL_SERVER_ERROR.value,
                  'Token creation failed')
    @limiter.limit("5 per minute; 20 per hour")
    def post(self):
        # authenticate a user and create an api token
        data = request.get_json(silent=True) or {}

        username = data.get("username")
        password = data.get("password")
        name = data.get("name", "generic_token")

        if not username or not password:
            raise wz.BadRequest('Username and password required.')

        if (not isinstance(name, str)
                or not name.strip()
                or len(name.strip()) > 64):
            raise wz.BadRequest('Token name must be 1–64 characters.')

        user = get_user(username)

        if not user:
            raise wz.Unauthorized('Invalid credentials.')

        try:
            ph.verify(user.password, password)
        except VerificationError:
            raise wz.Unauthorized('Invalid credentials.')

        # auth good, make token
        new_token_data = create_new_api_token(user.uid, name)

        if not new_token_data:
            return (
                {'message': 'Failed to create token.'},
                HTTPStatus.INTERNAL_SERVER_ERROR
            )

        # return vals
        return {
            'access_token': new_token_data["token"],
            'token_type': 'Bearer',
            'expires_at': new_token_data["expires"].isoformat() + 'Z'
        }, HTTPStatus.CREATED

    # helper function to get api token
    # used for checking (GET) and revoking (DELETE) tokens
    def strip_token_from_header(self):
        auth = request.headers.get('Authorization', '')

        if not auth.startswith('Bearer '):
            raise wz.Unauthorized('Bearer token required.')

        token = auth.removeprefix('Bearer ').strip()

        if not token:
            raise wz.Unauthorized('Invalid token.')

        return token

    @api.response(HTTPStatus.OK.value, 'Token status')
    @api.response(HTTPStatus.UNAUTHORIZED.value, 'Invalid token')
    @limiter.limit("10 per minute")
    def get(self):
        # Extract current bearer token
        auth = request.headers.get('Authorization', '')

        if not auth.startswith('Bearer '):
            raise wz.Unauthorized('Bearer token required.')

        current_token = auth.removeprefix('Bearer ').strip()

        if not current_token:
            raise wz.Unauthorized('Invalid token.')

        # Authenticate current token
        api_token_data = get_api_token_data(current_token)

        if not api_token_data:
            raise wz.Unauthorized('Invalid token.')

        now = datetime.now(timezone.utc)

        if api_token_data["revoked_at"] is not None:
            raise wz.Unauthorized('Token revoked.')

        if api_token_data["expires_at"].replace(tzinfo=timezone.utc) <= now:
            raise wz.Unauthorized('Token expired.')

        # Retrieve all tokens belonging to this user
        tokens = get_user_api_tokens(api_token_data["uid"])

        token_list = []

        for token in tokens:
            expires_at = token.expires_at.replace(tzinfo=timezone.utc)

            if token.revoked_at:
                status = 'revoked'
            elif expires_at <= now:
                status = 'expired'
            else:
                status = 'active'

            token_list.append({
                'tid': token.tid,
                'name': token.name,
                'status': status,
                'created_at': token.created_at.isoformat(),
                'expires_at': token.expires_at.isoformat(),
                'revoked_at': (
                    token.revoked_at.isoformat()
                    if token.revoked_at else None
                )
            })

        return {'tokens': token_list}, HTTPStatus.OK

    @api.response(HTTPStatus.OK.value, 'Token status')
    @api.response(HTTPStatus.UNAUTHORIZED.value, 'Invalid token')
    @api.response(HTTPStatus.INTERNAL_SERVER_ERROR.value,
                  'Token revocation failed')
    @limiter.limit("5 per minute; 20 per hour")
    def delete(self):
        stripped_token = self.strip_token_from_header()
        api_token_data = get_api_token_data(stripped_token)

        if not api_token_data:
            return {'message': 'Invalid token.'}, HTTPStatus.UNAUTHORIZED

        if api_token_data["revoked_at"] is not None:
            return {'message': 'Token already revoked.'}, HTTPStatus.OK

        revoked_time = set_api_token_revoked_at(stripped_token)

        if not revoked_time:
            return (
                {'message': 'Failed to revoke token.'},
                HTTPStatus.INTERNAL_SERVER_ERROR
            )

        return {
            'message': 'Token revoked successfully.',
            'revoked_at': revoked_time.isoformat()
        }, HTTPStatus.OK


@api.route(READY_EP)
class Ready(Resource):
    """Check MongoDB connectivity independently of Flask liveness."""

    @api.response(HTTPStatus.OK.value, 'MongoDB reachable')
    @api.response(HTTPStatus.SERVICE_UNAVAILABLE.value, 'Database unavailable')
    def get(self):
        """Ping MongoDB with a five-second database time budget."""
        if not dbc.is_db_up():
            raise wz.ServiceUnavailable(DATABASE_UNAVAILABLE)
        return {HEALTH_RESP: 'ok'}
