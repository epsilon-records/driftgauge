"""Unit tests: no database."""

import json
import logging
from datetime import UTC, date, datetime, timedelta

import numpy as np
import pytest

from driftgauge import importers, synthetic
from driftgauge.analytics import daily, drift, explain
from driftgauge.analytics.features import extract, sanitize
from driftgauge.analytics.metrics import METRICS
from driftgauge.crypto import CryptoError, KeyRing, UserCipher, generate_master_key
from driftgauge.logging_config import RedactingFormatter, redact
from driftgauge.routers import meals, study

# ------------------------------------------------------------------ features


def test_sanitize_removes_other_peoples_words_links_and_handles():
    text = "<p>@alice@example.social I agree!</p>\n> what alice originally wrote\nsee https://x.test/a"
    clean = sanitize(text)
    assert "alice" not in clean and "originally" not in clean and "http" not in clean
    assert "I agree!" in clean


def test_extract_returns_numbers_only_and_unknown_tone_is_missing():
    features = extract("I LOVE this!!! Best day")
    assert set(features) == {"words", "chars", "sentiment", "intensity", "first_person",
                             "diversity"}
    assert features["sentiment"] > 0.5 and features["intensity"] > 0.3
    assert not any(isinstance(v, str) for v in features.values())
    assert extract("xyzzy plugh")["sentiment"] is None
    assert extract("")["words"] == 0


# ------------------------------------------------------------------ importers


def test_generic_export_drops_reposts_and_other_authors():
    parsed = importers.parse(json.dumps({"items": [
        {"created_at": "2026-01-01T10:00:00Z", "text": "mine", "likes": 2, "replies": 1},
        {"created_at": "2026-01-01T11:00:00Z", "text": "RT theirs", "kind": "repost"},
        {"created_at": "2026-01-01T12:00:00Z", "text": "theirs", "author_is_self": False},
    ]}).encode())
    assert len(parsed.items) == 1 and parsed.excluded_third_party == 2
    assert parsed.items[0].engagement == 3
    assert parsed.items[0].occurred_at == datetime(2026, 1, 1, 10, tzinfo=UTC)


def test_twitter_archive_and_mastodon_outbox():
    tweets = 'window.YTD.tweets.part0 = ' + json.dumps([
        {"tweet": {"created_at": "Wed Oct 10 20:19:24 +0000 2018", "full_text": "hello",
                   "favorite_count": "3", "retweet_count": "1"}},
        {"tweet": {"created_at": "Wed Oct 10 21:00:00 +0000 2018", "full_text": "RT @x: theirs"}},
    ])
    parsed = importers.parse(tweets.encode(), "tweets.js")
    assert parsed.source == "x_archive" and len(parsed.items) == 1
    assert parsed.excluded_third_party == 1 and parsed.items[0].engagement == 4

    outbox = {"orderedItems": [
        {"type": "Create", "object": {"published": "2026-02-01T08:00:00Z",
                                      "content": "<p>good morning</p>",
                                      "likes": {"totalItems": 2}}},
        {"type": "Announce", "object": "https://example.social/users/other/statuses/1"},
    ]}
    parsed = importers.parse(json.dumps(outbox).encode(), "outbox.json")
    assert parsed.source == "mastodon_outbox" and len(parsed.items) == 1
    assert parsed.excluded_third_party == 1


def test_csv_and_rejections():
    parsed = importers.parse(b"created_at,text,likes\n2026-03-01T09:00:00+01:00,hi,5\n", "a.csv")
    assert parsed.items[0].occurred_at.hour == 8 and parsed.items[0].engagement == 5
    for bad in (b"\xff\xfe\x00", b"not an export", b'{"something": 1}',
                b'[{"created_at": "never", "text": "x"}]'):
        with pytest.raises(importers.ImportError_):
            importers.parse(bad)


# ------------------------------------------------------------------ crypto


def test_ciphertext_is_bound_to_user_and_field():
    ring = KeyRing(generate_master_key())
    dek, wrapped = ring.new_data_key("user-a")
    assert ring.unwrap_data_key(wrapped, "user-a") == dek
    with pytest.raises(CryptoError):
        ring.unwrap_data_key(wrapped, "user-b")

    a, b = UserCipher(dek, "user-a"), UserCipher(dek, "user-b")
    sealed = a.seal_json("checkins.payload", {"mood": 3, "note": "private"})
    assert b"private" not in sealed
    assert a.open_json("checkins.payload", sealed)["note"] == "private"
    with pytest.raises(CryptoError):
        b.open_json("checkins.payload", sealed)
    with pytest.raises(CryptoError):
        a.open_json("alerts.payload", sealed)
    with pytest.raises(CryptoError):
        KeyRing(generate_master_key()).unwrap_data_key(wrapped, "user-a")


def test_subject_lookup_is_keyed_and_issuer_comes_from_the_publishable_key():
    import base64

    from driftgauge.security import issuer_from_publishable_key

    ring = KeyRing(generate_master_key())
    assert ring.subject_lookup("user_abc") == ring.subject_lookup("user_abc")
    assert ring.subject_lookup("user_abc") != ring.subject_lookup("user_abd")
    assert ring.subject_lookup("user_abc") != KeyRing(generate_master_key()).subject_lookup(
        "user_abc")
    assert "user_abc" not in ring.subject_lookup("user_abc")
    encoded = base64.b64encode(b"clerk.example.test$").decode().rstrip("=")
    assert issuer_from_publishable_key(f"pk_test_{encoded}") == "https://clerk.example.test"
    for bad in ("", "pk_test", "pk_test_!!!", "pk_test_" + base64.b64encode(b"a/b$").decode()):
        with pytest.raises(ValueError):
            issuer_from_publishable_key(bad)
    with pytest.raises(CryptoError):
        KeyRing("too-short")


# ------------------------------------------------------------------ logs


def test_logs_are_redacted():
    address = "postgresql+psycopg:" + "//" + "app:pw" + "@db/x"
    line = redact("login a.person+tag@mail.example.org password=hunter2 "
                  "Cookie: dg_session=abc.def; " + address)
    for secret in ("a.person", "hunter2", "abc.def", "app:pw"):
        assert secret not in line
    assert "@db/x" in line  # the host stays readable, only the sign-in part goes
    record = logging.LogRecord("t", logging.INFO, "", 0, "user %s failed", ("x@y.org",), None)
    assert "x@y.org" not in RedactingFormatter().format(record)


# ------------------------------------------------------------------ drift statistics


def _weekdays(n):
    return np.arange(n) % 7


def test_insufficient_data_is_reported_not_guessed():
    rng = np.random.default_rng(1)
    short = rng.normal(5, 1, 20)
    s = drift.assess("mood", short, _weekdays(20), 19)
    assert s.status == "insufficient_data" and "21 days" in s.reason

    values = np.concatenate([rng.normal(5, 1, 60), np.full(7, np.nan)])
    values[-1] = 9
    s = drift.assess("mood", values, _weekdays(67), 66)
    assert s.status == "insufficient_data" and "last 7 days" in s.reason

    flat = np.full(70, 3.0)
    assert drift.assess("mood", flat, _weekdays(70), 69).status == "insufficient_data"


def test_a_real_shift_is_found_with_an_interval():
    rng = np.random.default_rng(2)
    values = np.concatenate([rng.normal(5, 1, 63), rng.normal(8.5, 1, 7)])
    s = drift.assess("mood", values, _weekdays(70), 69)
    assert s.status == "assessed" and s.effect > 2 and s.p_value < 0.01
    assert s.effect_low < s.effect < s.effect_high and s.effect_low > 0


def test_one_outlier_day_does_not_make_a_shift():
    rng = np.random.default_rng(3)
    values = rng.normal(5, 1, 70)
    values[-2] = 40
    s = drift.assess("mood", values, _weekdays(70), 69)
    assert abs(s.effect) < 1.5


def test_weekly_rhythm_is_not_mistaken_for_drift():
    rng = np.random.default_rng(4)
    n = 70
    wd = _weekdays(n)
    values = np.where(wd >= 5, 12.0, 3.0) + rng.normal(0, 0.5, n)
    recent_only_weekend_missing = values.copy()
    s = drift.assess("post_count", recent_only_weekend_missing, wd, n - 1)
    assert s.weekday_adjusted and abs(s.effect) < 1.5


def test_false_alarm_rate_is_low_on_stable_data():
    """On data with no shift at all, a notable result must be rare."""
    notable = flagged = 0
    runs = 40
    for seed in range(runs):
        rng = np.random.default_rng(100 + seed)
        series = {k: rng.normal(5, 1, 80) for k in METRICS}
        result = drift.evaluate(series, _weekdays(80))
        notable += result["notable"]
        flagged += len(result["persistent"])
    assert notable <= 1, f"{notable} notable results in {runs} stable runs"
    assert flagged / (runs * len(METRICS)) < 0.02


def test_evaluate_needs_persistence_and_names_the_pattern():
    rng = np.random.default_rng(5)
    n = 80
    series = {k: rng.normal(5, 1, n) for k in METRICS}
    for key, sign in (("post_count", 1), ("energy", 1), ("mood", 1), ("sleep_hours", -1)):
        series[key][-9:] += 4 * sign
    result = drift.evaluate(series, _weekdays(n))
    assert result["notable"] and result["pattern"] == "elevated"
    assert {"post_count", "energy", "mood", "sleep_hours"} <= set(result["persistent"])
    assert 0 < result["drift_low"] <= result["drift_index"] <= result["drift_high"] <= 100

    for key, sign in (("post_count", -1), ("energy", -1), ("mood", -1), ("sleep_hours", 1)):
        series[key][-9:] += 8 * sign
    assert drift.evaluate(series, _weekdays(n))["pattern"] == "lower"

    # A shift that only appears today has not persisted and must not count.
    fresh = {k: rng.normal(5, 1, n) for k in METRICS}
    quiet = drift.evaluate(fresh, _weekdays(n))
    assert quiet["pattern"] == "stable" and not quiet["notable"]


def test_index_is_withheld_when_too_few_signals_can_be_assessed():
    rng = np.random.default_rng(6)
    series = {k: np.full(80, np.nan) for k in METRICS}
    series["mood"] = rng.normal(5, 1, 80)
    result = drift.evaluate(series, _weekdays(80))
    assert result["drift_index"] is None and result["assessed"] == 1


def test_spearman_needs_enough_pairs_and_reports_a_range():
    rng = np.random.default_rng(7)
    x = rng.normal(7, 1, 40)
    y = x * 0.8 + rng.normal(0, 0.5, 40)
    out = drift.spearman(x, y)
    assert out["rho"] > 0.6 and out["low"] < out["rho"] < out["high"]
    assert drift.spearman(x[:10], y[:10])["rho"] is None
    assert drift.spearman(np.full(40, 1.0), y)["rho"] is None


# ------------------------------------------------------------------ daily series


def test_days_outside_import_coverage_are_missing_not_zero():
    start, end = date(2026, 1, 1), date(2026, 1, 10)
    when = datetime(2026, 1, 2, 3, 0, tzinfo=UTC)
    event = {"occurred_at": when, "local_date": when.date(), "hour": 3, "words": 5,
             "sentiment": 0.5, "intensity": 0.1, "first_person": 0.2, "engagement": 1}
    second = {**event, "occurred_at": when + timedelta(minutes=2)}
    series = daily.build_daily([event, second], {date(2026, 1, 3): {"mood": 7}},
                               [(date(2026, 1, 1), date(2026, 1, 5))], start, end)
    assert series["post_count"][:5].tolist() == [0, 2, 0, 0, 0]
    assert np.isnan(series["post_count"][5:]).all()
    assert series["late_night"][1] == 1.0 and series["burst"][1] == 0.5
    assert series["mood"][2] == 7 and np.isnan(series["mood"][3])
    assert np.isnan(series["sentiment"][0])
    heat = daily.hour_heatmap([event, second], start, end)
    assert heat[when.weekday()][3] > 0 and len(heat) == 7 and len(heat[0]) == 24


# ------------------------------------------------------------------ wording


def test_explanations_never_diagnose_and_always_offer_alternatives():
    rng = np.random.default_rng(8)
    n = 80
    series = {k: rng.normal(5, 1, n) for k in METRICS}
    series["sleep_hours"][-9:] -= 4
    result = drift.evaluate(series, _weekdays(n))
    banned = ("diagnos", "mania", "manic", "depress", "bipolar", "disorder", "you should",
              "symptom", "episode", "relapse")
    texts = [explain.PATTERN_TEXT[p] for p in explain.PATTERN_TEXT]
    for signal in result["signals"].values():
        out = explain.explain_signal(signal)
        assert out["alternatives"], signal.key
        texts += [out["summary"], out.get("confidence", ""), out["measures"]]
    texts.append(explain.self_report_context(result["signals"]))
    for text in texts:
        assert not any(word in text.lower() for word in banned), text
    assert "does not diagnose" in explain.DISCLAIMER
    sleep = explain.explain_signal(result["signals"]["sleep_hours"])
    assert sleep["direction"] == "lower" and "lower than your usual" in sleep["summary"]


# ------------------------------------------------------------------ synthetic data, study, meals


def test_synthetic_export_is_deterministic_and_contains_excluded_reposts():
    today = date(2026, 6, 1)
    a, b = synthetic.sample_export(today), synthetic.sample_export(today)
    assert a == b and len(a["items"]) > 300
    assert any(i["kind"] == "repost" for i in a["items"])
    assert len(synthetic.sample_checkins(today)) > 90


def test_study_description_shows_missing_days_and_uncertainty():
    out = study.describe([5, 6, None, 7, 5, None, 6, 6])
    assert out["recorded"] == 6 and out["missing"] == 2
    assert out["low"] <= out["median"] <= out["high"]
    few = study.describe([5, None, None])
    assert few["low"] is None and few["median"] == 5.0
    assert study.describe([None, None])["median"] is None

    today = date(2026, 6, 30)
    protocol = {"questions": [{"id": "ketones", "text": "Ketones", "kind": "number"},
                              {"id": "ok", "text": "Ok", "kind": "yesno"}],
                "phases": [{"name": "Baseline", "kind": "baseline", "start": "2026-06-01",
                            "end": "2026-06-10"},
                           {"name": "Observation", "kind": "observation", "start": "2026-06-11",
                            "end": None}]}
    entries = {date(2026, 6, d): {"mood": 5, "energy": 5, "sleep_hours": 7, "confounders": [],
                                  "adverse": "", "answers": {"ketones": 0.5, "ok": True}}
               for d in range(1, 9)}
    summary = study.summary_for(protocol, entries, today)
    base, obs = summary["phases"]
    assert base["days"] == 10 and base["entries"] == 8
    assert base["measures"]["ketones"]["missing"] == 2
    assert obs["days"] == 20 and obs["entries"] == 0
    assert "ok" not in summary["measures"]
    text = json.dumps(summary).lower()
    assert "cannot show that anything caused" in text
    assert not any(w in text for w in ("improved", "worked", "effective", "you should"))


def test_grocery_list_merges_ingredients_and_flags_listed_allergies():
    days = {date(2026, 1, 1): {"planned": [
        {"slot": "lunch", "name": "a", "ingredients": ["Spinach", "peanut butter"]},
        {"slot": "dinner", "name": "b", "ingredients": ["spinach ", "tofu"]}], "actual": []}}
    items = meals.build_grocery(days, ["Peanut"])
    by_name = {i["name"].lower(): i for i in items}
    assert by_name["spinach"]["count"] == 2
    assert by_name["peanut butter"]["allergy_match"] == "Peanut"
    assert by_name["tofu"]["allergy_match"] is None

    days[date(2026, 1, 1)]["actual"] = [{"slot": "lunch", "name": "a", "as_planned": True}]
    days[date(2026, 1, 2)] = {"planned": days[date(2026, 1, 1)]["planned"], "actual": []}
    out = meals.compare(days)
    assert out["planned"] == 4 and out["as_planned"] == 1 and out["days_without_record"] == 1
