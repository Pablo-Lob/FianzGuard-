"""Motor, sesiones y triggers append-only (SQLite y PostgreSQL)."""

from __future__ import annotations

from pathlib import Path

from sqlalchemy import create_engine, event, make_url
from sqlalchemy.engine import Engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker


class Base(DeclarativeBase):
    pass


SEAL_FROZEN_COLUMNS = (
    "inspection_id",
    "root_hash",
    "root_mac",
    "pdf_sha256",
    "sealed_at",
    "event_count",
    "photo_count",
    "state_digest",
)

# Los borradores se pueden borrar (baja de cuenta); lo sellado, no.
SQLITE_TRIGGERS = (
    """CREATE TRIGGER IF NOT EXISTS audit_events_no_update BEFORE UPDATE ON audit_events
       BEGIN SELECT RAISE(ABORT, 'audit_events es append-only'); END""",
    """CREATE TRIGGER IF NOT EXISTS audit_events_no_delete BEFORE DELETE ON audit_events
       WHEN (SELECT status FROM inspections WHERE id = OLD.inspection_id) = 'CERRADA'
       BEGIN SELECT RAISE(ABORT, 'audit_events es append-only'); END""",
    """CREATE TRIGGER IF NOT EXISTS inspections_sealed_no_update BEFORE UPDATE ON inspections
       WHEN OLD.status = 'CERRADA'
       BEGIN SELECT RAISE(ABORT, 'inspeccion sellada'); END""",
    """CREATE TRIGGER IF NOT EXISTS inspections_sealed_no_delete BEFORE DELETE ON inspections
       WHEN OLD.status = 'CERRADA'
       BEGIN SELECT RAISE(ABORT, 'inspeccion sellada'); END""",
    # El sello no se reescribe ni se borra; pdf_key sí cambia (baja de cuenta, regenerar el PDF).
    f"""CREATE TRIGGER IF NOT EXISTS seals_no_update BEFORE UPDATE ON seals
       WHEN {" OR ".join(f"OLD.{c} IS NOT NEW.{c}" for c in SEAL_FROZEN_COLUMNS)}
       BEGIN SELECT RAISE(ABORT, 'seals es inmutable'); END""",
    """CREATE TRIGGER IF NOT EXISTS seals_no_delete BEFORE DELETE ON seals
       BEGIN SELECT RAISE(ABORT, 'seals es inmutable'); END""",
    """CREATE TRIGGER IF NOT EXISTS signature_consents_no_update BEFORE UPDATE ON signature_consents
       BEGIN SELECT RAISE(ABORT, 'signature_consents es de solo inserción'); END""",
    """CREATE TRIGGER IF NOT EXISTS signature_consents_no_delete BEFORE DELETE ON signature_consents
       BEGIN SELECT RAISE(ABORT, 'signature_consents es de solo inserción'); END""",
)

POSTGRES_TRIGGERS = (
    """CREATE OR REPLACE FUNCTION fg_forbid() RETURNS trigger AS $$
       BEGIN RAISE EXCEPTION 'registro inmutable'; END $$ LANGUAGE plpgsql""",
    """CREATE OR REPLACE FUNCTION fg_forbid_sealed_event() RETURNS trigger AS $$
       BEGIN
         IF (SELECT status FROM inspections WHERE id = OLD.inspection_id) = 'CERRADA' THEN
           RAISE EXCEPTION 'audit_events es append-only';
         END IF;
         RETURN OLD;
       END $$ LANGUAGE plpgsql""",
    """CREATE OR REPLACE TRIGGER audit_events_no_update BEFORE UPDATE ON audit_events
       FOR EACH ROW EXECUTE FUNCTION fg_forbid()""",
    """CREATE OR REPLACE TRIGGER audit_events_no_delete BEFORE DELETE ON audit_events
       FOR EACH ROW EXECUTE FUNCTION fg_forbid_sealed_event()""",
    """CREATE OR REPLACE TRIGGER inspections_sealed_no_change BEFORE UPDATE OR DELETE ON inspections
       FOR EACH ROW WHEN (OLD.status = 'CERRADA') EXECUTE FUNCTION fg_forbid()""",
    f"""CREATE OR REPLACE TRIGGER seals_no_update BEFORE UPDATE ON seals
       FOR EACH ROW WHEN ({" OR ".join(f"OLD.{c} IS DISTINCT FROM NEW.{c}" for c in SEAL_FROZEN_COLUMNS)})
       EXECUTE FUNCTION fg_forbid()""",
    """CREATE OR REPLACE TRIGGER seals_no_delete BEFORE DELETE ON seals
       FOR EACH ROW EXECUTE FUNCTION fg_forbid()""",
    """CREATE OR REPLACE TRIGGER signature_consents_no_change BEFORE UPDATE OR DELETE ON signature_consents
       FOR EACH ROW EXECUTE FUNCTION fg_forbid()""",
)


def make_engine(url: str) -> Engine:
    parsed = make_url(url)
    if parsed.get_backend_name() != "sqlite":
        return create_engine(url, pool_pre_ping=True)
    if parsed.database and parsed.database != ":memory:":
        Path(parsed.database).parent.mkdir(parents=True, exist_ok=True)
    engine = create_engine(url, connect_args={"check_same_thread": False, "timeout": 30})

    @event.listens_for(engine, "connect")
    def _on_connect(connection, _record) -> None:
        connection.isolation_level = None  # el BEGIN lo emite _on_begin
        cursor = connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.execute("PRAGMA journal_mode=WAL")
        cursor.close()

    @event.listens_for(engine, "begin")
    def _on_begin(connection) -> None:
        immediate = connection.get_execution_options().get("sqlite_immediate", False)
        connection.exec_driver_sql("BEGIN IMMEDIATE" if immediate else "BEGIN")

    return engine


def init_db(engine: Engine) -> None:
    from app import models  # noqa: F401  (registra las tablas)

    Base.metadata.create_all(engine)
    statements = SQLITE_TRIGGERS if engine.dialect.name == "sqlite" else POSTGRES_TRIGGERS
    with engine.begin() as connection:
        for statement in statements:
            connection.exec_driver_sql(statement)


def make_session_factory(engine: Engine) -> sessionmaker[Session]:
    return sessionmaker(engine)


def begin_write(session: Session) -> None:
    """Cierra la transacción de lectura y abre una de escritura (bloqueo inmediato en SQLite)."""
    session.commit()
    session.connection(execution_options={"sqlite_immediate": True})
