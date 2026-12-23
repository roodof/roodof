"""Cache serialization failure cannot replace a valid cache or discard extracted metadata."""
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from pler.usage import packed
from pler.usage.cache import FileCache, _checksum
from test_logs import swapped_rows


class CacheSerializationTests(unittest.TestCase):
    def test_encoder_memory_failure_keeps_previous_file_and_current_metadata(self):
        with tempfile.TemporaryDirectory() as folder,patch.dict(os.environ,PLER_CACHE_DIR=folder):
            cache=FileCache('memory-check','v1')
            first=Path(folder)/'first.jsonl';first.write_text('{}\n','utf-8')
            cache.get(first);cache.put(first,[dict(type='metadata')])
            cache.save()
            previous=cache.path.read_bytes()
            second=Path(folder)/'second.jsonl';second.write_text('{}\n','utf-8')
            cache.get(second);cache.put(second,[dict(type='metadata')])
            with patch('pler.usage.cache.json.dumps',side_effect=MemoryError('invented encoder failure')):
                cache.save()
            self.assertEqual(cache.path.read_bytes(),previous)
            self.assertIn(str(second),cache.new)
            self.assertEqual(list(Path(folder).glob('*.tmp')),[])

    def write(self,folder):
        cache=FileCache('digest-check','v1')
        source=Path(folder)/'source.jsonl';source.write_text('{}\n','utf-8')
        cache.get(source);cache.put(source,[dict(type='metadata',n=1)])
        cache.save()
        return cache.path,source

    def test_only_the_rows_that_a_read_asks_for_are_opened(self):
        with tempfile.TemporaryDirectory() as folder,patch.dict(os.environ,PLER_CACHE_DIR=folder):
            path,source=self.write(folder)
            other=Path(folder)/'other.jsonl';other.write_text('{}\n','utf-8')
            cache=FileCache('digest-check','v1')
            cache.get(source);cache.get(other);cache.put(other,[dict(type='metadata',n=2)]);cache.save()
            self.assertEqual(len(json.loads(path.read_text('utf-8'))['entries']),2)  # one ordinary JSON object
            with patch('pler.usage.cache.packed.unpack',wraps=packed.unpack) as opened:
                cache=FileCache('digest-check','v1')
                self.assertEqual(opened.call_count,0)
                self.assertEqual(cache.get(source),[dict(type='metadata',n=1)])
                self.assertEqual(opened.call_count,1)

    def test_every_entry_is_checked_when_it_is_used_and_an_unchanged_file_is_not_written_again(self):
        with tempfile.TemporaryDirectory() as folder,patch.dict(os.environ,PLER_CACHE_DIR=folder):
            path,source=self.write(folder)
            value=json.loads(path.read_text('utf-8'))
            path.write_text(json.dumps(value),'utf-8')  # same content, different bytes
            cache=FileCache('digest-check','v1')
            self.assertEqual(cache.get(source),[dict(type='metadata',n=1)])
            with patch('pler.usage.cache.os.replace',side_effect=AssertionError('written again')):cache.save()
            swapped_rows(value['entries'][str(source)],lambda rows:rows[0].update(n=999))
            path.write_text(json.dumps(value),'utf-8')
            self.assertIsNone(FileCache('digest-check','v1').get(source))

    def test_rows_of_the_earlier_file_format_are_used_and_stored_in_the_current_one(self):
        with tempfile.TemporaryDirectory() as folder,patch.dict(os.environ,PLER_CACHE_DIR=folder):
            path,source=self.write(folder)
            entry=json.loads(path.read_text('utf-8'))['entries'][str(source)]
            rows=[dict(type='metadata',n=1)]
            earlier=dict(signature=entry['signature'],file=entry['file'],rows=rows,checksum=_checksum(rows))
            path.write_text(json.dumps(dict(key='v1',digest='0'*64,files={str(source):earlier})),'utf-8')
            cache=FileCache('digest-check','v1')
            self.assertEqual(cache.get(source),rows)
            cache.save()
            value=json.loads(path.read_text('utf-8'))
            self.assertEqual((value['format'],value['entries'][str(source)]),(2,entry))
            for damage in (dict(checksum='0'*64),dict(rows=[dict(type='metadata',n=2)]),dict(rows='text'),dict(rows=[None])):
                with self.subTest(damage=damage):
                    path.write_text(json.dumps(dict(key='v1',files={str(source):dict(earlier,**damage)})),'utf-8')
                    self.assertIsNone(FileCache('digest-check','v1').get(source))

    def test_a_new_archive_generation_is_recorded_even_when_no_row_changed(self):
        with tempfile.TemporaryDirectory() as folder,patch.dict(os.environ,PLER_CACHE_DIR=folder):
            path,source=self.write(folder)
            for generation in (3,4):
                cache=FileCache('digest-check','v1');cache.get(source);cache.save(generation)
                self.assertEqual(json.loads(path.read_text('utf-8'))['generation'],generation)
            cache=FileCache('digest-check','v1');cache.get(source)
            with patch('pler.usage.cache.os.replace',side_effect=AssertionError('written again')):cache.save(4)

    def test_the_next_read_of_one_process_takes_over_what_was_not_saved_while_the_file_is_untouched(self):
        with tempfile.TemporaryDirectory() as folder,patch.dict(os.environ,PLER_CACHE_DIR=folder):
            path,source=self.write(folder)
            other=Path(folder)/'other.jsonl';other.write_text('{}\n','utf-8')
            first=FileCache('digest-check','v1');first.get(source);first.get(other);first.put(other,[dict(type='metadata',n=2)])
            with patch.object(Path,'open',side_effect=AssertionError('read again')):
                second=FileCache('digest-check','v1',first)
                self.assertEqual(second.get(other),[dict(type='metadata',n=2)])
                second.keep([str(source)])
            self.assertTrue(second.unsaved());second.save();self.assertFalse(second.unsaved())
            self.assertEqual(set(json.loads(path.read_text('utf-8'))['entries']),{str(source),str(other)})
            # Another process replaced the file, or a reset removed it: what is on disk counts, not the memory.
            path.write_text('{}','utf-8')
            self.assertIsNone(FileCache('digest-check','v1',second).get(source))
            path.unlink()
            self.assertIsNone(FileCache('digest-check','v1',second).get(source))
            self.assertIsNone(FileCache('digest-check','another reader',first).get(source))


if __name__=='__main__':unittest.main()
