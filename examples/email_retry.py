"""An email sender that retries when the provider call times out.

The provider may accept the message and still lose the reply, so "timed out" does not mean "not sent".
  broken: every retry asks the provider to send again -> the customer can get the email twice.
  fixed:  every attempt carries the same idempotency key, and the provider drops repeats of a key it has seen.
"""
from fsmcheck import Action, Model, Rule, update

MAX_ATTEMPTS = 3


def build(idempotency_key: bool) -> Model:
    def call_provider(s):
        """One network call. The provider may deliver or not, and the reply may or may not come back."""
        attempts = s["attempts"] + 1
        # With a key the provider remembers it and delivers each message at most once.
        repeat = idempotency_key and s["key_seen"]
        delivered = s["delivered"] + (0 if repeat else 1)
        seen = s["key_seen"] or idempotency_key  # the provider records the key only when it delivers
        yield "delivered, reply received", update(
            s, attempts=attempts, delivered=delivered, key_seen=seen, phase="done")
        yield "delivered, reply lost (timeout)", update(
            s, attempts=attempts, delivered=delivered, key_seen=seen, phase="timed_out")
        yield "rejected before delivery (timeout)", update(s, attempts=attempts, phase="timed_out")

    def send(s):
        if s["phase"] == "idle":
            yield from call_provider(s)

    def retry(s):
        if s["phase"] == "timed_out" and s["attempts"] < MAX_ATTEMPTS:
            yield from call_provider(s)

    def give_up(s):
        if s["phase"] == "timed_out" and s["attempts"] >= MAX_ATTEMPTS:
            yield "attempts exhausted", update(s, phase="gave_up")

    return Model(
        title="email sender with retry (%s)" % ("idempotency key" if idempotency_key else "no key"),
        init={"phase": "idle", "attempts": 0, "delivered": 0, "key_seen": False},
        actions=[Action("send", send), Action("retry", retry), Action("give_up", give_up)],
        rules=[
            Rule("at_most_once_delivery", "the recipient receives the email at most once",
                 lambda s: s["delivered"] <= 1),
            Rule("ack_means_delivered", "the sender only reports success if the email was delivered",
                 lambda s: s["phase"] != "done" or s["delivered"] >= 1),
        ],
        final=lambda s: s["phase"] in ("done", "gave_up"),
        label=lambda s: "%s, try %d, delivered %d" % (s["phase"], s["attempts"], s["delivered"]),
    )


MODELS = {"broken": build(False), "fixed": build(True)}
