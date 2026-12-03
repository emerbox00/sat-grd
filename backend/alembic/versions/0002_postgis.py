"""Columnas PostGIS, triggers e índices espaciales (solo PostgreSQL).

La aplicación lee y escribe GeoJSON en `geometry` (JSON). En PostgreSQL, un
trigger mantiene sincronizada la columna `geom` (geometry, SRID 4326), que
lleva índice GIST para consultas espaciales. En SQLite esta migración no hace nada.

Revision ID: 0002
Revises: 0001
"""
from alembic import op

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None

TABLES = ("areas", "observations")


def upgrade() -> None:
    if op.get_bind().dialect.name != "postgresql":
        return
    op.execute("CREATE EXTENSION IF NOT EXISTS postgis")
    op.execute("""
        CREATE OR REPLACE FUNCTION ts_sync_geom() RETURNS trigger AS $$
        BEGIN
            IF NEW.geometry IS NULL OR NEW.geometry::text = 'null' THEN
                NEW.geom := NULL;
            ELSE
                NEW.geom := ST_SetSRID(ST_GeomFromGeoJSON(NEW.geometry::text), 4326);
            END IF;
            RETURN NEW;
        END; $$ LANGUAGE plpgsql;
    """)
    for t in TABLES:
        op.execute(f"ALTER TABLE {t} ADD COLUMN geom geometry(Geometry, 4326)")
        op.execute(f"CREATE TRIGGER trg_{t}_geom BEFORE INSERT OR UPDATE OF geometry ON {t} "
                   f"FOR EACH ROW EXECUTE FUNCTION ts_sync_geom()")
        op.execute(f"CREATE INDEX ix_{t}_geom ON {t} USING GIST (geom)")
        op.execute(f"UPDATE {t} SET geometry = geometry")
    op.execute("CREATE INDEX ix_alerts_area_status ON alerts (area_id, status)")


def downgrade() -> None:
    if op.get_bind().dialect.name != "postgresql":
        return
    op.execute("DROP INDEX IF EXISTS ix_alerts_area_status")
    for t in TABLES:
        op.execute(f"DROP TRIGGER IF EXISTS trg_{t}_geom ON {t}")
        op.execute(f"ALTER TABLE {t} DROP COLUMN IF EXISTS geom")
    op.execute("DROP FUNCTION IF EXISTS ts_sync_geom()")
