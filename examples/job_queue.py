"""A job queue where a worker claims a job, does the work, then acknowledges it.

A claim is a lease: if the worker is slow or dies, the lease times out.
  broken: the timeout handler drops the claim but never puts the job back -> the job vanishes.
  fixed:  the timeout handler requeues the job, and dead-letters it after too many timeouts so it stays visible.
A worker that finishes after losing its lease throws its result away instead of acknowledging.
"""
from fsmcheck import Action, Goal, Model, Rule, update

MAX_TIMEOUTS = 2


def build(requeue_on_timeout: bool) -> Model:
    def claim(s):
        if s["queued"] and s["worker"] == "idle":
            yield "worker takes the lease", update(s, queued=False, inflight=True, worker="working")

    def finish(s):
        if s["worker"] != "working":
            return
        if s["inflight"]:
            yield "work done, job acknowledged", update(s, inflight=False, done=True, worker="idle")
        else:
            yield "lease already lost, result discarded", update(s, worker="idle")

    def crash(s):
        if s["worker"] == "working":
            yield "worker dies mid-job", update(s, worker="crashed")

    def restart(s):
        if s["worker"] == "crashed":
            yield "worker comes back", update(s, worker="idle")

    def timeout(s):
        if not s["inflight"]:
            return
        timeouts = s["timeouts"] + 1
        if not requeue_on_timeout:
            yield "lease expires, claim dropped", update(s, inflight=False, timeouts=timeouts)
        elif timeouts >= MAX_TIMEOUTS:
            yield "lease expires, job dead-lettered", update(s, inflight=False, dead=True, timeouts=timeouts)
        else:
            yield "lease expires, job requeued", update(s, inflight=False, queued=True, timeouts=timeouts)

    def where(s):
        return [n for n in ("queued", "inflight", "done", "dead") if s[n]]

    return Model(
        title="job queue claim, ack and timeout (%s)" % ("requeue on timeout" if requeue_on_timeout else "drop on timeout"),
        init={"queued": True, "inflight": False, "done": False, "dead": False, "worker": "idle", "timeouts": 0},
        actions=[Action("claim", claim), Action("finish", finish), Action("crash", crash),
                 Action("restart", restart), Action("timeout", timeout)],
        rules=[Rule("job_accounted_for", "the job is always in exactly one place: queued, in flight, done or dead-lettered",
                    lambda s: len(where(s)) == 1)],
        goals=[Goal("job_can_still_finish", "from every state the job can still end up done or dead-lettered",
                    lambda s: True, lambda s: s["done"] or s["dead"])],
        final=lambda s: s["done"] or s["dead"],
        label=lambda s: "%s, worker %s, timeouts %d" % ("/".join(where(s)) or "NOWHERE", s["worker"], s["timeouts"]),
    )


MODELS = {"broken": build(False), "fixed": build(True)}
