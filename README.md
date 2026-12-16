# cfaang

A Flask REST API server to find places for 2 people to meet.

## Setup

1. Clone the repo and go into it:
   ```sh
   git clone https://github.com/ninadwastaken/cfaang.git
   cd cfaang
   ```

2. Create and activate a virtual environment:
   ```sh
   python3 -m venv venv
   source venv/bin/activate
   ```

3. Install dependencies:
   ```sh
   make dev_env
   ```

4. Set your PYTHONPATH:
   ```sh
   export PYTHONPATH=$(pwd)
   ```

## Running the server

```sh
   docker compose up -d
```

This will create containers for the Flask API, MongoDB, and MariaDB. Open http://localhost:8000/hello. You should see `{"hello": "world"}`. The Swagger docs for all endpoints are at http://localhost:8000/.

# Loading data into MongoDB

The places importer and database helpers use `nyc_map` by default. Set the
`MONGO_DB` environment variable in the Python process to select another database.
For Docker, add `MONGO_DB` to the API service's environment if you need an override.
Changing this setting selects a database; it does not move existing records.
Helpers connect automatically and still accept an explicit `db=` override.

With Docker running, load data into the MongoDB:

```sh
make local_db
```

View MongoDB Logs: 

```sh
docker compose logs --tail=50 -f mongo
```

Open MongoDB shell for querying:
```sh
docker compose exec mongo mongosh
```

# Loading data into MariaDB

The application uses SQLAlchemy and Flask-Migrate to populate data in the MariaDB container. Set the `MARIADB_URL` environment variable in the Python process to select your database. For Docker, add `MARIADB_URL` to the API service's environment if you need an override. Changing this setting selects a database; it does not move existing records.

With Docker running, seed the MariaDB from the Flask API:

```sh
docker compose exec api sh -c "flask --app server.endpoints db init && flask --app server.endpoints db migrate -m 'initial tables' && flask --app server.endpoints db upgrade && flask --app server.endpoints seed"
```

Open MariaDB shell for querying:
```sh
docker compose exec mariadb mariadb -u admin -p
```

The default testiting credentials are admin:admin.

## Authentication
 
Some endpoints require an API token. To get one, register a user, then
exchange the username and password for a token.
 
| Endpoint | Auth required |
|----------|---------------|
| `/hello`, `/health`, `/ready`, `/states` | No |
| `/register`, `/token` (POST) | No (username and password in the body) |
| `/token` (GET, DELETE) | Bearer token |
| `/endpoints`, `/places`, `/meet` | Bearer token |
 
### Register a user
 
`POST /register` with a JSON body:
 
- `username`: 3–32 characters.
- `password`: 12–128 characters.
 
```sh
curl -X POST http://127.0.0.1:8000/register \
  -H 'Content-Type: application/json' \
  -d '{"username": "alice", "password": "a-long-secret-passphrase"}'
```
 
| Status | Meaning |
|--------|---------|
| 201 | User created |
| 400 | Invalid request (for example, a username or password that is too short) |
| 409 | Username already exists |
| 500 | User creation failed |
 
Registration is limited to 3 requests per hour per IP address.
 
### Get a token
 
`POST /token` with `username` and `password`. You can also pass an optional
`name` (1–64 characters, default `generic_token`) to label the token.
 
```sh
curl -X POST http://127.0.0.1:8000/token \
  -H 'Content-Type: application/json' \
  -d '{"username": "alice", "password": "a-long-secret-passphrase", "name": "laptop"}'
```
 
A successful response (201) looks like this:
 
```json
{
  "access_token": "<token>",
  "token_type": "Bearer",
  "expires_at": "2026-12-22T12:00:00Z"
}
```
 
Save the token now. Use the `access_token` value in the `Authorization`
header of later requests. Invalid credentials return 401. Token creation is
limited to 5 requests per minute and 20 per hour.
 
### Use a token
 
Send the token as a Bearer token:
 
```sh
export TOKEN=<your access_token>
 
curl -H "Authorization: Bearer $TOKEN" http://127.0.0.1:8000/endpoints
```
 
A missing or unauthorized token on `/endpoints`, `/places`, or `/meet`
returns 403. Note, default users (i.e., your user once registered) do not have administrative permissions to view `/endpoints`. Administrative access must be assigned explicitly; database seeding does not create a default administrator. We do realize the Swagger exposure defeats the purpose of authorization `/endpoints`, but it is a good test of our RBAC.
 
### List and revoke tokens
 
`GET /token` returns every token that belongs to the authenticated user,
with its name, status (`active`, `expired`, or `revoked`), and timestamps.
 
```sh
curl -H "Authorization: Bearer $TOKEN" http://127.0.0.1:8000/token
```
 
`DELETE /token` revokes the token used to make the request. Revoking a token
that is already revoked succeeds and returns "Token already revoked."
 
```sh
curl -X DELETE -H "Authorization: Bearer $TOKEN" http://127.0.0.1:8000/token
```


### Verify local setup

After starting the API and importing places, run:

```sh
make check_setup
# Override the API location if needed:
make check_setup API_URL=http://127.0.0.1:8000
```

Requires Python 3 only. This read-only command checks `/health`, `/ready`, and
an NYC café search through `/meet`, in that order. Each HTTP request has a
10-second timeout. It prints a PASS for each successful check and stops at the
first failure with troubleshooting guidance and a nonzero exit status.
An empty sample search suggests checking the import; it does not prove the
whole database is empty. A successful check confirms this sample works, not
that every category or the mobile app is configured correctly.

Note, if the `/meet` check returns a 403, you will need to create a new authorization token at `POST /token` and pass it as a header `Authorization: Bearer <token>`

## Mobile app connection

The app checks Flask's `/health` endpoint on launch, then `/ready` if the API
is reachable. The connection card shows API and database status separately,
explains which check failed, and offers **Retry connection** to run both checks
again. Database readiness confirms connectivity, not imported places or indexes.

Use `/ready` to check MongoDB connectivity. It pings MongoDB with a five-second
database time budget and returns HTTP 200 with `{"status": "ok"}` on success,
or HTTP 503 with a retry message when MongoDB is unavailable. This checks
connectivity only, not whether places have been imported or indexes are ready.
`/health` remains a Flask-only liveness check.

1. Run `./local.sh` with your Python environment activated.
2. Set `EXPO_PUBLIC_API_URL` in `mobile/.env.local` (see `mobile/.env.example`).
   Use `http://127.0.0.1:8000` for the iOS simulator or a browser on your computer,
   or `http://10.0.2.2:8000` for the Android emulator.
3. For a physical phone, use your computer's LAN IP, such as
   `http://192.168.1.20:8000`, and run `FLASK_RUN_HOST=0.0.0.0 ./local.sh` on a
   trusted local network. Connect the phone and computer to the same network.
4. Run `cd mobile` and `npm start`. Reload the app after changing the API URL.

The Docker setup publishes the API on loopback only; use `local.sh` as above
for physical-phone development. Use an HTTPS API URL for deployed builds.



### Live meeting recommendations

The mobile app lets two people choose NYC landmarks or pick starting points
on a map in the iOS and Android app (web supports landmarks). Categories include
cafés, parks, museums, restaurants, bars, libraries, and galleries. It calls
`/meet` with the selected coordinates and shows real places from MongoDB.
Landmark coordinates are approximate; address search and live device location
are not implemented. Distances are straight-line meters
converted to kilometers. Rough walking estimates assume 80 meters per minute
and a 1.3 street-distance factor; they are not calculated routes or transit times.
The **Open now** filter reads each place's OpenStreetMap `opening_hours` tag
in NYC time and hides places listed as closed. Places with no hours, or hours
too complex to read (holidays, sunrise, month ranges), still show up and are
labeled so people can check with the venue.
Results follow the
selected ordering: fairest (shortest longer straight-line trip first) or
closest to the midpoint. Transit fairness is not calculated. The backend
retrieves up to 500 candidates nearest the midpoint within the searched radius,
ranks them, removes duplicate places, and then applies the requested result
limit (1–500, default 50). Changing only the result limit does not change the
candidate pool or search widening. Fairness ranking is within that candidate
pool, not every place in NYC.

For a complete local setup:

```sh
# Stop any separately running ./local.sh server first (both use port 8000).
docker compose up -d --build
# Import NYC places if the database is empty. Requires Overpass internet access.
make local_db
cd mobile
npm ci
npm start -- --clear
```

Set `mobile/.env.local` as described above. The Docker API is accessible from
the iOS simulator at `http://127.0.0.1:8000`, or from the Android emulator at
`http://10.0.2.2:8000`. For a physical phone, Docker's MongoDB port is internal:
add a local Compose override publishing MongoDB to loopback before running
Flask on the host, or explicitly publish the Docker API to your trusted LAN.
Running `local.sh` alone does not start MongoDB.

Choose two starting points, select a category, and tap **Find meeting spots**.
Starting points, category, walking limit, and sort preference are saved on the device.
Use **Swap starting locations** to exchange the two selected locations; the
new order is saved automatically.
Result cards show an address and listed opening hours when those details are
available in the imported place data. Hours are shown as provided by the source;
the app does not calculate whether a venue is currently open.
The app starts searching within 5 km of the midpoint. The backend can expand
the search up to 10 km; the results screen shows the radius actually searched.
If no places match, change the category or choose starting points closer together.
Choose a maximum walking time in the mobile app to send `max_walk`
(minutes per person), or select **Unlimited** for no limit. This filters rough walking
estimates for both people and also caps search widening; it does not calculate
actual walking routes. Retry is available
for network and server errors. Each result has Google Maps directions links
starting at either person's selected starting point. **Share this place** opens native sharing with the place name,
available address, and a destination-only Google Maps link. Maps opens
externally; the app does not compute those routes. `/meet` and `/places` share a five-second database budget per request,
including automatic search widening. Database connection failures and timeouts
return HTTP 503 with a retry message. The API status indicates Flask availability; the separate database status
confirms MongoDB connectivity. Neither confirms that places have been imported.

Screens live in `mobile/src/app/`; API contracts and category mappings are in
`mobile/api.ts`, and landmark presets are in `mobile/src/data/landmarks.ts`.
There is no sample-data fallback. A local API smoke check:

```sh
curl 'http://127.0.0.1:8000/meet?lat1=40.7359&lon1=-73.9911&lat2=40.7527&lon2=-73.9772&category=amenity&type=cafe'
```

Mobile checks: `npm run lint`, `npm run typecheck`, and `npm test` from
`mobile/`. CI runs all three checks.

## Tests

make all_tests

This runs setup-check tests, server lint and tests, places tests, and all
data tests (including the places importer and database helpers).
These suites mock database access and do not need MongoDB running locally.

## Production

To build production, type `make prod`.

To create the env for a new developer, run `make dev_env`.





### PythonAnywhere authentication deployment

See [deployment/PYTHONANYWHERE.md](deployment/PYTHONANYWHERE.md) for private SQL
configuration, first-time permission setup, and optional GitHub deployment.
The mobile app now requires sign-in and attaches the user's bearer token to
meeting searches. Registration is available from the sign-in screen. Tokens and
passwords are not persisted; closing/reloading the app requires signing in again.
Saved places remain on the device and are shared across sign-ins on that device.
