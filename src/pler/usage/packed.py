"""Compact form of one log's projected rows, shared by the reader cache and the retained archive.

Parsed rows take several times the space of their text, and that text shrinks six to eight times when it is
compressed. Both stores therefore keep every log as its canonical JSON, compressed, next to the size, the number of
rows and the SHA-256 of the exact bytes; the rows of one log are parsed only while they are used. The canonical
bytes are the ones the checksums have always covered, so equal checksums mean equal rows in either store."""
import base64
import hashlib
import json
import zlib

from . import input_limits

LEVEL = 6


def encode(rows):
    # A lone surrogate in a logged name is odd but valid JSON text; it must not stop a whole read.
    return json.dumps(rows, ensure_ascii=False, sort_keys=True, separators=(',', ':'),
                      allow_nan=False).encode('utf-8', 'surrogatepass')


def checked(rows):
    if not isinstance(rows, list) or not all(isinstance(row, dict) for row in rows):
        raise ValueError('invalid stored rows')
    return rows


def pack(rows, known=None):
    """`known`: another packed copy. Equal rows share its text instead of being compressed and held twice."""
    data = encode(rows)
    checksum = hashlib.sha256(data).hexdigest()
    if known is not None and known['checksum'] == checksum:
        text = known['packed']
    else:
        text = base64.b64encode(zlib.compress(data, LEVEL)).decode('ascii')
    return dict(checksum=checksum, size=len(data), count=len(rows), packed=text)


def part(entry):
    """Only the packed fields of a stored entry, with their types checked; the bytes are not opened."""
    checksum, size, count, text = (entry.get(name) for name in ('checksum', 'size', 'count', 'packed'))
    # No reader stores more than its per-file limits; brackets and separators come on top.
    largest = input_limits.MAX_FILE_METADATA + input_limits.MAX_FILE_ROWS + 4096
    if (not isinstance(checksum, str) or len(checksum) != 64 or type(size) is not int or not 0 < size <= largest
            or type(count) is not int or not 0 <= count <= size or not isinstance(text, str) or not text):
        raise ValueError('invalid stored rows')
    return dict(checksum=checksum, size=size, count=count, packed=text)


def unpack(entry):
    """The canonical bytes. Never expands more than the recorded size, whatever the compressed text claims."""
    entry = part(entry)
    try:
        reader = zlib.decompressobj()
        data = reader.decompress(base64.b64decode(entry['packed'], validate=True), entry['size'] + 1)
    except (zlib.error, ValueError) as error:
        raise ValueError('invalid stored rows') from error
    if (len(data) != entry['size'] or not reader.eof or reader.unused_data
            or hashlib.sha256(data).hexdigest() != entry['checksum']):
        raise ValueError('invalid stored rows')
    return data


def unpacked(entry):
    """The rows of a stored entry; ValueError unless they are exactly what was stored."""
    def invalid(_):
        raise ValueError('invalid number')
    data = unpack(entry)
    try:
        rows = checked(json.loads(data.decode('utf-8', 'surrogatepass'), parse_constant=invalid))
    except RecursionError as error:
        raise ValueError('over-nested metadata') from error
    if len(rows) != entry['count']:
        raise ValueError('invalid stored rows')
    return rows


def seal(head, name, body):
    """One JSON object: the head's fields, a digest of the body's exact bytes, then the body under `name`."""
    text = json.dumps(body, separators=(',', ':'))
    digest = hashlib.sha256(text.encode('ascii')).hexdigest()
    return '%s,"digest":"%s",%s:%s}' % (json.dumps(head, separators=(',', ':'))[:-1], digest, json.dumps(name), text)


def sealed(text, name):
    """Whether `text` still is what seal() wrote: one hash over the body then stands for every entry in it."""
    mark, body = ',"digest":"', '",%s:' % json.dumps(name)
    start = text.find(mark)
    begin = start + len(mark) + 64
    if start < 0 or not text.startswith(body, begin) or not text.endswith('}'):
        return False
    digest = hashlib.sha256(text[begin + len(body):-1].encode('utf-8', 'surrogatepass')).hexdigest()
    return digest == text[start + len(mark):begin]
