"""The page's refresh reuses its previous sessions only while every input is unchanged."""
import json
import os
from pathlib import Path
import shutil
import tempfile
import unittest
from unittest.mock import patch

from pler.dashboard import UsageDashboard
from pler.usage import Rescan, archive, claude_code, codex, scan
from pler.usage.records import total
from test_logs import USAGE, claude_reply, codex_rows, write_jsonl


class RescanTests(unittest.TestCase):
    def setUp(self):
        self.temp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, str(self.temp), True)
        self.cache = self.temp / 'cache'
        self.claude = self.temp / 'claude' / 'projects'
        self.codex = self.temp / 'codex' / 'sessions'
        (self.codex.parent / 'archived_sessions').mkdir(parents=True)
        self.codex.mkdir(parents=True)
        env = patch.dict(os.environ, PLER_CACHE_DIR=str(self.cache), CLAUDE_CONFIG_DIR=str(self.claude.parent),
                         CODEX_HOME=str(self.codex.parent))
        env.start(); self.addCleanup(env.stop)
        self.log = self.claude / 'shop' / 's1.jsonl'
        write_jsonl(self.log, [claude_reply('s1', 'm1', 'r1', USAGE, [], '2026-10-20T10:00:00Z')])
        self.memo = Rescan()

    def read(self):
        """Sessions, and whether the logs were merged again."""
        with patch.object(claude_code, 'read', wraps=claude_code.read) as claude, \
                patch.object(codex, 'read', wraps=codex.read) as rollouts:
            sessions, details = self.memo()
        self.assertEqual(claude.called, rollouts.called)
        return sessions, details, claude.called

    def test_unchanged_inputs_return_the_previous_sessions_without_reading(self):
        first, details, merged = self.read()
        self.assertTrue(merged)
        again, fresh, merged = self.read()
        self.assertFalse(merged)
        self.assertIs(again, first)
        self.assertEqual({key: value for key, value in fresh.items() if key != 'observed_at'},
                         {key: value for key, value in details.items() if key != 'observed_at'})
        self.assertEqual(again, scan()[0])  # the same as a full read

    def test_first_report_is_interactive_while_git_is_running(self):
        import threading
        entered, release = threading.Event(), threading.Event()
        def slow_git(folder):
            entered.set()
            release.wait(5)
            return dict(state='not_repository')
        board = UsageDashboard(git_reader=slow_git)
        self.addCleanup(board.close)
        self.addCleanup(release.set)
        board.refresh()
        self.assertTrue(entered.wait(4))
        early = board.view(days=0)
        self.assertTrue(early['git_pending'])
        self.assertEqual(early['state'], 'ready')
        self.assertEqual(early['totals']['total_tokens'], sum(USAGE.values()))
        # A settings edit replaces the source dictionary during enrichment.
        self.assertTrue(board.set_plan('pro')['ok'])
        release.set()
        board.thread.join(5)
        final = board.view(days=0)
        self.assertFalse(final.get('git_pending'))
        self.assertEqual(board.sources['claude_plan'], 'pro')
        self.assertTrue(board.sources['git_activity'])
        self.assertEqual(early['scanned_at'], final['scanned_at'])
        self.assertEqual(early['totals'], final['totals'])

    def test_cancelled_git_cannot_replace_the_next_scan(self):
        import threading
        entered, release = threading.Event(), threading.Event()
        def slow_git(folder):
            first = not entered.is_set()
            entered.set()
            release.wait(5)
            return dict(state='not_repository', obsolete=first)
        board = UsageDashboard(git_reader=slow_git)
        self.addCleanup(board.close)
        self.addCleanup(release.set)
        board.refresh()
        self.assertTrue(entered.wait(4))
        with self.log.open('a') as stream:
            stream.write(json.dumps(claude_reply('s1','m2','r2',USAGE,[],'2026-10-20T10:05:00Z'))+'\n')
        board.refresh()
        release.set()
        board.thread.join(6)
        self.assertFalse(board.thread.is_alive())
        self.assertEqual(board.state, 'ready')
        self.assertEqual(board.view(0)['totals']['total_tokens'], 2 * sum(USAGE.values()))
        self.assertFalse(any(g['obsolete'] for g in board.sources['git_activity'].values()))

    def test_startup_preview_is_private_and_replaced_after_offline_append(self):
        first = UsageDashboard()
        self.addCleanup(first.close)
        first._scan()
        self.assertEqual(first.state, 'ready', first.failure_code)
        first.close()
        with self.log.open('a', encoding='utf-8') as stream:
            stream.write(json.dumps(claude_reply('s1', 'm2', 'r2', USAGE, [], '2026-10-20T10:05:00Z')) + '\n')
        reopened = UsageDashboard()
        self.addCleanup(reopened.close)
        initial = reopened.view(days=0)
        self.assertFalse(initial['has_snapshot'])
        self.assertFalse(initial['sessions'])
        preview = initial['startup_preview']
        self.assertEqual(set(preview), {'at', 'tokens', 'sessions'})
        self.assertEqual(preview['tokens'], sum(USAGE.values()))
        self.assertNotIn('shop', (self.cache / archive.PREVIEW).read_text())
        reopened._scan()
        ready = reopened.view(days=0)
        self.assertNotIn('startup_preview', ready)
        self.assertEqual(ready['totals']['total_tokens'], 2 * preview['tokens'])
        self.assertEqual(archive.startup_preview()['tokens'], 2 * preview['tokens'])
        self.assertTrue(archive.clear_archive()['ok'])
        self.assertIsNone(archive.startup_preview())
        self.assertFalse((self.cache / archive.PREVIEW).exists())

    def test_startup_preview_rejects_modified_summary_or_disabled_history(self):
        _, details = self.memo()
        import time
        generation = details['archive']['scan_generation']
        archive.save_startup_preview(generation, int(time.time()), 1, 200)
        path = self.cache / archive.PREVIEW
        saved = json.loads(path.read_text())
        saved['summary']['tokens'] = 300
        path.write_text(json.dumps(saved))
        self.assertIsNone(archive.startup_preview())
        self.assertTrue(archive.set_retention(False)['ok'])
        archive.save_startup_preview(generation, int(time.time()), 1, 500)
        self.assertFalse(path.exists())

    def test_fast_check_skips_idle_and_detects_append_and_new_sibling(self):
        board = UsageDashboard(reader=self.memo)
        self.addCleanup(board.close)
        self.memo()
        board.state = 'ready'
        with patch.object(board, 'refresh', return_value={'started': True}) as refresh:
            self.assertFalse(board.refresh_if_changed()['started'])
            refresh.assert_not_called()
            with self.log.open('a', encoding='utf-8') as stream:
                stream.write(json.dumps(claude_reply('s1', 'm2', 'r2', USAGE, [], '2026-10-20T10:05:00Z')) + '\n')
            self.assertTrue(board.refresh_if_changed()['started'])
            self.memo()
            self.assertFalse(self.memo.recent_changes())
            sibling = self.log.with_name('s2.jsonl')
            write_jsonl(sibling, [claude_reply('s2', 'm3', 'r3', USAGE, [], '2026-10-20T11:00:00Z')])
            self.assertTrue(self.memo.recent_changes())
            board.state = 'scanning'
            self.assertFalse(board.refresh_if_changed()['started'])
            refresh.assert_called_once()

    def test_statusline_only_change_refreshes_quota_without_merging_logs(self):
        from pler.statusline import record
        sessions, _, _ = self.read()
        self.assertFalse(self.memo.recent_changes())
        self.assertTrue(record({'300': [32, 5000]}, self.cache, now=1000))
        self.assertTrue(self.memo.recent_changes())
        current, details, merged = self.read()
        self.assertIs(current, sessions)
        self.assertFalse(merged)
        self.assertEqual(details['claude_quota'][0][2], 32)
        self.assertFalse(self.memo.recent_changes())

    def test_fast_check_revisits_older_active_logs(self):
        for i in range(75):
            write_jsonl(self.codex / ('rollout-%03d.jsonl' % i), codex_rows('c%d' % i))
        self.memo()
        self.assertFalse(self.memo.recent_changes())
        old = Path(self.memo._older[0][0])
        with old.open('a') as f:
            f.write('\n')
        self.assertTrue(any(self.memo.recent_changes() for _ in range(2)))

    def test_split_codex_write_recovers_after_newline_without_double_count(self):
        path = self.codex / 'rollout-resume.jsonl'
        rows = codex_rows()
        write_jsonl(path, rows[:5])
        self.memo()
        tail = ''.join(json.dumps(row) + '\n' for row in rows[5:])
        with path.open('a') as stream:
            stream.write(tail[:12])
        self.assertTrue(self.memo.recent_changes())
        _, partial = self.memo()
        self.assertTrue(partial['skipped'])
        with path.open('a') as stream:
            stream.write(tail[12:])
        self.assertTrue(self.memo.recent_changes())
        current, details = self.memo()
        self.assertFalse(details['skipped'])
        self.assertEqual(sum(total(s.tokens) for s in current), sum(USAGE.values()) + 2100)

    def test_fast_check_tracks_first_codex_log_new_day_and_new_claude_project(self):
        self.codex.rmdir()
        self.memo()
        self.assertFalse(self.memo.recent_changes())
        month = self.codex / '2026' / '10'
        for day in range(1,21):
            (month / f'{day:02d}').mkdir(parents=True)
        write_jsonl(month / '21' / 'rollout-first.jsonl', codex_rows())
        os.utime(month,(1000000000,1000000000))  # month itself is outside the 16 newest folders
        self.assertTrue(self.memo.recent_changes())
        self.memo()
        self.assertFalse(self.memo.recent_changes())
        # A fresh date is a sibling of the old session's parent.
        (month / '22').mkdir()
        self.assertTrue(self.memo.recent_changes())
        self.assertFalse(self.read()[2])  # an empty folder alone needs no new merge
        self.assertFalse(self.memo.recent_changes())
        write_jsonl(month / '22' / 'rollout-second.jsonl', codex_rows('c2'))
        self.assertTrue(self.memo.recent_changes())
        self.memo()
        self.assertFalse(self.memo.recent_changes())
        write_jsonl(self.claude / 'new-project' / 's3.jsonl',
                    [claude_reply('s3', 'm3', 'r3', USAGE, [], '2026-10-22T11:00:00Z')])
        self.assertTrue(self.memo.recent_changes())

    def test_new_log_during_read_is_picked_up_once_on_next_check(self):
        original = claude_code.read
        def delayed(*args, **kwargs):
            write_jsonl(self.log.with_name('s2.jsonl'),
                        [claude_reply('s2', 'm2', 'r2', USAGE, [], '2026-10-20T11:00:00Z')])
            return original(*args, **kwargs)
        with patch.object(claude_code, 'read', delayed):
            self.assertEqual(len(self.memo()[0]), 1)
        self.assertTrue(self.memo.recent_changes())
        sessions, _ = self.memo()
        self.assertEqual(sum(total(s.tokens) for s in sessions), 2 * sum(USAGE.values()))
        self.assertFalse(self.memo.recent_changes())

    def test_restart_counts_offline_codex_append_and_duplicate_response_only_once(self):
        path = self.codex / 'rollout-c1.jsonl'
        rows = codex_rows()
        write_jsonl(path, rows[:5])
        before, _ = self.memo()
        self.assertEqual(sum(total(s.tokens) for s in before), sum(USAGE.values()) + 1060)
        with path.open('a', encoding='utf-8') as stream:
            for row in rows[5:]:
                stream.write(json.dumps(row) + '\n')
        reopened = Rescan()
        sessions, _ = reopened()
        self.assertEqual(sum(total(s.tokens) for s in sessions), sum(USAGE.values()) + 2100)
        self.assertFalse(reopened.recent_changes())
        self.assertIs(reopened()[0], sessions)

    def test_every_input_change_merges_again(self):
        def grow():
            with self.log.open('a', encoding='utf-8') as stream:
                stream.write(json.dumps(claude_reply('s1', 'm2', 'r2', USAGE, [], '2026-10-20T10:05:00Z')) + '\n')
        def new_log():
            write_jsonl(self.log.with_name('s2.jsonl'), [claude_reply('s2', 'm3', 'r3', USAGE, [], '2026-10-20T11:00:00Z')])
        def remove_log():
            self.log.with_name('s2.jsonl').unlink()
        def reset_cache():
            archive.reset_cache()
        def retention_off():
            archive.set_retention(False)
        def retention_on():
            archive.set_retention(True)
        def clear_archive():
            archive.clear_archive()
        self.read()
        for change in (grow, new_log, remove_log, reset_cache, retention_off, retention_on, clear_archive):
            with self.subTest(change=change.__name__):
                change()
                sessions, _, merged = self.read()
                self.assertTrue(merged)
                self.assertEqual(sessions, scan()[0])
                self.assertFalse(self.read()[2])

    def test_a_result_is_reused_for_at_most_an_hour(self):
        now = [1000.0]
        with patch('pler.usage.time.monotonic', side_effect=lambda: now[0]):
            self.read()
            now[0] += Rescan.MAX_AGE - 1
            self.assertFalse(self.read()[2])
            now[0] += 2
            self.assertTrue(self.read()[2])

    def test_a_stale_archive_snapshot_is_not_kept(self):
        original = archive.Archive.finish
        def stale(board, *args):
            return dict(original(board, *args), stale_snapshot=True)
        with patch.object(archive.Archive, 'finish', stale):
            self.read()
        self.assertIsNone(self.memo.kept)
        self.assertTrue(self.read()[2])

    def test_the_page_refreshes_through_a_rescan_and_the_terminal_report_does_not(self):
        self.assertIsInstance(UsageDashboard().reader, Rescan)
        sessions, _ = scan()
        self.assertEqual(total(sessions[0].tokens), sum(USAGE.values()))
