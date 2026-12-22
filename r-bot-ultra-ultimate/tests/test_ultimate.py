import os
import tempfile
from fastapi.testclient import TestClient

os.environ["APP_PASSWORD"] = "testpass123"
os.environ["APP_SECRET"] = "testsecretkey"
tmp_db = tempfile.NamedTemporaryFile(delete=False, suffix=".db")
tmp_db.close()
os.environ["DB_PATH"] = tmp_db.name

from app.main import app  # noqa: E402


def test_full_suite():
    with TestClient(app) as client:
        assert client.get("/api/health").status_code == 200
        assert client.get("/api/bootstrap").status_code == 401

        login_res = client.post("/api/login", json={"password": "testpass123"})
        assert login_res.status_code == 200
        headers = {"X-Auth-Token": login_res.json()["token"]}

        boot = client.get("/api/bootstrap", headers=headers).json()
        assert len(boot["skills"]) == 23
        assert len(boot["agents"]) >= 6

        # Test multi-agent @mention group chat
        chat_res = client.post("/api/chat", headers=headers, json={
            "session_id": "default-crew",
            "channel": "group",
            "message": "@youtube @writer নতুন ভিডিওর জন্য স্ক্রিপ্ট ও টাইটেল দাও",
            "skill": "youtube/yt-script"
        })
        assert chat_res.status_code == 200
        assert len(chat_res.json()["replies"]) == 2

        # Test 3-stage workflow pipeline
        wf_res = client.post("/api/workflow/run", headers=headers, json={
            "session_id": "default-crew",
            "goal": "Build a free local AI automation pipeline"
        })
        assert wf_res.status_code == 200
        assert len(wf_res.json()["replies"]) == 3

        # Test YouTube hook scorer tool & workspace file tool
        tool_res = client.post("/api/tools/run", headers=headers, json={
            "tool": "yt_hook_score",
            "arg1": "How to Build a Free AI Assistant Without API Keys in 10 Minutes"
        })
        assert tool_res.json()["ok"] is True
        assert tool_res.json()["result"]["score"] >= 70

    os.unlink(tmp_db.name)
    print("ALL ULTIMATE E2E TESTS PASSED!")
