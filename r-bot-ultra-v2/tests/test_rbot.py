import os
import tempfile
from fastapi.testclient import TestClient

os.environ["APP_PASSWORD"] = "testpass123"
os.environ["APP_SECRET"] = "testsecretkey"
tmp_db = tempfile.NamedTemporaryFile(delete=False, suffix=".db")
tmp_db.close()
os.environ["DB_PATH"] = tmp_db.name

from app.main import app  # noqa: E402

def test_end_to_end():
    with TestClient(app) as client:
        # 1. Health check
        r = client.get("/api/health")
        assert r.status_code == 200
        assert r.json()["status"] == "ok"

        # 2. Unauthorized access blocked
        r = client.get("/api/bootstrap")
        assert r.status_code == 401

        # 3. Login works
        r = client.post("/api/login", json={"password": "testpass123"})
        assert r.status_code == 200
        token = r.json()["token"]
        headers = {"X-Auth-Token": token}

        # 4. Bootstrap loads 15 skills and default agents
        r = client.get("/api/bootstrap", headers=headers)
        assert r.status_code == 200
        boot = r.json()
        assert len(boot["skills"]) == 15
        assert len(boot["agents"]) >= 5

        # 5. Create custom bot
        r = client.post("/api/bots", headers=headers, json={
            "name": "DevOps",
            "role": "Deployment Specialist",
            "color": "#f97316",
            "system_prompt": "You help with server deployments."
        })
        assert r.status_code == 200

        # 6. Group chat @mention routing (@coder @writer)
        r = client.post("/api/chat", headers=headers, json={
            "session_id": "default-crew",
            "channel": "group",
            "message": "@coder @writer আমাদের নতুন অ্যাপের জন্য পরিকল্পনা তৈরি করো",
            "skill": "bangla-writing"
        })
        assert r.status_code == 200
        replies = r.json()["replies"]
        assert len(replies) == 2
        assert replies[0]["sender"] == "Coder"
        assert replies[1]["sender"] == "Writer"

        # 7. Memory CRUD
        r = client.post("/api/memories", headers=headers, json={"note": "User prefers Bangla UI"})
        assert r.status_code == 200
        mem_id = r.json()["id"]
        r = client.delete(f"/api/memories/{mem_id}", headers=headers)
        assert r.status_code == 200

        # 8. System status & provider test
        r = client.get("/api/system/status", headers=headers)
        assert r.status_code == 200
        assert "cpu_percent" in r.json()

        r = client.get("/api/providers/test", headers=headers)
        assert r.status_code == 200
        assert len(r.json()["providers"]) >= 1

    os.unlink(tmp_db.name)
    print("ALL 8 E2E TESTS PASSED SUCCESSFULLY!")

if __name__ == "__main__":
    test_end_to_end()
