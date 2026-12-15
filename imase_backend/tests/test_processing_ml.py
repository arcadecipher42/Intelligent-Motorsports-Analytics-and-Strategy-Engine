import numpy as np
import pandas as pd
import pytest
from sqlalchemy import select

from app.db import models as m
from app.ml import datasets as ds
from app.ml import safety_car as sc
from app.ml import tyre
from app.processing import events, stats


def test_hidden_synthetic_parameters_are_recovered(db):
    """The generator uses hidden truth; the processing layer must recover it from laps alone."""
    cs = {(c.circuit_id, c.compound): c for c in db.scalars(select(m.CompoundStat))}
    med = np.median([c.deg_slope_sec for (cid, comp), c in cs.items() if comp == "MEDIUM"])
    hard = np.median([c.deg_slope_sec for (cid, comp), c in cs.items() if comp == "HARD"])
    soft = np.median([c.deg_slope_sec for (cid, comp), c in cs.items() if comp == "SOFT"])
    assert 0.04 < med < 0.07 and 0.02 < hard < 0.04 and 0.07 < soft < 0.12 and soft > med > hard
    off = np.median([c.pace_offset_sec for (cid, comp), c in cs.items() if comp == "SOFT"])
    assert -1.1 < off < -0.5  # truth -0.7
    # pit loss estimated per race vs generator's 20.4 s at Silverstone
    r = db.scalar(select(m.Race).where(m.Race.slug == "silverstone", m.Race.season_year == 2025))
    assert r.pit_loss_source == "estimated" and abs(r.pit_loss_sec - 20.4) < 1.5
    assert 0.05 < float(db.get(m.SchemaInfo, "sigma_lap_sec").value) < 0.35  # truth 0.17


def test_clean_mask_excludes_neutralised_pit_and_first_laps(db):
    df = stats.load_laps_df(db, "synthetic")
    ok = stats.clean_mask(df)
    d = df[ok]
    assert (d["lap_number"] > 1).all() and (d["track_status"].astype(str) == "1").all()
    assert not d["is_pit_in"].any() and not d["is_pit_out"].any()


def test_event_builder_uses_only_lap_data():
    rows = []
    for lap in range(1, 6):
        for i, code in enumerate(("AAA", "BBB", "CCC")):
            pos = i + 1
            if lap >= 3 and code in ("AAA", "BBB"):
                pos = 2 if code == "AAA" else 1  # BBB passes AAA on lap 3
            rows.append(dict(driver_code=code, lap_number=lap, position=pos, lap_time_sec=90 + i, compound="SOFT",
                             is_pit_in=(code == "CCC" and lap == 4), is_pit_out=False, track_status="4" if lap == 5 else "1",
                             elapsed_sec=90.0 * lap + i, is_accurate=True, deleted=False))
    ev = events.build_events(pd.DataFrame(rows))
    kinds = {(e["event_type"], e["lap"]) for e in ev}
    assert ("OVERTAKE", 3) in kinds and ("PIT", 4) in kinds


def test_chronological_split_has_no_overlap_and_is_ordered(db):
    laps = stats.load_laps_df(db, "synthetic")
    data = ds.build_tyre_windows(laps)
    tr, va, te = ds.chronological_split(data.meta)
    key = data.meta[["season", "round"]].apply(tuple, axis=1)
    assert not (set(tr) & set(va)) and not (set(va) & set(te)) and not (set(tr) & set(te))
    assert max(key.iloc[tr]) < min(key.iloc[va]) <= max(key.iloc[va]) < min(key.iloc[te])
    # whole races stay together
    assert not (set(data.meta.race_id.iloc[tr]) & set(data.meta.race_id.iloc[te]))


def test_tyre_windows_targets_are_strictly_in_the_future(db):
    laps = stats.load_laps_df(db, "synthetic")
    data = ds.build_tyre_windows(laps)
    assert len(data) > 1000
    # known future tyre age of horizon h must be last window age + h  (covariates never peek at outcomes)
    last_age = data.x_seq[:, -1, 1] * ds.AGE_SCALE
    h1_age = data.x_fut[:, 0, 0] * ds.AGE_SCALE
    assert np.allclose(h1_age - last_age, 1.0, atol=1e-4)
    assert (data.mask.sum(1) > 0).all()
    assert np.allclose(data.y[~data.mask], 0.0)


def test_sc_rows_use_only_past_information_and_prior_is_causal(db):
    laps = stats.load_laps_df(db, "synthetic")
    rows = ds.build_sc_rows(laps, for_training=True)
    assert set(rows["state_now"]) <= {"GREEN", "YELLOW"}  # laps already under SC/VSC are not training rows
    nb = ds.race_neutralisation_by_lap(laps)
    races = laps.drop_duplicates("race_id")[["race_id", "season_year", "round", "circuit_id", "total_laps"]]
    pri = ds.circuit_priors(races, nb)
    first = races.sort_values(["season_year", "round"]).iloc[0]["race_id"]
    assert pri[int(first)] == (0.3, 0.2)  # no earlier races -> neutral prior, never the race's own outcome


def test_prior_shift_calibrates_class_weighted_probabilities():
    y = np.array([1] * 5 + [0] * 95)
    shift = sc.prior_shift(y)
    assert shift == pytest.approx(np.log(5 / 95))
    # a balanced model that outputs 0.5 for "typical" laps maps back to the 5% base rate
    assert sc.correct(np.array([0.5]), shift)[0] == pytest.approx(0.05, abs=1e-6)


def test_tyre_models_beat_persistence_and_report_real_metrics(db):
    from app.ml import registry
    lstm, gru, base = (registry.active(db, f"tyre_{k}") for k in ("lstm", "gru", "baseline"))
    assert lstm and gru and base and lstm.status == "Demo model" and lstm.data_source == "synthetic"
    assert lstm.metrics["mae"] < lstm.metrics["persistence_mae"]
    assert lstm.metrics["rmse"] >= lstm.metrics["mae"] > 0
    assert any(h["horizon"] == 5 for h in lstm.metrics["horizons"])
    assert len(lstm.metrics["residual_q"]["lo"]) == 14


def test_model_save_load_roundtrip(db, tmp_path):
    from app.ml import registry
    meta = registry.active(db, "tyre_lstm")
    model, extra = tyre.load_seq_model(meta.artifact_path)
    p = tmp_path / "copy.pt"
    tyre.save_seq_model(model, p, extra)
    m2, _ = tyre.load_seq_model(p)
    laps = stats.load_laps_df(db, "synthetic")
    d = ds.build_tyre_windows(laps)
    sub = d.subset(np.arange(5))
    assert np.allclose(tyre.predict_deltas(model, sub), tyre.predict_deltas(m2, sub), atol=1e-6)


def test_safety_car_models_are_stored_with_unreliable_flag_when_few_positives(db):
    from app.ml import registry
    models = [x for x in registry.active_family(db, "safety_car") if x.key.startswith("sc_")]
    assert len(models) == 3 and sum(bool(x.metrics["is_primary"]) for x in models) == 1
    for x in models:
        t = x.metrics["test"]
        assert {"accuracy", "precision", "recall", "f1", "confusion", "reliable"} <= set(t)
        assert t["confusion"]["tp"] + t["confusion"]["fn"] == t["n_pos"]
        assert x.metrics["importance"]


def test_untrained_models_are_reported_as_untrained(empty_db):
    from app.services import model_service
    out = model_service.performance(empty_db)
    assert out["any_trained"] is False and all(t["status"] == "Not trained" and t["trained"] is False for t in out["tyre_models"])


def test_training_refuses_synthetic_unless_allowed(db):
    from app.ml import training
    with pytest.raises(training.TrainingError):
        training.train_tyre_models(db, epochs=1, allow_synthetic=False)
