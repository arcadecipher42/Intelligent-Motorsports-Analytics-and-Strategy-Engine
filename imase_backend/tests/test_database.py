import pytest
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from app.db import models as m
from app.db.session import init_schema, make_engine
from app.ingestion import repository as repo
from app.ingestion.synthetic import seed_demo


def test_unique_lap_constraint(empty_db):
    s = empty_db
    repo.ensure_season(s, 2024)
    c = repo.upsert_circuit(s, "x", "X", "Y")
    r = repo.upsert_race(s, 2024, 1, "x", "GP", c, None, "real", 50)
    repo.upsert_constructor(s, "c1", "C")
    repo.upsert_driver(s, "AAA", "A A", 1)
    s.add(m.Lap(race_id=r.id, driver_id="aaa", lap_number=1))
    s.commit()
    s.add(m.Lap(race_id=r.id, driver_id="aaa", lap_number=1))
    with pytest.raises(IntegrityError):
        s.commit()
    s.rollback()


def test_foreign_keys_and_cascade(empty_db):
    s = empty_db
    c = repo.upsert_circuit(s, "x", "X", "Y")
    r = repo.upsert_race(s, 2024, 1, "x", "GP", c, None, "real", 50)
    repo.upsert_driver(s, "AAA", "A", 1)
    s.add(m.Lap(race_id=r.id, driver_id="aaa", lap_number=1))
    s.commit()
    s.add(m.Lap(race_id=r.id, driver_id="ghost", lap_number=2))
    with pytest.raises(IntegrityError):  # PRAGMA foreign_keys=ON is active
        s.commit()
    s.rollback()


def test_schema_version_mismatch_is_loud():
    eng = make_engine("sqlite://")
    init_schema(eng)
    from sqlalchemy.orm import Session
    with Session(eng) as s:
        s.get(m.SchemaInfo, "version").value = "999"
        s.commit()
    with pytest.raises(RuntimeError):
        init_schema(eng)


def test_seeder_never_overwrites_real_race(empty_db):
    s = empty_db
    c = repo.upsert_circuit(s, "silverstone", "Silverstone", "UK")
    real = repo.upsert_race(s, 2024, 12, "silverstone", "British GP", c, "2024-07-07", "real", 52)
    s.commit()
    out = seed_demo(s, [2024], seed=1)
    assert out["races_skipped"] == 1
    s.refresh(real)
    assert real.data_source == "real" and not real.has_laps


def test_synthetic_races_are_flagged(db):
    assert db.scalars(select(m.Race.data_source).distinct()).all() == ["synthetic"]
