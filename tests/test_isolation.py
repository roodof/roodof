"""No test may open the data folder of the person who runs the suite.

Importing this module moves the default data folder to a temporary one for the whole process. unittest discovery imports
every test module before it runs the first test, and pytest reads conftest.py first, so both are covered. Tests choose
their own PLER_CACHE_DIR as before; this catches those that do not, and work that ends after such a test.
A single module named on the command line is covered when it is run through pytest.
"""
import atexit
import os
from pathlib import Path
import shutil
import tempfile
import unittest

NAMES = ('LOCALAPPDATA', 'XDG_CACHE_HOME')
FOLDER = Path(tempfile.mkdtemp(prefix='roodof-tests-'))
atexit.register(shutil.rmtree, FOLDER, True)
os.environ.update(dict.fromkeys(NAMES, str(FOLDER)))
os.environ.pop('PLER_CACHE_DIR', None)


@unittest.skipIf(os.sys.platform == 'darwin', 'macOS has no variable for this folder')
class IsolationTests(unittest.TestCase):
    def test_the_default_data_folder_is_temporary(self):
        from pler.paths import cache_folder
        self.assertTrue(Path(cache_folder()).resolve().is_relative_to(FOLDER.resolve()))


if __name__ == '__main__':
    unittest.main()
