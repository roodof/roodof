"""Merge again only what changed since the last scan of a long-running page.

The readers have to compare every copy of a record: a resumed conversation repeats the replies of an older log, a
Codex fork repeats its parent's, and the stored rows of a deleted log may also be in one that is still there. All
such copies carry the same identifiers. Logs that share none, directly or through other logs, cannot influence each
other's sessions, so a connected group gives the same sessions whether it is read alone or with everything else.

A Part reads the groups in which something changed and takes the sessions of all others from the last merge. What it
relies on is checked before it reads (the log itself, a stored copy it used, the repositories of its logged folders)
and afterwards: an identifier that now also appears in a group that was left out brings that group in. Whatever
cannot be compared this way is read again, and once a limit of the whole scan is reached everything is, as in a
first scan. Only hashes of the identifiers are kept, in memory; equal hashes can only join more logs than needed.
"""
from array import array
import copy

from . import discovery, input_limits
from .projects import ProjectRoots

# Facts about a log's content, the same again while it is unchanged. Any other issue may be over at the next read.
LASTING = {'MalformedRows', 'InconsistentReasoning', 'ReadLimitExceeded'}


class Places(ProjectRoots):
    """The repository of each logged folder, looked up once per scan, so that the answer a session was built with is
    the one it is checked against later."""
    def __init__(self):
        super().__init__()
        self.found = {}

    def _git_root(self, folder):
        if folder not in self.found:
            self.found[folder] = super()._git_root(folder)
        return self.found[folder]


def _claude_links(rows):
    """Hashes of everything claude_code.read() compares between logs, and the folders whose repository matters."""
    found, current = set(), None
    def link(kind, value):
        if isinstance(value, str) and value:
            found.add(hash((kind, value)))
    for row in rows:
        identity = row.get('sessionId')
        if not isinstance(identity, str):
            continue
        if identity != current:
            current = identity
            found.add(hash(('session', identity)))
        kind = row.get('type')
        if kind == 'assistant' and isinstance(row.get('message'), dict):
            message = row['message']
            reply = message.get('id'), row.get('requestId')
            if reply != (None, None) and all(value is None or isinstance(value, str) for value in reply):
                found.add(hash(reply))
            for item in message.get('content') or ():
                if item.get('check'):
                    link('answer', item.get('id'))
        elif kind == 'user':
            if row.get('prompt'):
                link('prompt', row.get('uuid'))
            for result in row.get('results') or ():
                link('answer', result['id'])
    return found, ()


_EVENTS = {'task_started': 'turn_id', 'task_complete': 'turn_id', 'turn_aborted': 'turn_id', 'item_completed': 'item_id',
           'function_call': 'call_id', 'custom_tool_call': 'call_id'}


def _codex_links(rows):
    """The same for reconcile.codex_sessions()."""
    found, folders = set(), set()
    def link(kind, value):
        if isinstance(value, str) and value:
            found.add(hash((kind, value)))
    for row in rows:
        payload = row.get('payload')
        if not isinstance(payload, dict):
            continue
        kind, sub = row.get('type'), payload.get('type')
        if kind == 'session_meta':
            for name in ('session_id', 'id', 'parent_thread_id'):
                link('session', payload.get(name))
        elif kind == 'token_usage_record':
            link('response', payload.get('response_id'))
        elif sub in _EVENTS:
            link(sub, payload.get(_EVENTS[sub]))
        if kind in ('session_meta', 'turn_context') and isinstance(payload.get('cwd'), str) and payload['cwd']:
            folders.add(payload['cwd'])
    return found, folders


_LINKS = {'claude-code': _claude_links, 'codex': _codex_links}


class Log:
    """What one log, or the stored copy of a deleted one, gave to a merge."""
    __slots__ = ('name', 'stored', 'mark', 'copy', 'links', 'folders', 'cost', 'used', 'issue', 'cached', 'group')

    @property
    def lasting(self):
        return self.issue is None or self.issue in LASTING


class Merge:
    """One agent's finished merge."""
    def __init__(self, logs, sessions):
        self.logs = logs          # path as discovered -> Log
        self.sessions = sessions  # group -> its sessions exactly as the reader returned them; never changed later


class Part:
    """One agent's share of a scan. `stamps`: size, times and identity of each log, taken before anything is read."""

    def __init__(self, agent, paths, stamps, archive, cache, places, last=None):
        self.agent, self.stamps, self.archive, self.cache, self.places = agent, stamps, archive, cache, places
        live, stored = discovery.unique(paths), discovery.unique(archive.replay(agent))
        self.paths = {str(path): path for path in [*live, *stored]}  # in the order of a whole read
        self.stored = {str(path) for path in stored}
        self.last, self.kept, self.logs, self.merge = last, {}, {}, None
        if last is not None:
            changed = {log.group for original, log in last.logs.items() if not self._same(original, log)}
            self.kept = {original: log for original, log in last.logs.items() if log.group not in changed}

    def _copy(self, log):
        """What a stored copy would say now, without opening it."""
        found = self.archive.state(self.agent, log.name, unreadable=not log.stored)
        return found and (*(found[0][name] for name in ('checksum', 'reader_key', 'incomplete')), *found[1].values())

    def _same(self, original, log):
        """Whether reading this log again would give a merge the same rows."""
        if original not in self.paths or (original in self.stored) != log.stored or not log.lasting or log.mark is None:
            return False
        if any(self.places._git_root(folder) != found for folder, found in log.folders.items()):
            return False
        if log.stored:
            return log.mark == self._copy(log)
        if log.cached and not self.cache.holds(log.name):
            return False
        # A log that could not be read to its end may have been replaced by its stored copy.
        return log.mark == self.stamps.get(original) and (log.issue != 'ReadLimitExceeded' or log.copy == self._copy(log))

    @property
    def unread(self):
        """The logs in place that are read (again) in this scan."""
        return [path for original, path in self.paths.items() if original not in self.kept and original not in self.stored]

    @property
    def unsettled(self):
        """Whether reading again may give more although nothing changed."""
        return self.merge is None or any(original not in self.merge.logs or not self.merge.logs[original].lasting
                                         for original in self.paths)

    def _witness(self, original, path, rows):
        log = Log()
        log.name, log.stored = str(path), str(original) in self.stored
        links, folders = _LINKS[self.agent](rows)
        links.add(hash(('session', log.name)))  # the identity of a Codex log that names none
        log.links = array('q', links)
        log.folders = {folder: self.places._git_root(folder) for folder in folders}
        now = input_limits.charged()
        log.cost, self._charged = tuple(b - a for a, b in zip(self._charged, now)), now
        self.logs[str(original)] = log

    def read(self, reader):
        """(sessions, issues) as from reading everything. `reader(live, stored, witness)` returns the same for the
        logs it is given."""
        others = input_limits.charged()  # the other agent's logs count towards the same limits
        while True:
            self.logs = {}
            self._charged = tuple(sum((log.cost[index] for log in self.kept.values()), others[index]) for index in (0, 1))
            input_limits.begin(*self._charged)
            if self.kept and input_limits.exhausted():
                self.kept = {}
                continue
            self.archive.restart(self.agent)
            sessions, issues = reader(self.unread, [self.paths[original] for original in self.paths
                                                    if original in self.stored and original not in self.kept], self._witness)
            if input_limits.exhausted():
                if not self.kept:
                    return sessions, issues  # nothing to rely on next time
                self.kept = {}
                continue
            links = set()
            for log in self.logs.values():
                links.update(log.links)
            joined = {log.group for log in self.kept.values() if not links.isdisjoint(log.links)}
            if not joined:
                return self._finish(sessions, issues)
            self.kept = {original: log for original, log in self.kept.items() if log.group not in joined}

    def _finish(self, sessions, issues):
        reasons = dict(reversed(issues))
        for original, log in self.logs.items():
            log.issue = reasons.get(log.name)
            log.used = self.archive.used.get((self.agent, log.name))
            log.cached = self.cache is not None and not log.stored and self.cache.stored(log.name) is not None
            log.copy = self._copy(log) if log.stored or log.issue == 'ReadLimitExceeded' else None
            log.mark = log.copy if log.stored else self.stamps.get(original)
        self._group()
        for log in self.kept.values():
            if log.used is not None:
                self.archive.used[self.agent, log.name] = log.used
            if not log.stored:
                self.archive.seen(self.agent, log.name)
        if self.cache is not None:
            self.cache.keep(log.name for log in self.kept.values() if not log.stored)
        logs = {original: self.kept.get(original) or self.logs.get(original) for original in self.paths}
        logs = {original: log for original, log in logs.items() if log is not None}
        place, group = {}, {}
        for index, log in enumerate(logs.values()):
            place.setdefault(log.name, index)
            group.setdefault(log.name, log.group)
        # A session's first source is the log that introduced it; a whole read lists sessions in that order.
        first = lambda session: next(iter(session._sources))
        groups = {log.group: self.last.sessions.get(log.group, []) for log in self.kept.values()}
        for session in sessions:
            groups.setdefault(group[first(session)], []).append(session)
        self.merge = Merge(logs, groups)
        everything = sorted((session for values in groups.values() for session in values), key=lambda s: place[first(s)])
        issues = ([(log.name, log.issue) for log in logs.values() if log.issue is not None]
                  + [(name, reason) for name, reason in issues if name not in place])
        return [copy.copy(session) for session in everything], issues

    def _group(self):
        """Joins the logs just read that share an identifier."""
        logs = list(self.logs.values())
        parent, owner = list(range(len(logs))), {}
        def root(index):
            while parent[index] != index:
                parent[index] = parent[parent[index]]
                index = parent[index]
            return index
        for index, log in enumerate(logs):
            for link in log.links:
                other = owner.setdefault(link, index)
                if other != index:
                    a, b = root(index), root(other)
                    parent[max(a, b)] = min(a, b)
        names = {}
        for index, log in enumerate(logs):
            log.group = names.setdefault(root(index), object())
