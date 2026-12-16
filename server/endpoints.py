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
    is_reachable,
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

# Declares the Bearer token header so Swagger UI shows an "Authorize"
# button and sends "Authorization: Bearer <token>" on protected calls.
AUTHORIZATIONS = {
    'Bearer': {
        'type': 'apiKey',
        'in': 'header',
        'name': 'Authorization',
        'description': (
            'API token from POST /token. Enter it exactly as: '
            'Bearer <access_token>'
        ),
    }
}

api = Api(
    app,
    title='NYC Places API',
    description=(
        'Find NYC places and meeting spots between two people. '
        'Protected endpoints take an "Authorization: Bearer <token>" '
        'header; get a token by registering (POST /register) and then '
        'logging in (POST /token). Rate-limited endpoints return '
        '429 Too Many Requests when the limit is exceeded and include '
        'X-RateLimit-* headers in their responses.'
    ),
    authorizations=AUTHORIZATIONS,
)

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
MARIA_HEALTH_EP = '/maria-health'
DATABASE_TIMEOUT_SECONDS = 5
DATABASE_UNAVAILABLE = (
    'Database is temporarily unavailable. Please try again.'
)

USERNAME_PASSWORD_MODEL = api.model('UserRegistration', {
    'username': fields.String(
        required=True,
        min_length=3,
        max_length=64,
        description='Desired username (3-64 characters). Must be unique.',
        example='alice'
    ),
    'password': fields.String(
        required=True,
        min_length=12,
        max_length=128,
        description='Account password (12-128 characters). Stored hashed.',
        example='correct-horse-battery'
    )
})

TOKEN_REQUEST_MODEL = api.model('TokenRequest', {
    'username': fields.String(
        required=True,
        description='Username of an existing account.',
        example='alice'
    ),
    'password': fields.String(
        required=True,
        description='Password for that account.',
        example='correct-horse-battery'
    ),
    'name': fields.String(
        required=False,
        default='generic_token',
        description=(
            'Optional label for the token (1-64 characters, not blank). '
            'Defaults to "generic_token".'
        ),
        example='my-laptop'
    )
})

PLACE_CATEGORIES = [
    'amenity', 'leisure', 'tourism', 'historic', 'natural', 'shop'
]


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
    @api.doc(description=(
        'A trivial smoke test. Returns a fixed JSON greeting so you can '
        'confirm the app is reachable. Takes no parameters, no request '
        'body, and no special headers. No authentication required.'
    ))
    @api.response(HTTPStatus.OK.value,
                  'Success. Returns {"hello": "world"}.')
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
    @api.doc(
        security='Bearer',
        description=(
            'Returns a sorted list of every URL rule registered in the '
            'app, which acts as live documentation of what is available. '
            'Takes no query parameters and no request body. '
            'Headers: "Authorization: Bearer <token>" - required if the '
            'caller must be permitted to read this resource (see '
            'security settings); otherwise the request is rejected '
            'with 403.'
        )
    )
    @api.response(HTTPStatus.OK.value,
                  'Success. Returns {"Available endpoints": [...]}.')
    @api.response(HTTPStatus.FORBIDDEN.value,
                  'Caller is not authorized to read this resource.')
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
    @api.doc(description=(
        'Returns every state stored in the database under the "States:" '
        'key. Takes no query parameters and no request body. '
        'No authentication or special headers required. '
        'Responds with 503 if the database cannot be reached.'
    ))
    @api.response(HTTPStatus.OK.value,
                  'Success. Returns {"States:": [...]}.')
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
    @api.doc(
        security='Bearer',
        description=(
            'Returns NYC places from the database, optionally filtered '
            'by category and type (for example '
            '/places?category=leisure&type=park). With no filters, '
            'returns places up to the limit. '
            'Takes no request body. '
            'Headers: "Authorization: Bearer <token>" - required if the '
            'caller must be permitted to read places (otherwise 403). '
            'Rate limit: 30 requests per minute per IP. '
            'Response: {"Places": [...], "count": <number returned>}.'
        ),
        params={
            'category': {
                'description': 'Place category to filter by.',
                'in': 'query',
                'type': 'string',
                'enum': PLACE_CATEGORIES,
            },
            'type': {
                'description': (
                    'Type within the category, like park or museum.'
                ),
                'in': 'query',
                'type': 'string',
            },
            'amenity': {
                'description': (
                    'Shortcut for category=amenity&type=<value>. '
                    'Overrides category and type if given.'
                ),
                'in': 'query',
                'type': 'string',
            },
            'limit': {
                'description': 'Max results to return (max 500).',
                'in': 'query',
                'type': 'integer',
                'default': 50,
            },
        }
    )
    @api.response(HTTPStatus.OK.value, 'Success')
    @api.response(HTTPStatus.BAD_REQUEST.value,
                  'Bad query parameters (e.g. limit is not a number, or '
                  'an invalid category/type/limit value).')
    @api.response(HTTPStatus.FORBIDDEN.value,
                  'Caller is not authorized to read places.')
    @api.response(HTTPStatus.TOO_MANY_REQUESTS.value,
                  'Rate limit exceeded (30 per minute).')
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
    @api.doc(
        security='Bearer',
        description=(
            'Finds places to meet between two people. Computes the '
            'midpoint of the two locations, searches within the given '
            'radius of it, and ranks the spots by the chosen sort order. '
            'Example: /meet?lat1=40.73&lon1=-73.99&lat2=40.68&lon2=-73.97'
            '&type=cafe. '
            'Takes no request body. '
            'Headers: "Authorization: Bearer <token>" - required if the '
            'caller must be permitted to read meet (otherwise 403). '
            'Rate limit: 30 requests per minute per IP. '
            'Response: {"midpoint": ..., "radius": ..., "Spots": [...], '
            '"count": <number returned>}. '
            'If type is given without a category, category defaults to '
            '"amenity".'
        ),
        params={
            'lat1': {
                'description': 'Latitude of person 1.',
                'in': 'query',
                'type': 'number',
                'required': True,
            },
            'lon1': {
                'description': 'Longitude of person 1.',
                'in': 'query',
                'type': 'number',
                'required': True,
            },
            'lat2': {
                'description': 'Latitude of person 2.',
                'in': 'query',
                'type': 'number',
                'required': True,
            },
            'lon2': {
                'description': 'Longitude of person 2.',
                'in': 'query',
                'type': 'number',
                'required': True,
            },
            'radius': {
                'description': (
                    'Search radius around the midpoint in meters '
                    '(max 10000).'
                ),
                'in': 'query',
                'type': 'number',
                'default': 1000,
            },
            'category': {
                'description': 'Place category to filter by.',
                'in': 'query',
                'type': 'string',
                'enum': PLACE_CATEGORIES,
            },
            'type': {
                'description': (
                    'Type within the category, like cafe or park.'
                ),
                'in': 'query',
                'type': 'string',
            },
            'amenity': {
                'description': (
                    'Shortcut for category=amenity&type=<value>. '
                    'Overrides category and type if given.'
                ),
                'in': 'query',
                'type': 'string',
            },
            'limit': {
                'description': 'Max results to return (max 500).',
                'in': 'query',
                'type': 'integer',
                'default': 50,
            },
            'sort': {
                'description': (
                    'Sort order. fair = shortest longer trip first; '
                    'closest = closest to the midpoint first; '
                    'total = least combined walking first.'
                ),
                'in': 'query',
                'type': 'string',
                'enum': ['fair', 'closest', 'total'],
                'default': 'fair',
            },
            'max_walk': {
                'description': (
                    'Skip spots where either person walks more than this '
                    'many minutes (optional).'
                ),
                'in': 'query',
                'type': 'number',
            },
            'open_now': {
                'description': (
                    'true to skip spots whose listed hours say they are '
                    'closed right now (spots with no hours stay). '
                    'Accepts true/1/yes or false/0/no.'
                ),
                'in': 'query',
                'type': 'boolean',
                'default': False,
            },
        }
    )
    @api.response(HTTPStatus.OK.value, 'Success')
    @api.response(HTTPStatus.BAD_REQUEST.value,
                  'Bad query parameters (missing lat1/lon1/lat2/lon2, '
                  'non-numeric values, invalid open_now, or values '
                  'rejected by the search).')
    @api.response(HTTPStatus.FORBIDDEN.value,
                  'Caller is not authorized to read meet.')
    @api.response(HTTPStatus.TOO_MANY_REQUESTS.value,
                  'Rate limit exceeded (30 per minute).')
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
    @api.doc(description=(
        'Liveness check. Returns {"status": "ok"} whenever the Flask '
        'process is running. It does not touch the database; use /ready '
        'to check database connectivity. Takes no parameters, no request '
        'body, and no special headers. No authentication required.'
    ))
    @api.response(HTTPStatus.OK.value,
                  'Server is running. Returns {"status": "ok"}.')
    def get(self):
        """
        Returns ok if the server is running.
        """
        return {HEALTH_RESP: 'ok'}


@api.route(MARIA_HEALTH_EP)
class MariaHealth(Resource):
    """Check MariaDB connectivity"""

    @api.doc(description=(
        'Checks SQL database connectivity by executing SELECT 1. '
        'Returns {"status": "ok"} if the database is reachable, '
        'or 503 if the database is unavailable. '
        'No parameters, request body, or authentication required.'
    ))
    @api.response(HTTPStatus.OK.value, 'SQL database reachable')
    @api.response(
        HTTPStatus.SERVICE_UNAVAILABLE.value,
        'SQL database unavailable'
    )
    def get(self):
        """Execute a simple query to verify SQL connectivity."""
        try:
            is_reachable()
        except Exception:
            app.logger.exception('SQL database health check failed')
            raise wz.ServiceUnavailable(
                'SQL database is temporarily unavailable.'
            )

        return {'status': 'ok'}, HTTPStatus.OK


# user management endpoints
@api.route(REGISTER_EP)
class Register(Resource):
    '''
    Register (create) new users.
    '''
    @api.doc(description=(
        'Creates a new user account. The password is hashed before '
        'storage. After registering, call POST /token to log in and get '
        'an API token. '
        'Body (JSON, Content-Type: application/json): "username" '
        '(3-64 characters) and "password" (12-128 characters), both '
        'required. '
        'Rate limit: 3 requests per hour per IP. '
        'No authentication header required.'
    ))
    @api.expect(USERNAME_PASSWORD_MODEL, validate=True)
    @api.response(HTTPStatus.CREATED.value, 'User created')
    @api.response(HTTPStatus.BAD_REQUEST.value,
                  'Invalid request (missing fields, or username/password '
                  'length out of range).')
    @api.response(HTTPStatus.CONFLICT.value, 'Username already exists')
    @api.response(HTTPStatus.TOO_MANY_REQUESTS.value,
                  'Rate limit exceeded (3 per hour).')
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
    @api.doc(description=(
        'Logs a user in and issues a new Bearer API token. Send the '
        'returned access_token in the "Authorization: Bearer <token>" '
        'header on protected endpoints. '
        'Body (JSON, Content-Type: application/json): "username" and '
        '"password" (required), and "name" (optional label, 1-64 '
        'characters, defaults to "generic_token"). '
        'Response: {"access_token": ..., "token_type": "Bearer", '
        '"expires_at": <ISO 8601 UTC timestamp>}. '
        'Rate limit: 5 per minute and 20 per hour per IP. '
        'No authentication header required (credentials go in the body).'
    ))
    @api.expect(TOKEN_REQUEST_MODEL, validate=False)
    @api.response(HTTPStatus.CREATED.value, 'Token created')
    @api.response(HTTPStatus.UNAUTHORIZED.value, 'Invalid credentials')
    @api.response(HTTPStatus.BAD_REQUEST.value,
                  'Invalid request (missing username/password, or token '
                  'name is not 1-64 characters).')
    @api.response(HTTPStatus.TOO_MANY_REQUESTS.value,
                  'Rate limit exceeded (5 per minute, 20 per hour).')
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

    @api.doc(
        security='Bearer',
        description=(
            'Lists every API token belonging to the user who owns the '
            'token used to make this request, including revoked and '
            'expired ones. Each entry has tid, name, status (active, '
            'revoked, or expired), created_at, expires_at, and '
            'revoked_at (null if not revoked). '
            'Takes no query parameters and no request body. '
            'Headers: "Authorization: Bearer <token>" - required, and '
            'the token must be valid, not revoked, and not expired. '
            'Rate limit: 10 requests per minute per IP.'
        )
    )
    @api.response(HTTPStatus.OK.value,
                  'Success. Returns {"tokens": [...]}.')
    @api.response(HTTPStatus.UNAUTHORIZED.value,
                  'Missing, invalid, revoked, or expired token.')
    @api.response(HTTPStatus.TOO_MANY_REQUESTS.value,
                  'Rate limit exceeded (10 per minute).')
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

    @api.doc(
        security='Bearer',
        description=(
            'Revokes the API token used to make this request (log out). '
            'The token stops working immediately. Revoking a token that '
            'is already revoked is not an error and returns 200. '
            'Takes no query parameters and no request body. '
            'Headers: "Authorization: Bearer <token>" - required; this '
            'is the token that gets revoked. '
            'Rate limit: 5 per minute and 20 per hour per IP. '
            'Response: {"message": ..., "revoked_at": <ISO 8601 '
            'timestamp>} on success.'
        )
    )
    @api.response(HTTPStatus.OK.value,
                  'Token revoked (or was already revoked).')
    @api.response(HTTPStatus.UNAUTHORIZED.value,
                  'Missing or invalid token.')
    @api.response(HTTPStatus.TOO_MANY_REQUESTS.value,
                  'Rate limit exceeded (5 per minute, 20 per hour).')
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

    @api.doc(description=(
        'Readiness check. Pings MongoDB (with a five-second time '
        'budget) and returns {"status": "ok"} if it is reachable. '
        'Unlike /health, this fails when the database is down, so it '
        'suits load balancer or orchestrator readiness probes. '
        'Takes no parameters, no request body, and no special headers. '
        'No authentication required.'
    ))
    @api.response(HTTPStatus.OK.value, 'MongoDB reachable')
    @api.response(HTTPStatus.SERVICE_UNAVAILABLE.value, 'Database unavailable')
    def get(self):
        """Ping MongoDB with a five-second database time budget."""
        if not dbc.is_db_up():
            raise wz.ServiceUnavailable(DATABASE_UNAVAILABLE)
        return {HEALTH_RESP: 'ok'}
