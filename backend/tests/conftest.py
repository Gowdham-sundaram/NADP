import os
from pathlib import Path
import shutil
import tempfile


_test_database_directory = Path(tempfile.mkdtemp(prefix="ofi-aip-tests-"))
os.environ["APP_ENV"] = "test"
os.environ["DATABASE_URL"] = f"sqlite:///{(_test_database_directory / 'ofi_aip_test.db').as_posix()}"


def pytest_sessionfinish(session, exitstatus):
    from app.db.session import engine

    engine.dispose()
    shutil.rmtree(_test_database_directory)
