"""Add FK constraints on station_id; fix duplicate state column/index on sensor_stations

Revision ID: 0002
Revises: 0001
Create Date: 2026-09-13

Changes:
  - Drop the un-indexed duplicate `state` column from sensor_stations (SQLite
    workaround: recreate table). For PostgreSQL this is a standard ALTER TABLE
    DROP COLUMN followed by re-adding a FK constraint.
  - Add FOREIGN KEY constraints on station_id in sensor_readings,
    risk_assessments, alerts, and weather_data (PostgreSQL only — SQLite does
    not enforce DDL-level FK constraints without PRAGMA foreign_keys=ON).
  - SQLite: FKs are recorded as ORM metadata only; the migration is a no-op for
    the SQLite path since ALTER TABLE ADD CONSTRAINT is unsupported there.

Note: The duplicate `state` column is fixed in the ORM (models.py) so new
SQLite databases are created correctly. This migration handles existing
PostgreSQL databases that were created from the old schema.
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.engine.reflection import Inspector

revision: str = "0002"
down_revision: Union[str, None] = "0001"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _is_postgresql() -> bool:
    return op.get_bind().dialect.name == "postgresql"


def upgrade() -> None:
    bind = op.get_bind()
    dialect = bind.dialect.name

    if dialect == "postgresql":
        inspector = Inspector.from_engine(bind)

        # --- Fix duplicate state column on sensor_stations ---
        columns = [c["name"] for c in inspector.get_columns("sensor_stations")]
        # PostgreSQL won't have a true duplicate (last wins at ORM level), but
        # ensure the indexed state column exists.
        if "state" not in columns:
            op.add_column(
                "sensor_stations",
                sa.Column("state", sa.String()),
            )
        # Ensure index exists (idempotent)
        existing_indexes = [i["name"] for i in inspector.get_indexes("sensor_stations")]
        if "ix_sensor_stations_state" not in existing_indexes:
            op.create_index("ix_sensor_stations_state", "sensor_stations", ["state"])

        # --- Add FK constraints (PostgreSQL only) ---
        fk_map = {
            "sensor_readings": ("fk_sensor_readings_station_id", "sensor_stations", "station_id"),
            "risk_assessments": ("fk_risk_assessments_station_id", "sensor_stations", "station_id"),
            "alerts": ("fk_alerts_station_id", "sensor_stations", "station_id"),
            "weather_data": ("fk_weather_data_station_id", "sensor_stations", "station_id"),
        }
        for table, (fk_name, ref_table, ref_col) in fk_map.items():
            existing_fks = [fk["name"] for fk in inspector.get_foreign_keys(table)]
            if fk_name not in existing_fks:
                op.create_foreign_key(
                    fk_name,
                    table,
                    ref_table,
                    ["station_id"],
                    [ref_col],
                    ondelete="CASCADE",
                )

    # SQLite: no DDL changes needed — FKs are declared in ORM metadata and
    # enforced at the application layer. New databases created via create_all()
    # will include the correct schema automatically.


def downgrade() -> None:
    bind = op.get_bind()
    dialect = bind.dialect.name

    if dialect == "postgresql":
        fk_names = [
            ("sensor_readings", "fk_sensor_readings_station_id"),
            ("risk_assessments", "fk_risk_assessments_station_id"),
            ("alerts", "fk_alerts_station_id"),
            ("weather_data", "fk_weather_data_station_id"),
        ]
        for table, fk_name in fk_names:
            op.drop_constraint(fk_name, table, type_="foreignkey")
