"""Scheduled tasks: every N minutes the agent runs a saved prompt in its own conversation.
Caveat: runs only while the server is awake (Render free sleeps after 15 min without traffic).
Tools that need approval stop the run and wait in the approvals tab."""
import threading
import time

MIN_EVERY = 5


class Scheduler:
    def __init__(self, db, agent, clock=time.time):
        self.db, self.agent, self.clock = db, agent, clock

    def add(self, prompt, every_minutes):
        if self.db.one("SELECT COUNT(*) AS n FROM schedules")["n"] >= 20:
            raise ValueError("at most 20 schedules")
        return self.db.execute("INSERT INTO schedules(prompt, every_minutes, last_run) VALUES(?,?,?)",
                               (prompt, max(MIN_EVERY, int(every_minutes)), self.clock()))

    def tick(self):
        now, ran = self.clock(), 0
        for s in self.db.query("SELECT * FROM schedules"):
            if now - s["last_run"] < s["every_minutes"] * 60:
                continue
            self.db.execute("UPDATE schedules SET last_run=? WHERE id=?", (now, s["id"]))
            conv = self.db.new_conversation("[schedule] " + s["prompt"][:50])
            try:
                self.agent.run(conv, s["prompt"])
                self.db.audit("schedule_ran", f"#{s['id']}")
            except Exception as e:  # one failing schedule must not stop the others
                self.db.audit("schedule_failed", f"#{s['id']} {type(e).__name__}")
                self.db.delete_conversation(conv)
            ran += 1
        return ran

    def start(self):
        def loop():
            while True:
                time.sleep(30)
                self.tick()
        threading.Thread(target=loop, daemon=True).start()
