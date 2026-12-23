"""How the retained history is stored: full archives, the file of earlier versions, deferred saves.

Only invented records in temporary folders are used. No real agent log or archive is read.
"""
import json
import os
from pathlib import Path
import shutil
import time
import unittest
from unittest.mock import patch

from pler.usage import archive, discovery, packed, preferences, scan
from pler.usage.cache import FileCache
from pler.usage.records import total
from test_archive import claude_rows, codex_rows
from test_logs import write_jsonl
import tempfile

DAY = 86400


class StorageTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.claude = self.root / 'claude' / 'projects'
        self.codex = self.root / 'codex' / 'sessions'
        self.claude.mkdir(parents=True)
        self.codex.mkdir(parents=True)
        (self.codex.parent / 'archived_sessions').mkdir()
        self.cache = self.root / 'cache'
        environment = patch.dict(os.environ, CLAUDE_CONFIG_DIR=str(self.claude.parent), CODEX_HOME=str(self.codex.parent),
                                 PLER_CACHE_DIR=str(self.cache))
        environment.start()
        self.addCleanup(environment.stop)

    def log(self, number, amount=100, more=0):
        """One invented Codex conversation in its own file."""
        path = self.codex / ('rollout-%02d.jsonl' % number)
        rows = codex_rows('session-%d' % number, amount=amount, output=0, response='reply-%d' % number)
        rows += [codex_rows(amount=1, output=0, response='more-%d-%d' % (number, i))[-1] for i in range(more)]
        write_jsonl(path, rows)
        return path

    def totals(self):
        sessions, details = scan()
        return {s.session_id: total(s.tokens) for s in sessions}, details

    def stored(self, name=archive.FILENAME):
        path = self.cache / name
        return json.loads(path.read_text('utf-8')) if path.exists() else None

    def sources(self):
        return {Path(entry['source']).name for entry in self.stored()['files'].values()}

    def as_earlier_version(self, keep=False):
        """Rewrites the stored history the way versions up to 0.9.35 keep it; `keep` leaves the current file too."""
        files = {}
        for key, entry in self.stored()['files'].items():
            files[key] = {name: entry[name] for name in ('agent', 'source', 'root', 'reader_key', 'last_seen', 'incomplete')}
            files[key].update(rows=packed.unpacked(entry), checksum=entry['checksum'])
        (self.cache / archive.LEGACY).write_bytes(archive._encoded(dict(format=1, files=files)))
        if not keep:
            (self.cache / archive.FILENAME).unlink()

    def limit(self, entries):
        """A file limit that exactly this many of the stored logs fit into."""
        files = self.stored()['files']
        chosen = dict(sorted(files.items(), key=lambda item: item[1]['source'])[:entries])
        view = archive.Archive()
        return patch.object(archive, 'MAX_BYTES', len(view._encode(chosen)) + 40)


class FullArchiveTests(StorageTests):
    def test_a_full_archive_never_stops_a_read_and_every_log_in_place_is_counted(self):
        # Until 0.9.35 the read after an eviction ended with KeyError('incomplete'): the page kept its old numbers,
        # and a fresh start showed none.
        for number in range(6):
            self.log(number)
        expected, _ = self.totals()
        with self.limit(3):
            for amount in (200, 300, 400):
                self.log(5, amount)
                found, details = self.totals()
                self.assertEqual(found, dict(expected, **{'session-5': amount}))
                self.assertEqual((details['archive']['errors'], details['archive']['stored_files']), (0, 3))
                # The rows of a log in place are not lost by leaving the archive.
                self.assertEqual(details['archive']['evicted_files'], 0)
                self.assertLessEqual((self.cache / archive.FILENAME).stat().st_size, archive.MAX_BYTES)

    def test_a_full_archive_gives_up_copies_of_logs_in_place_before_the_rows_of_a_deleted_one(self):
        paths = [self.log(number) for number in range(6)]
        expected, _ = self.totals()
        for path in paths[:2]:
            path.unlink()
        with self.limit(3):
            for amount in (200, 300):
                self.log(5, amount)
                found, details = self.totals()
                self.assertEqual(found, dict(expected, **{'session-5': amount}))
                self.assertEqual(details['archive']['evicted_files'], 0)
                self.assertTrue({'rollout-00.jsonl', 'rollout-01.jsonl'} <= self.sources())
        # Only when deleted logs alone exceed the limit does the oldest of them go, and that is reported.
        for path in paths[2:]:
            path.unlink()
        with self.limit(3):
            found, details = self.totals()
        self.assertEqual((len(found), details['archive']['evicted_files'], details['archive']['stored_files']), (3, 3, 3))

    def test_a_log_that_disappears_without_its_copy_is_recovered_from_the_reader_cache(self):
        paths = [self.log(number) for number in range(4)]
        expected, _ = self.totals()
        with self.limit(2):
            self.log(0, 100, more=1)
            expected['session-0'] += 1
            self.assertEqual(self.totals()[0], expected)
            missing = next(path for path in paths if path.name not in self.sources())
            missing.unlink()
            with patch.object(Path, 'open', self.refuse(missing)):
                found, details = self.totals()
            self.assertEqual(found, expected)
            self.assertIn(missing.name, self.sources())
            self.assertEqual((details['archive']['archive_files'], details['archive']['evicted_files']), (1, 0))

    def refuse(self, missing):
        original = Path.open
        def opened(path, *args, **kwargs):
            if path == missing:
                raise AssertionError('deleted log opened')
            return original(path, *args, **kwargs)
        return opened

    def test_rows_and_their_unpacked_size_are_limited_too(self):
        for path in [self.log(number) for number in range(4)]:
            pass
        self.totals()
        files = self.stored()['files'].values()
        largest = max(entry['size'] for entry in files)
        for path in self.codex.glob('*.jsonl'):
            path.unlink()
        for name, value in (('MAX_ROWS', 6), ('MAX_ROW_BYTES', 2 * largest)):
            with self.subTest(limit=name), patch.object(archive, name, value):
                self.assertEqual(archive.Archive().info()['stored_files'], 4)
                view = archive.Archive()
                view.finish(write=False)
                self.assertEqual((len(view.entries), view.evicted), (2, 2))


class EarlierFileTests(StorageTests):
    def seed(self):
        self.gone, self.kept = self.log(1), self.log(2, 200)
        write_jsonl(self.claude / 'invented' / 'session.jsonl', claude_rows())
        self.expected, _ = self.totals()
        self.as_earlier_version()
        self.gone.unlink()

    def test_history_of_an_earlier_version_is_taken_in_once_and_its_file_is_left_alone(self):
        self.seed()
        earlier = (self.cache / archive.LEGACY).read_bytes()
        self.assertEqual(archive.archive_info()['stored_files'], 3)
        found, details = self.totals()
        self.assertEqual(found, self.expected)
        self.assertEqual((details['archive']['archive_files'], details['archive']['errors']), (1, 0))
        self.assertEqual((self.cache / archive.LEGACY).read_bytes(), earlier)
        # The next read has no reason to open the large file again.
        with patch.object(archive, '_earlier', side_effect=AssertionError('taken in twice')):
            self.assertEqual(self.totals()[0], self.expected)

    def test_what_the_released_versions_stored_is_not_the_work_of_an_old_reader(self):
        # The key under which 0.9.32 to 0.9.35 stored their rows. After an edit to a reader module, compare the rows of
        # both versions: renew the fingerprints in usage._COMPATIBLE_PROJECTIONS when they are equal, otherwise remove
        # them together with this test. A silent miss marks the history of every deleted log and reads all others anew.
        self.seed()
        released = {'claude-code': '35a98963784ab403', 'codex': 'f4b0bf9c6a7883aa'}
        self.assertEqual({entry['agent']: entry['reader_key'] for entry in self.stored(archive.LEGACY)['files'].values()},
                         released)
        self.assertEqual({agent: self.stored(name)['key'] for agent, name in
                          (('claude-code', 'claude.json'), ('codex', 'codex.json'))}, released)
        found, details = self.totals()
        self.assertEqual((found, details['archive']['archive_files'], details['archive']['old_parser_files']),
                         (self.expected, 1, 0))

    def test_the_file_of_an_earlier_version_goes_after_the_time_a_rollback_may_need_it(self):
        self.seed()
        self.totals()
        path = self.cache / archive.LEGACY
        for age, kept in ((archive.LEGACY_DAYS - 1, True), (archive.LEGACY_DAYS + 1, False)):
            old = time.time() - age * DAY
            os.utime(str(path), (old, old))
            self.log(3, 300 + age)
            found, details = self.totals()
            self.assertEqual(found, dict(self.expected, **{'session-3': 300 + age}))
            self.assertEqual((path.exists(), details['archive']['errors']), (kept, 0))

    def test_rows_that_an_earlier_version_adds_after_a_rollback_are_taken_in_again(self):
        self.seed()
        self.totals()
        # The restored older version reads its own file, finds a new log and writes that file.
        extra = self.log(4, 400)
        self.totals()
        self.as_earlier_version(keep=True)
        value = self.stored()
        value['files'] = {key: entry for key, entry in value['files'].items() if entry['source'] != str(extra)}
        body = packed.seal(dict(format=2, generation=0, legacy=value['legacy']), 'files', value['files'])
        (self.cache / archive.FILENAME).write_text(body, 'ascii')
        for name in ('codex.json', 'claude.json'):
            (self.cache / name).unlink(missing_ok=True)
        extra.unlink()
        found, _ = self.totals()
        self.assertEqual(found, dict(self.expected, **{'session-4': 400}))

    def test_a_deletion_by_an_earlier_version_also_covers_the_file_it_does_not_know(self):
        self.seed()
        self.totals()
        self.assertEqual(len(self.stored()['files']), 3)
        # An older version raises the generation, removes its own file and rebuilds its caches from the logs in place.
        (self.cache / archive.GENERATION).write_text('{"generation":1}', 'utf-8')
        (self.cache / archive.LEGACY).unlink()
        for name in ('codex.json', 'claude.json'):
            (self.cache / name).unlink(missing_ok=True)
        found, details = self.totals()
        del self.expected['session-1']
        self.assertEqual(found, self.expected)
        self.assertEqual((details['archive']['stored_files'], details['archive']['errors']), (2, 0))
        self.assertNotIn(self.gone.name, self.sources())

    def test_clearing_removes_both_files_and_nothing_brings_the_rows_back(self):
        self.seed()
        self.totals()
        cleared = archive.clear_archive()
        self.assertEqual((cleared['ok'], cleared['cleared_files']), (True, 3))
        self.assertFalse((self.cache / archive.LEGACY).exists() or (self.cache / archive.FILENAME).exists())
        found, _ = self.totals()  # the reader cache still names the deleted log
        del self.expected['session-1']
        self.assertEqual(found, self.expected)
        self.assertNotIn(self.gone.name, self.sources())

    def test_a_damaged_earlier_file_costs_only_what_is_damaged(self):
        self.seed()
        path = self.cache / archive.LEGACY
        value = json.loads(path.read_text('utf-8'))
        next(entry for entry in value['files'].values() if entry['source'] == str(self.kept))['checksum'] = '0' * 64
        path.write_bytes(archive._encoded(value))
        for name in ('codex.json', 'claude.json'):
            (self.cache / name).unlink(missing_ok=True)
        found, details = self.totals()
        self.assertEqual(found, self.expected)  # the damaged copy belongs to a log that is still there
        self.assertEqual(details['archive']['errors'], 1)
        self.assertEqual(self.totals()[1]['archive']['errors'], 0)

    def test_choosing_retention_again_keeps_what_an_earlier_version_stored(self):
        self.seed()
        self.totals()
        for enabled in (False, True):
            self.assertTrue(archive.set_retention(enabled)['ok'])
        found, details = self.totals()
        self.assertEqual(found, self.expected)
        self.assertEqual(details['archive']['errors'], 0)


class StoredEntryTests(StorageTests):
    def test_one_changed_entry_is_dropped_and_the_others_still_count(self):
        paths = [self.log(number) for number in range(3)]
        expected, _ = self.totals()
        for path in paths:
            path.unlink()
        for name in ('codex.json', 'claude.json'):
            (self.cache / name).unlink(missing_ok=True)
        value = self.stored()
        entry = next(entry for entry in value['files'].values() if entry['source'] == str(paths[1]))
        rows = packed.unpacked(entry)
        rows[2]['payload']['usage']['input_tokens'] = 10**6
        entry.update(packed.pack(rows), checksum=entry['checksum'])
        (self.cache / archive.FILENAME).write_text(json.dumps(value, separators=(',', ':')), 'ascii')
        found, details = self.totals()
        del expected['session-1']
        self.assertEqual(found, expected)
        self.assertEqual(details['archive']['errors'], 1)

    def test_an_untouched_file_is_checked_with_one_digest_and_rows_are_opened_only_when_they_are_read(self):
        path = self.log(1)
        self.log(2)
        self.totals()
        with patch.object(archive.packed, 'unpack', side_effect=AssertionError('opened without need')):
            view = archive.Archive()
        self.assertEqual((len(view.entries), view.errors), (2, 0))
        path.unlink()
        with patch.object(archive, 'packed', wraps=packed) as opened:
            self.totals()
            self.assertEqual(opened.unpacked.call_count, 1)  # only the deleted log's

    def test_stored_rows_are_shared_with_the_reader_cache_but_not_compressed_twice(self):
        self.log(1)
        with patch.object(packed.zlib, 'compress', wraps=packed.zlib.compress) as compressed:
            self.totals()
            self.assertEqual(compressed.call_count, 1)
        with patch.object(packed.zlib, 'compress', side_effect=AssertionError('compressed again')):
            self.totals()


class DeferredSaveTests(StorageTests):
    def view(self, paths, previous=None, now=None):
        manifest = discovery.Manifest()
        manifest.select(self.codex)
        view = archive.Archive(previous=previous, now=now)
        view.prepare('codex', paths, manifest, 'reader')
        return view

    def test_an_unsaved_observation_reaches_the_next_scan_and_is_saved_at_once_when_its_log_is_gone(self):
        path = self.log(1)
        first = self.view([path])
        first.observe('codex', path, codex_rows('session-1'))
        self.assertEqual(first.finish(write=False)['stored_files'], 1)
        self.assertIsNone(self.stored())
        second = self.view([path], first)
        self.assertEqual(len(second.unsaved()), 1)
        second.finish(write=False)
        self.assertIsNone(self.stored())
        path.unlink()
        third = self.view([], second)
        self.assertEqual([str(p) for p in third.replay('codex')], [str(path)])
        third.finish(write=False)
        self.assertEqual(self.sources(), {path.name})
        fourth = self.view([], third)
        with patch.object(archive, '_write', side_effect=AssertionError('nothing changed')):
            fourth.finish()

    def test_what_another_process_saved_meanwhile_is_kept(self):
        one, two = self.log(1), self.log(2)
        first = self.view([one, two])
        first.observe('codex', one, codex_rows('session-1'))
        first.finish(write=False)
        other = self.view([one, two])
        other.observe('codex', two, codex_rows('session-2'))
        other.finish()
        second = self.view([one, two], first)
        second.finish()
        self.assertEqual(self.sources(), {one.name, two.name})
        # A scan that began before the other's save merges it as well.
        third, fourth = self.view([one, two]), self.view([one, two])
        three = self.log(3)
        third.observe('codex', three, codex_rows('session-3')); third.finish()
        four = self.log(4)
        fourth.observe('codex', four, codex_rows('session-4')); fourth.finish()
        self.assertEqual(len(self.sources()), 4)

    def test_nothing_unsaved_survives_a_deletion_or_a_changed_choice(self):
        path = self.log(1)
        for change in (archive.clear_archive, lambda: archive.set_retention(False)):
            view = self.view([path])
            view.observe('codex', path, codex_rows('session-1'))
            view.finish(write=False)
            self.assertTrue(change()['ok'])
            self.assertEqual(self.view([path], view).entries, {})
            self.assertTrue(view.finish()['stale_snapshot'])
            self.assertIsNone(self.stored())

    def test_an_unread_log_is_still_seen_so_its_copy_does_not_age(self):
        path = self.log(1)
        self.totals()
        entry = next(iter(self.stored()['files'].values()))
        later = entry['last_seen'] + 2 * DAY
        view = self.view([path], now=later)
        view.keys['codex'] = entry['reader_key']
        view.seen('codex', path)
        view.finish()
        self.assertEqual(next(iter(self.stored()['files'].values()))['last_seen'], later)


if __name__ == '__main__':
    unittest.main()
