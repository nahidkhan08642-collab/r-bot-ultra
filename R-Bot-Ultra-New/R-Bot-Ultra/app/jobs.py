"""Generation jobs that outlive the HTTP connection (LibreChat's GenerationJobManager idea): the answer is
produced in a background thread and every event is kept, so a phone that loses signal can reconnect
and resume from the last event it saw. shortcut: in memory only (lost on restart), last 50 jobs kept."""
import threading
import uuid


class Jobs:
    def __init__(self, keep=50):
        self._jobs, self._order, self._keep = {}, [], keep
        self._cond = threading.Condition()

    def start(self, fn):
        """Run fn(emit) in a thread. emit(event) records an event; the job ends with a 'done' or 'error' event."""
        jid = uuid.uuid4().hex
        with self._cond:
            self._jobs[jid] = {"events": [], "done": False}
            self._order.append(jid)
            while len(self._order) > self._keep:
                self._jobs.pop(self._order.pop(0), None)

        def emit(ev):
            with self._cond:
                job = self._jobs.get(jid)
                if job is not None:
                    job["events"].append(ev)
                    job["done"] = job["done"] or "done" in ev or "error" in ev
                    self._cond.notify_all()

        def work():
            try:
                emit({"done": True, **(fn(emit) or {})})
            except Exception as e:
                emit({"error": str(e)[:300]})

        emit({"job": jid})
        threading.Thread(target=work, daemon=True).start()
        return jid

    def events(self, jid, start=0, wait=25.0):
        """Yield (index, event) from `start` until the job ends. Gives up quietly if the job is unknown."""
        i = start
        while True:
            with self._cond:
                job = self._jobs.get(jid)
                if job is None:
                    return
                if i >= len(job["events"]) and not job["done"]:
                    self._cond.wait(wait)
                batch = job["events"][i:]
                finished = job["done"] and i + len(batch) >= len(job["events"])
            for ev in batch:
                yield i, ev
                i += 1
            if finished:
                return
