"""Tests for the SQLite persistence layer."""

import json
import sqlite3
from datetime import date, datetime, timedelta

import pytest

from fingerpunch.storage.data_manager import (
    MIGRATIONS,
    SCHEMA_VERSION,
    DataManager,
    LengthPerformance,
    Session,
    count_streaks,
)


@pytest.fixture
def db(tmp_path):
    """A DataManager backed by a throwaway database."""
    return DataManager(db_path=str(tmp_path / "test.db"))


def make_stats(wpm=50.0, accuracy=95.0, time=30.0, total_chars=200, keystrokes=210, efficiency=95.0):
    return {
        'wpm': wpm,
        'accuracy': accuracy,
        'time': time,
        'total_chars': total_chars,
        'keystrokes': keystrokes,
        'efficiency': efficiency,
    }


def insert_session_at(db, date, wpm=50.0, accuracy=95.0, text_length=100):
    """Insert a session with an explicit date, which save_session cannot do."""
    with sqlite3.connect(db.db_path) as conn:
        conn.execute(
            'INSERT INTO sessions (date, wpm, accuracy, time_taken, total_chars,'
            ' keystrokes, efficiency, text_length, sample_text)'
            ' VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)',
            (date, wpm, accuracy, 30.0, 200, 210, 95.0, text_length, 'sample'),
        )
        conn.commit()


class TestSaveAndRetrieve:
    def test_saved_session_round_trips(self, db):
        db.save_session(make_stats(wpm=61.5, accuracy=97.25), 'hello world')

        sessions = db.get_all_sessions()
        assert len(sessions) == 1
        _id, _date, wpm, accuracy, time_taken, total_chars, keystrokes, efficiency, text_length, sample_text = sessions[0]
        assert wpm == 61.5
        assert accuracy == 97.25
        assert time_taken == 30.0
        assert total_chars == 200
        assert keystrokes == 210
        assert efficiency == 95.0
        assert text_length == len('hello world')
        assert sample_text == 'hello world'

    def test_sample_text_is_truncated_but_length_is_not(self, db):
        long_text = 'x' * 500
        db.save_session(make_stats(), long_text)

        session = db.get_all_sessions()[0]
        assert session[8] == 500, "text_length should record the true length"
        assert session[9] == 'x' * 200, "only the first 200 chars are stored"

    def test_get_all_sessions_is_empty_for_a_new_database(self, db):
        assert db.get_all_sessions() == []

    def test_get_all_sessions_respects_limit(self, db):
        for i in range(5):
            insert_session_at(db, f'2026-01-0{i + 1}T10:00:00')

        assert len(db.get_all_sessions()) == 5
        assert len(db.get_all_sessions(limit=2)) == 2

    def test_get_all_sessions_orders_newest_first(self, db):
        insert_session_at(db, '2026-01-01T10:00:00', wpm=10.0)
        insert_session_at(db, '2026-03-01T10:00:00', wpm=30.0)
        insert_session_at(db, '2026-02-01T10:00:00', wpm=20.0)

        assert [s[2] for s in db.get_all_sessions()] == [30.0, 20.0, 10.0]


def legacy_database(path):
    with sqlite3.connect(path) as conn:
        conn.execute(
            'CREATE TABLE sessions (id INTEGER PRIMARY KEY AUTOINCREMENT, date TEXT NOT NULL,'
            ' wpm REAL NOT NULL, accuracy REAL NOT NULL, time_taken REAL NOT NULL,'
            ' total_chars INTEGER NOT NULL, keystrokes INTEGER NOT NULL, efficiency REAL NOT NULL,'
            ' text_length INTEGER NOT NULL, sample_text TEXT)'
        )
        conn.execute('CREATE TABLE settings (key TEXT PRIMARY KEY, value TEXT)')
        conn.execute(
            'CREATE TABLE streaks (id INTEGER PRIMARY KEY AUTOINCREMENT, date TEXT NOT NULL,'
            ' sessions_count INTEGER DEFAULT 0, current_streak INTEGER DEFAULT 0,'
            ' longest_streak INTEGER DEFAULT 0)'
        )
        conn.commit()
    return path


class TestRowTypes:
    def test_sessions_come_back_as_named_rows(self, db):
        db.save_session(make_stats(wpm=61.25, accuracy=93.46), "sample text")

        session = db.get_all_sessions()[0]

        assert isinstance(session, Session)
        assert session.wpm == 61.25
        assert session.accuracy == 93.46
        assert session.sample_text == "sample text"

    def test_named_and_positional_access_agree(self, db):
        db.save_session(make_stats())

        session = db.get_all_sessions()[0]

        assert session[1] == session.date
        assert session[2] == session.wpm
        assert session[7] == session.efficiency

    def test_performance_by_length_rows_are_named(self, db):
        insert_session_at(db, datetime.now().isoformat(), text_length=50)

        row = db.get_performance_by_length()[0]

        assert isinstance(row, LengthPerformance)
        assert row.text_length == 50
        assert row.test_count == 1

    def test_a_new_column_does_not_disturb_the_session_row(self, db):
        db.save_session(make_stats(wpm=61.25), "sample text")
        with sqlite3.connect(db.db_path) as conn:
            conn.execute('ALTER TABLE sessions ADD COLUMN hand_position_score REAL')
            conn.commit()

        session = db.get_all_sessions()[0]

        assert len(session) == len(Session._fields)
        assert session.wpm == 61.25
        assert session.sample_text == "sample text"

    def test_export_and_import_survive_a_new_column(self, db, tmp_path):
        db.save_session(make_stats(wpm=61.25), "sample text")
        for target in (db, ):
            with sqlite3.connect(target.db_path) as conn:
                conn.execute('ALTER TABLE sessions ADD COLUMN hand_position_score REAL')
                conn.commit()
        export = tmp_path / "export.json"
        db.export_data(str(export))

        fresh = DataManager(str(tmp_path / "fresh.db"))
        with sqlite3.connect(fresh.db_path) as conn:
            conn.execute('ALTER TABLE sessions ADD COLUMN hand_position_score REAL')
            conn.commit()
        fresh.import_data(str(export))

        imported = fresh.get_all_sessions()
        assert len(imported) == 1
        original = db.get_all_sessions()[0]
        for field in Session._fields:
            if field == "id":
                continue
            assert getattr(imported[0], field) == getattr(original, field), field


class TestMigrations:
    def test_a_fresh_database_is_stamped_at_the_current_version(self, db):
        assert db.schema_version() == SCHEMA_VERSION

    def test_the_version_is_the_number_of_migrations(self):
        assert SCHEMA_VERSION == len(MIGRATIONS)

    def test_a_legacy_database_is_brought_up_to_date(self, tmp_path):
        path = legacy_database(str(tmp_path / "legacy.db"))
        with sqlite3.connect(path) as conn:
            assert conn.execute('PRAGMA user_version').fetchone()[0] == 0

        assert DataManager(path).schema_version() == SCHEMA_VERSION

    def test_migrating_a_legacy_database_preserves_its_sessions(self, tmp_path):
        path = legacy_database(str(tmp_path / "legacy.db"))
        with sqlite3.connect(path) as conn:
            conn.execute(
                'INSERT INTO sessions (date, wpm, accuracy, time_taken, total_chars,'
                ' keystrokes, efficiency, text_length, sample_text)'
                " VALUES ('2026-03-01T10:00:00', 55.0, 97.0, 30.0, 200, 210, 95.0, 50, 'kept')",
            )
            conn.commit()

        sessions = DataManager(path).get_all_sessions()

        assert len(sessions) == 1
        assert sessions[0][9] == 'kept'

    def test_the_old_streaks_table_is_dropped(self, tmp_path):
        path = legacy_database(str(tmp_path / "legacy.db"))
        with sqlite3.connect(path) as conn:
            conn.execute(
                'INSERT INTO streaks (date, sessions_count, current_streak, longest_streak)'
                " VALUES ('2026-03-01', 1, 9, 9)",
            )
            conn.commit()

        DataManager(path)

        with sqlite3.connect(path) as conn:
            tables = {row[0] for row in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        assert 'streaks' not in tables

    def test_reopening_a_current_database_runs_no_migrations(self, db, monkeypatch):
        ran = []
        monkeypatch.setattr(
            'fingerpunch.storage.data_manager.MIGRATIONS',
            [lambda conn, step=step: ran.append(step) for step in range(SCHEMA_VERSION)],
        )

        DataManager(db.db_path)

        assert ran == []

    def test_only_the_outstanding_migrations_run(self, tmp_path, monkeypatch):
        path = str(tmp_path / "partial.db")
        legacy_database(path)
        with sqlite3.connect(path) as conn:
            conn.execute('PRAGMA user_version = 1')
            conn.commit()
        ran = []
        monkeypatch.setattr(
            'fingerpunch.storage.data_manager.MIGRATIONS',
            [lambda conn, step=step: ran.append(step) for step in range(1, SCHEMA_VERSION + 1)],
        )

        DataManager(path)

        assert ran == list(range(2, SCHEMA_VERSION + 1))

    def test_opening_the_same_database_repeatedly_is_stable(self, tmp_path):
        path = str(tmp_path / "repeat.db")
        for _ in range(3):
            DataManager(path)

        with sqlite3.connect(path) as conn:
            assert conn.execute('PRAGMA user_version').fetchone()[0] == SCHEMA_VERSION
            tables = {row[0] for row in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        assert {'sessions', 'settings'} <= tables


class TestDeleteSession:
    def test_deleting_removes_only_that_session(self, db):
        db.save_session(make_stats(wpm=40.0))
        db.save_session(make_stats(wpm=90.0))
        doomed = db.get_all_sessions()[0][0]

        assert db.delete_session(doomed) is True

        remaining = db.get_all_sessions()
        assert len(remaining) == 1
        assert remaining[0][0] != doomed

    def test_deleting_a_missing_session_reports_nothing_removed(self, db):
        db.save_session(make_stats())

        assert db.delete_session(9999) is False
        assert len(db.get_all_sessions()) == 1

    def test_deleting_from_an_empty_database_is_harmless(self, db):
        assert db.delete_session(1) is False

    def test_aggregates_reflect_the_deletion(self, db):
        db.save_session(make_stats(wpm=40.0))
        db.save_session(make_stats(wpm=900.0))
        outlier = next(s[0] for s in db.get_all_sessions() if s[2] == 900.0)

        db.delete_session(outlier)

        assert db.get_session_stats()["best_wpm"] == 40.0

    def test_personal_bests_reflect_the_deletion(self, db):
        db.save_session(make_stats(wpm=40.0))
        db.save_session(make_stats(wpm=900.0))
        outlier = next(s[0] for s in db.get_all_sessions() if s[2] == 900.0)

        db.delete_session(outlier)

        assert db.get_personal_bests()["best_wpm"]["value"] == 40.0

    def test_streaks_recalculate_after_a_deletion(self, db):
        insert_session_at(db, (datetime.now() - timedelta(days=1)).isoformat())
        insert_session_at(db, datetime.now().isoformat())
        assert db.get_streak_info()["current_streak"] == 2

        yesterday = (datetime.now() - timedelta(days=1)).date().isoformat()
        doomed = next(s[0] for s in db.get_all_sessions() if s[1].startswith(yesterday))
        db.delete_session(doomed)

        assert db.get_streak_info()["current_streak"] == 1


class TestSessionStats:
    def test_empty_database_returns_zeros_rather_than_none(self, db):
        stats = db.get_session_stats()

        assert stats == {
            'total_sessions': 0,
            'avg_wpm': 0,
            'best_wpm': 0,
            'avg_accuracy': 0,
            'best_accuracy': 0,
            'total_time': 0,
        }

    def test_single_session_makes_average_equal_best(self, db):
        db.save_session(make_stats(wpm=42.0, accuracy=91.0))

        stats = db.get_session_stats()

        assert stats['total_sessions'] == 1
        assert stats['avg_wpm'] == stats['best_wpm'] == 42.0
        assert stats['avg_accuracy'] == stats['best_accuracy'] == 91.0

    def test_aggregates_across_sessions(self, db):
        insert_session_at(db, '2026-01-01T10:00:00', wpm=40.0, accuracy=90.0)
        insert_session_at(db, '2026-01-02T10:00:00', wpm=60.0, accuracy=100.0)

        stats = db.get_session_stats()

        assert stats['total_sessions'] == 2
        assert stats['avg_wpm'] == 50.0
        assert stats['best_wpm'] == 60.0
        assert stats['avg_accuracy'] == 95.0
        assert stats['best_accuracy'] == 100.0
        assert stats['total_time'] == 60.0

    def test_averages_are_rounded_to_one_decimal_place(self, db):
        insert_session_at(db, '2026-01-01T10:00:00', wpm=40.0, accuracy=90.0)
        insert_session_at(db, '2026-01-02T10:00:00', wpm=41.0, accuracy=91.0)
        insert_session_at(db, '2026-01-03T10:00:00', wpm=41.0, accuracy=91.0)

        stats = db.get_session_stats()

        assert stats['avg_wpm'] == 40.7, "40.666... rounds to one decimal place"
        assert stats['avg_accuracy'] == 90.7


class TestSettings:
    @pytest.mark.parametrize("value", [42, "a string", 3.5, True, None, {"a": 1}, [1, 2, 3]])
    def test_settings_round_trip_json_types(self, db, value):
        db.save_setting('key', value)

        assert db.get_setting('key') == value

    def test_missing_setting_returns_the_default(self, db):
        assert db.get_setting('nope') is None
        assert db.get_setting('nope', default='fallback') == 'fallback'

    def test_saving_the_same_key_overwrites(self, db):
        db.save_setting('theme', 'dark')
        db.save_setting('theme', 'light')

        assert db.get_setting('theme') == 'light'


class TestPersonalBests:
    def test_empty_database_reports_zero_with_no_dates(self, db):
        bests = db.get_personal_bests()

        for key in ('best_wpm', 'best_accuracy', 'best_efficiency', 'most_chars'):
            assert bests[key]['value'] == 0
            assert bests[key]['date'] is None

    def test_best_is_reported_with_the_date_it_was_achieved(self, db):
        insert_session_at(db, '2026-01-01T10:00:00', wpm=40.0)
        insert_session_at(db, '2026-06-15T10:00:00', wpm=95.0)
        insert_session_at(db, '2026-02-01T10:00:00', wpm=55.0)

        bests = db.get_personal_bests()

        assert bests['best_wpm']['value'] == 95.0
        assert bests['best_wpm']['date'] == '2026-06-15T10:00:00'


class TestImprovementMetrics:
    def test_fewer_than_two_sessions_yields_zeros(self, db):
        assert db.get_improvement_metrics()['wpm_improvement'] == 0

        db.save_session(make_stats())
        assert db.get_improvement_metrics()['wpm_improvement'] == 0

    def test_improvement_is_positive_when_later_sessions_are_faster(self, db):
        insert_session_at(db, '2026-01-01T10:00:00', wpm=30.0, accuracy=80.0)
        insert_session_at(db, '2026-02-01T10:00:00', wpm=70.0, accuracy=95.0)

        metrics = db.get_improvement_metrics()

        assert metrics['wpm_improvement'] == 40.0
        assert metrics['accuracy_improvement'] == 15.0

    def test_improvement_is_negative_when_performance_declines(self, db):
        insert_session_at(db, '2026-01-01T10:00:00', wpm=70.0)
        insert_session_at(db, '2026-02-01T10:00:00', wpm=30.0)

        assert db.get_improvement_metrics()['wpm_improvement'] == -40.0

    def test_consistency_score_stays_within_bounds(self, db):
        for i, wpm in enumerate([10.0, 90.0, 20.0, 80.0]):
            insert_session_at(db, f'2026-01-0{i + 1}T10:00:00', wpm=wpm)

        score = db.get_improvement_metrics()['consistency_score']

        assert 0 <= score <= 100


class TestPerformanceByLength:
    def test_empty_database_returns_no_buckets(self, db):
        assert db.get_performance_by_length() == []

    def test_sessions_group_into_one_bucket_per_length(self, db):
        insert_session_at(db, '2026-01-01T10:00:00', wpm=40.0, text_length=50)
        insert_session_at(db, '2026-01-02T10:00:00', wpm=60.0, text_length=50)
        insert_session_at(db, '2026-01-03T10:00:00', wpm=80.0, text_length=100)

        rows = db.get_performance_by_length()

        assert [r[0] for r in rows] == [50, 100], "buckets are ordered by length"
        assert rows[0][1] == 50.0, "average WPM within the 50-word bucket"
        assert rows[0][2] == 60.0, "best WPM within the 50-word bucket"
        assert rows[0][5] == 2, "two sessions in the 50-word bucket"


DEC = {day: date(2026, 12, day) for day in range(1, 32)}


class TestCountStreaks:
    def test_no_days_means_no_streak(self):
        assert count_streaks([], DEC[6]) == {'current_streak': 0, 'longest_streak': 0}

    def test_practising_today_extends_the_run(self):
        info = count_streaks([DEC[1], DEC[2], DEC[3]], DEC[3])

        assert info == {'current_streak': 3, 'longest_streak': 3}

    def test_yesterday_keeps_the_streak_alive_until_today_ends(self):
        assert count_streaks([DEC[1], DEC[2], DEC[3]], DEC[4])['current_streak'] == 3

    def test_a_missed_day_breaks_the_current_streak_but_not_the_longest(self):
        info = count_streaks([DEC[1], DEC[2], DEC[3]], DEC[6])

        assert info == {'current_streak': 0, 'longest_streak': 3}

    def test_the_streak_stays_broken_weeks_later(self):
        assert count_streaks([DEC[1], DEC[2], DEC[3]], DEC[20])['current_streak'] == 0

    def test_a_new_run_after_a_gap_starts_from_one(self):
        info = count_streaks([DEC[1], DEC[2], DEC[3], DEC[6]], DEC[6])

        assert info == {'current_streak': 1, 'longest_streak': 3}

    def test_the_longest_run_can_be_the_current_one(self):
        days = [DEC[1], DEC[5], DEC[6], DEC[7], DEC[8]]

        assert count_streaks(days, DEC[8]) == {'current_streak': 4, 'longest_streak': 4}

    def test_days_after_today_are_ignored(self):
        info = count_streaks([DEC[2], DEC[3], DEC[25], DEC[26]], DEC[3])

        assert info == {'current_streak': 2, 'longest_streak': 2}

    def test_a_run_spans_a_month_boundary(self):
        days = [date(2026, 2, 27), date(2026, 2, 28), date(2026, 3, 1)]

        assert count_streaks(days, date(2026, 3, 1))['current_streak'] == 3

    def test_repeated_days_count_once(self):
        assert count_streaks([DEC[2], DEC[2], DEC[3]], DEC[3])['current_streak'] == 2


class TestStreaks:
    def test_empty_database_reports_no_streak(self, db):
        assert db.get_streak_info() == {'current_streak': 0, 'longest_streak': 0}

    def test_a_saved_session_starts_a_streak_today(self, db):
        db.save_session(make_stats())

        assert db.get_streak_info()['current_streak'] == 1

    def test_several_sessions_in_one_day_count_once(self, db):
        for _ in range(3):
            db.save_session(make_stats())

        assert db.get_streak_info() == {'current_streak': 1, 'longest_streak': 1}

    def test_reading_on_a_later_day_sees_the_gap_without_any_new_write(self, db):
        for day in (1, 2, 3):
            insert_session_at(db, datetime(2026, 12, day, 10).isoformat())
        assert db.get_streak_info(today=DEC[3])['current_streak'] == 3

        assert db.get_streak_info(today=DEC[6]) == {'current_streak': 0, 'longest_streak': 3}
        assert db.get_streak_info(today=DEC[20]) == {'current_streak': 0, 'longest_streak': 3}

    def test_deleting_an_unrelated_old_session_changes_nothing(self, db):
        insert_session_at(db, datetime(2026, 11, 1, 10).isoformat())
        for day in (4, 5):
            insert_session_at(db, datetime(2026, 12, day, 10).isoformat())
        before = db.get_streak_info(today=DEC[6])

        old = next(s.id for s in db.get_all_sessions() if s.date.startswith('2026-11-01'))
        db.delete_session(old)

        assert db.get_streak_info(today=DEC[6]) == before == {'current_streak': 2, 'longest_streak': 2}

    def test_reading_the_streak_writes_nothing(self, db):
        insert_session_at(db, datetime.now().isoformat())

        db.get_streak_info()

        with sqlite3.connect(db.db_path) as conn:
            tables = {row[0] for row in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        assert 'streaks' not in tables


class TestExportImport:
    def test_every_field_survives_the_round_trip(self, db, tmp_path):
        db.save_session(
            make_stats(wpm=61.25, accuracy=93.46, time=41.5, total_chars=237,
                       keystrokes=259, efficiency=88.4),
            "a distinctive sample",
        )
        export = tmp_path / "export.json"
        db.export_data(str(export))

        fresh = DataManager(str(tmp_path / "fresh.db"))
        fresh.import_data(str(export))

        original = db.get_all_sessions()[0]
        imported = fresh.get_all_sessions()[0]
        for field in Session._fields:
            if field == "id":
                continue
            assert getattr(imported, field) == getattr(original, field), field

    def test_exported_data_can_be_imported_into_a_fresh_database(self, db, tmp_path):
        db.save_session(make_stats(wpm=55.0), 'hello')
        db.save_session(make_stats(wpm=65.0), 'world')
        export_path = tmp_path / 'export.json'

        db.export_data(str(export_path))
        restored = DataManager(db_path=str(tmp_path / 'restored.db'))
        restored.import_data(str(export_path))

        assert sorted(s[2] for s in restored.get_all_sessions()) == [55.0, 65.0]

    def test_export_writes_readable_json(self, db, tmp_path):
        db.save_session(make_stats())
        export_path = tmp_path / 'export.json'

        db.export_data(str(export_path))

        payload = json.loads(export_path.read_text())
        assert payload['stats']['total_sessions'] == 1
        assert len(payload['sessions']) == 1


class TestSchemaResilience:
    def test_initialising_an_existing_database_is_safe(self, tmp_path):
        path = str(tmp_path / 'reopen.db')
        first = DataManager(db_path=path)
        first.save_session(make_stats(wpm=44.0))

        second = DataManager(db_path=path)

        assert len(second.get_all_sessions()) == 1
        assert second.get_all_sessions()[0][2] == 44.0
