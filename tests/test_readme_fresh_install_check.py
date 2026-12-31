import sys

from scripts.readme_fresh_install_check import stays_open


def test_stays_open_tells_a_running_program_from_one_that_ended():
    assert stays_open([sys.executable, "-c", "import time; time.sleep(30)"], 1.0)
    assert not stays_open([sys.executable, "-c", "pass"], 20.0)
