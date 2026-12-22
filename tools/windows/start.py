"""app/start.py of the Windows package: the first Python code of every start.

The launcher shows what this program writes to its error output. A damaged package can lack a program file, now or at
a later import, so the reason is said here in plain words, without the system's trace and its private folders.
"""
import sys


def explain(problem, desktop):
    """The text for the person, or None when the terminal should show the original error."""
    if isinstance(problem, (ImportError, SyntaxError)):
        name = getattr(problem, 'name', None)
        part = ' (%s)' % name if isinstance(name, str) and name.replace('.', '').replace('_', '').isalnum() else ''
        return ('A Roodof program file is missing or damaged%s. Run the installer again or extract the complete '
                'package into a new folder.\n'
                'Bir Roodof program dosyası eksik veya bozuk%s. Kurulum dosyasını yeniden çalıştır veya paketin '
                'tamamını yeni bir klasöre çıkar.' % (part, part))
    if desktop:
        return ('Roodof stopped unexpectedly (%s). Open it again; if this repeats, run the installer again.\n'
                'Roodof beklenmedik biçimde durdu. Yeniden aç; tekrarlanırsa kurulum dosyasını yeniden çalıştır.'
                % type(problem).__name__)
    return None


def readable(text, encoding):
    """Only the lines the error output can carry. The launcher reads it in the Windows code page, and an installed
    launcher is older than an updated program, so the encoding stays as it is; English fits everywhere."""
    lines = []
    for line in text.splitlines():
        try:
            line.encode(encoding or 'ascii')
        except (UnicodeError, LookupError):
            continue
        lines.append(line)
    return '\n'.join(lines)


def run():
    try:
        from pler.cli import main
        return main()
    except Exception as problem:
        text = explain(problem, '--desktop' in sys.argv)
        if text is None:
            raise
        print(readable(text, getattr(sys.stderr, 'encoding', None)), file=sys.stderr)
        return 1


if __name__ == '__main__':
    raise SystemExit(run())
