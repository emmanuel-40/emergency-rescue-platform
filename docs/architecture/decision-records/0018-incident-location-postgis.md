# ADR-0018: Incident location with PostGIS geography

## Context

The demo Compose stack already runs `postgis/postgis:16-3.5-alpine`, but no
service has used spatial data yet. Dispatch will eventually need proximity
queries in meters, while intake must stay backwards-compatible with reports
that have no coordinates. The incident service owns its database and role and
must not add a GeoAlchemy2 dependency or couple to identity/registry.

## Options

1. Store `latitude`/`longitude` numeric columns only and compute distances in
   Python. *Pro:* no extension needed. *Con:* no spatial index, manual
   spherical math, and harder to evolve for radius/area queries.
2. Store a nullable PostGIS `geography(Point, 4326)` column with a GiST index;
   validate WGS84 bounds in Pydantic and write/read via PostGIS SQL functions.
   *Pro:* meter-accurate `ST_Distance`/`ST_DWithin`, indexed, no new Python
   dependency, existing rows stay valid. *Con:* requires the PostGIS extension
   in the incident DB and small custom SQLAlchemy types.
3. Add GeoAlchemy2 and map points as ORM objects. *Pro:* expressive ORM types.
   *Con:* extra dependency and more plumbing for a single point column.

## Decision

Option 2. Alembic `0002` adds nullable `incidents.location geography(Point,
4326)` plus `ix_incidents_location` (GiST). `IncidentCreate` accepts both
`latitude` and `longitude` together (bounds `[-90, 90]`, `[-180, 180]`) or
neither; the endpoint inserts `ST_SetSRID(ST_MakePoint(lon, lat), 4326)::geography`.
Reads use `ST_X`/`ST_Y` on a `geometry` cast and expose coordinates in
`IncidentRead`. The column is deferred on the ORM model so normal row loads
never bind raw geography values. `docker/init/02-incident.sh` installs the
PostGIS extension for fresh volumes.

## Consequences

- Reports can carry an indexed WGS84 point without breaking existing DEMO rows.
- Dispatch can later use `ST_DWithin(location, ..., radius_m)` directly in SQL.
- Existing local DEMO volumes need a one-time superuser
  `CREATE EXTENSION IF NOT EXISTS postgis;` in the `incident` database.
- No proximity search, dispatch assignment, or realtime updates are added here.
