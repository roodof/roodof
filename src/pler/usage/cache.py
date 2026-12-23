"""Per-user cache of what a reader extracted from a log file, reused while the file is unchanged (same size
and modification time). A plain log that has only grown since is read on from where the last read ended
(see grown()). It holds the reader's numbers and metadata only, never prompt or output text, and it lives in
the user's cache folder, not next to the logs. PLER_CACHE_DIR moves it.

Every log's rows are stored compressed (packed.py) and parsed only when a read asks for them. A long-running page
hands the cache of one read to the next, so an unchanged file on disk is not read again either."""
import hashlib
import json
import os
from pathlib import Path
import tempfile

from ..paths import cache_folder as folder, cache_file
from . import input_limits, packed

FORMAT = 2
PREFIX_FORMAT = 'sha256-prefix-v1'


class ResumeChanged(Exception):
    """The path no longer opens the file whose prefix was verified."""


def resume_matches(stream,resume):
    info=os.fstat(stream.fileno())
    return (_identity(info)==resume.get('file') and
            [info.st_size,info.st_mtime_ns]==resume.get('observed'))


def _identity(info):
    """A file identity includes its device; unavailable identities never justify a cache hit."""
    return [info.st_dev,info.st_ino] if info.st_ino else None


def _checksum(rows):
    return hashlib.sha256(packed.encode(rows)).hexdigest()


def _prefix(path, offset, identity, known=None):
    """Verify every old byte before appending, with bounded memory and cancellable reads.

    `known` remembers a verified beginning of the same file (its length and running hash): only the bytes after
    it are read, and a success moves it on. An in-place change of that beginning can therefore never enter the
    hash that the next read is checked against."""
    if identity is None or not 0 < offset <= input_limits.MAX_SOURCE_BYTES:return None
    begin=known.get('offset',0) if known else 0
    if begin>offset:begin=0
    digest=known['hash'].copy() if begin else hashlib.sha256();remaining=offset-begin
    with open(str(path), 'rb') as stream:
        before=os.fstat(stream.fileno())
        if _identity(before)!=identity or before.st_size<offset:return None
        stream.seek(begin)
        source=input_limits.Source(stream)
        while remaining:
            input_limits.checkpoint()
            data=source.read(min(input_limits.CHUNK_BYTES,remaining))
            if not data:return None
            digest.update(data);remaining-=len(data)
        after=os.fstat(stream.fileno())
        if (_identity(after),after.st_size,after.st_mtime_ns)!=(_identity(before),before.st_size,before.st_mtime_ns):return None
    if known is not None:known.update(offset=offset,hash=digest)
    return digest.hexdigest()


def version(*modules):
    """Changes whenever a reader's source changes, so an edited reader never sees its old extracts."""
    digest = hashlib.sha256()
    for module in modules:
        digest.update(Path(module.__file__).read_bytes())
    return digest.hexdigest()[:16]


class FileCache:
    def __init__(self, name, key, previous=None):
        """`previous`: the cache of this process's last read. While the file on disk is still the one it left, its
        entries, saved or not, are taken over. A file that was replaced or removed meanwhile is read as it is."""
        base = folder()
        self.path = cache_file(name + '.json', base) if base is not None else None
        self.key, self.old, self.new, self.signatures, self.files = key, {}, {}, {}, {}
        self.historical, self.historical_key, self.generation = {}, None, None
        self.saved = None  # the entries as the file holds them; None when it has to be written anew
        self._written = None  # the generation in the file
        self._known = {}
        self.disk = self._observed()
        if self.path is None:
            return
        if (previous is not None and previous.path == self.path and previous.key == key
                and previous.disk == self.disk):
            self.old, self.saved, self.generation = previous.new, previous.saved, previous.generation
            self.historical, self.historical_key, self._written = self.old, key, previous._written
        else:
            self._load()
            self._written = self.generation

    def _observed(self):
        try:
            info = self.path.stat()
            return info.st_size, info.st_mtime_ns, info.st_ino
        except (OSError, AttributeError):
            return None

    def _load(self):
        try:
            size=self.path.stat().st_size
            if size>input_limits.MAX_CACHE_BYTES:return
            with self.path.open('rb') as stream:data=stream.read(size+1)
            if len(data)!=size:return
            value = json.loads(data.decode('utf-8'))
            # The earlier format kept the rows themselves under `files`; such entries are packed when they are used.
            current = value.get('format') == FORMAT
            entries = value.get('entries' if current else 'files')
            if not isinstance(entries, dict):return
            self.historical, self.historical_key = entries, value.get('key')
            self.generation = value.get('generation') if current and type(value.get('generation')) is int else None
            if value.get('key') == self.key:
                self.old = entries
                if current: self.saved = dict(entries)
        except (OSError, ValueError, AttributeError, RecursionError):
            pass

    @staticmethod
    def opened(entry):
        """(rows, the entry in the current form) when the entry still holds exactly what was stored, else None."""
        try:
            if 'rows' not in entry:
                return packed.unpacked(entry), entry
            rows = entry['rows']
            if not isinstance(rows, list) or not all(isinstance(row, dict) for row in rows):return None
            fresh = packed.pack(rows)
            if fresh['checksum'] != entry.get('checksum'):return None
            return rows, dict({name: entry[name] for name in ('signature', 'file', 'resume') if name in entry}, **fresh)
        except (AttributeError, TypeError, ValueError, OverflowError, RecursionError):
            return None

    def get(self, path):
        input_limits.checkpoint()
        if self.path is None:
            return None
        stat = os.stat(path)
        name, signature = str(path), [stat.st_size, stat.st_mtime_ns]
        self.signatures[name], self.files[name] = signature, _identity(stat)
        entry = self.new.get(name) or self.old.get(name)
        if (self.files[name] is not None and isinstance(entry,dict) and
                entry.get('signature')==signature and entry.get('file')==self.files[name]):
            found = self.opened(entry)
            if found is not None:
                self.new[name] = found[1]
                return found[0]
        return None

    def holds(self, path):
        """Whether the last read's entry of `path` is still there; a reset or another process may have dropped it."""
        return str(path) in self.old

    def keep(self, names):
        """Entries of unchanged logs that this read did not have to open again."""
        for name in names:
            if name not in self.new and name in self.old:
                self.new[name] = self.old[name]

    def grown(self, path):
        """After get() missed: (rows, resume) of the last read of `path` when the file has only grown since,
        else None. Only a read that ended at a line end leaves a resume point. All old bytes are hashed,
        and the reader rechecks the newly opened descriptor against this observation before seeking.
        Missing identity, an old verification format or any mismatch means a full read."""
        input_limits.checkpoint()
        name = str(path)
        entry = self.new.get(name) or self.old.get(name)
        resume = entry.get('resume') if isinstance(entry, dict) else None
        if name not in self.signatures or not isinstance(resume, dict):
            return None
        offset, window = resume.get('offset'), resume.get('window')
        if (type(offset) is not int or not 0 < offset < self.signatures[name][0] or not isinstance(window, str)
                or resume.get('file') != self.files[name] or self.files[name] is None
                or resume.get('verification')!=PREFIX_FORMAT):
            return None
        found = self.opened(entry)
        if found is None:
            return None
        known = {}
        try:
            same = _prefix(path, offset, self.files[name], known) == window
        except (OSError,ValueError):
            return None
        if not same:
            return None
        self._known[name] = known
        return found[0],dict(resume,observed=list(self.signatures[name]))

    def stored(self, path):
        """The entry of the rows this read got or stored for `path`, or None."""
        entry = self.new.get(str(path)) if self.path is not None else None
        return entry if isinstance(entry, dict) and 'packed' in entry else None

    def put(self, path, rows, resume=None):
        """`resume`: where a later read of this plain log may go on (offset, the reader's projected size and
        state), when the read ended at a line end."""
        if self.path is None:
            return
        name = str(path)
        if name in self.signatures:
            known = self._known.pop(name, None)
            try:
                stat = os.stat(path)
                if ([stat.st_size,stat.st_mtime_ns]!=self.signatures[name] or
                        _identity(stat)!=self.files[name] or self.files[name] is None):
                    return  # a growing/replaced log must be re-read on the next scan
                entry = dict(signature=self.signatures[name], file=self.files[name], **packed.pack(rows))
                if resume and type(resume.get('offset')) is int and 0 < resume['offset'] <= stat.st_size:
                    window = _prefix(path,resume['offset'],self.files[name],*([known] if known else []))
                    if window is not None:
                        entry['resume'] = dict(resume,file=self.files[name],window=window,verification=PREFIX_FORMAT)
                final=os.stat(path)
                if ([final.st_size,final.st_mtime_ns]!=self.signatures[name] or _identity(final)!=self.files[name]):return
            except (OSError, TypeError, ValueError, OverflowError):
                return  # a cache must never prevent reading the original
            self.new[name] = entry

    def unsaved(self):
        if self.path is None: return False
        if self.saved is None: return bool(self.new or self.old)
        return self.new != self.saved or self.generation != self._written

    def save(self, generation=None, write=True):
        """Keeps only the files of this scan. A cache that cannot be written is skipped, never an error.
        `generation`: the archive's, under which these rows were observed (Archive.prepare). Without `write` they
        stay in memory for the next read of this process. A file that was reset or replaced since it was opened
        is left alone."""
        if generation is not None:
            self.generation = generation
        if not write or not self.unsaved() or self._observed() != self.disk:
            return
        temporary = None
        try:
            if cache_file(self.path.name, self.path.parent) != self.path:
                return
            self.path.parent.mkdir(parents=True, exist_ok=True)
            if cache_file(self.path.name, self.path.parent) != self.path:
                return
            # dumps uses the standard library's fast encoder; dump would emit many tiny writes
            # through the Python iterator. Keep one JSON object and an atomic replace.
            encoded = json.dumps(dict(format=FORMAT, key=self.key, generation=self.generation, entries=self.new),
                                 separators=(',', ':')).encode('ascii')
            with tempfile.NamedTemporaryFile(mode='wb',dir=str(self.path.parent),
                                             prefix=self.path.name+'.',suffix='.tmp',delete=False) as stream:
                temporary = Path(stream.name)
                stream.write(encoded)
            os.replace(str(temporary), str(self.path))
            self.saved, self._written, self.disk = dict(self.new), self.generation, self._observed()
        except (OSError, MemoryError):
            pass
        finally:
            if temporary is not None:
                try:
                    if cache_file(temporary.name, temporary.parent) == temporary:
                        temporary.unlink(missing_ok=True)
                except OSError:
                    pass
