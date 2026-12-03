import os
import tempfile
from pathlib import Path

# isolate tests from the real database/index
_tmp = Path(tempfile.mkdtemp(prefix="ayurvaidya-test-"))
os.environ["AYURVAIDYA_DB_FILE"] = str(_tmp / "test.db")
