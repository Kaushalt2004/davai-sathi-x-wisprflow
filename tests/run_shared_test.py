"""
Runs test_shared_api without triggering pytest's parent directory scanning.
"""
import os
import sys

workspace_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
os.environ["USERPROFILE"] = workspace_dir
vtools_dir = os.path.join(workspace_dir, ".verification-tools")
if os.path.exists(vtools_dir) and vtools_dir not in sys.path:
    sys.path.insert(0, vtools_dir)
if workspace_dir not in sys.path:
    sys.path.insert(0, workspace_dir)

from datetime import datetime, timezone
from pathlib import Path
import tempfile
from fastapi.testclient import TestClient

from dawai import api, db
from main import app

def run_tests():
    os.environ["SUPABASE_DB_URL"] = ""
    tmp_path = Path(tempfile.mkdtemp())
    db.DB_PATH = tmp_path / "test.sqlite3"
    api.SECURE = False
    os.environ["DAWAI_DEMO"] = "1"
    clock = [datetime(2026, 11, 27, 10, 0, tzinfo=timezone.utc)]
    db.now = lambda: clock[0]

    with TestClient(app) as web, TestClient(app) as mobile:
        mobile.headers["X-Client"] = "mobile"
        
        # Test 1: test_web_and_mobile_share_records_and_cognicore
        print("Running test_web_and_mobile_share_records_and_cognicore...")
        assert web.get("/api/dashboard").status_code == 401
        assert web.get("/").status_code == 200
        result = web.post("/api/auth/demo", json={"role":"caregiver"})
        assert result.status_code == 201 and "HttpOnly" in result.headers["set-cookie"]
        credentials = result.json()["demo_accounts"]
        
        # Login mobile
        login_res = mobile.post("/api/auth/login", json={"email": credentials["parent"], "password": credentials["password"]})
        assert login_res.status_code == 200
        mobile.headers["Authorization"] = "Bearer " + login_res.json()["token"]

        current = web.get("/api/dashboard").json()
        bp = next(dose for dose in current["today"] if dose["name"] == "BP tablet")
        
        check_res = web.post("/api/checkins", json={"dose_id": bp["id"]})
        assert check_res.status_code == 200
        check = check_res.json()
        assert check["memory_provider"] == "cognicore"
        print("CogniCore memory provider verified in checkin!")
        print("Prompt:", check["prompt"])
        assert "चक्कर" in check["prompt"]
        print("Test 1 Passed!")

if __name__ == "__main__":
    run_tests()
    print("ALL TESTS PASSED!")
