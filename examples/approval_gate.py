"""A message that needs two approvals before it can be sent.

An approval is recorded against a version of the message (0 means none yet).
  broken: editing after approval leaves the old approvals standing, so the edited text goes out unreviewed.
  fixed:  an edit clears both approvals, so the gate has to be passed again.
"""
from fsmcheck import Action, Model, Rule, update

MAX_VERSION = 2


def build(edit_clears_approvals: bool) -> Model:
    def approve_first(s):
        if s["sent"] == 0 and s["ok1"] == 0:
            yield "first reviewer approves", update(s, ok1=s["version"])

    def approve_second(s):
        if s["sent"] == 0 and s["ok1"] != 0 and s["ok2"] == 0:
            yield "second reviewer approves", update(s, ok2=s["version"])

    def edit(s):
        if s["sent"] == 0 and s["version"] < MAX_VERSION:
            changes = {"version": s["version"] + 1}
            if edit_clears_approvals:
                changes.update(ok1=0, ok2=0)
            yield "author edits the text", update(s, **changes)

    def send(s):
        if s["sent"] == 0 and s["ok1"] != 0 and s["ok2"] != 0:
            yield "message sent", update(s, sent=s["version"])

    return Model(
        title="two-step approval gate (%s)" % ("edit clears approvals" if edit_clears_approvals else "approvals survive edits"),
        init={"version": 1, "ok1": 0, "ok2": 0, "sent": 0},
        actions=[Action("approve_first", approve_first), Action("approve_second", approve_second),
                 Action("edit", edit), Action("send", send)],
        rules=[
            Rule("no_send_without_approval", "the text that is sent is exactly the version both reviewers approved",
                 lambda s: s["sent"] == 0 or s["sent"] == s["ok1"] == s["ok2"]),
            Rule("approval_order", "the second approval never exists without the first",
                 lambda s: s["ok2"] == 0 or s["ok1"] != 0),
        ],
        final=lambda s: s["sent"] != 0,
        label=lambda s: "v%d, approved %s/%s, sent %s" % (
            s["version"], s["ok1"] or "-", s["ok2"] or "-", ("v%d" % s["sent"]) if s["sent"] else "no"),
    )


MODELS = {"broken": build(False), "fixed": build(True)}
