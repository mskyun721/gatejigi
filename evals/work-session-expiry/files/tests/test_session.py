from auth.session import IDLE_LIMIT, Sessions


def test_session_can_be_used_while_active():
    sessions = Sessions()
    sessions.open("t", 0)
    assert sessions.check("t", IDLE_LIMIT)


def test_closed_session_is_refused():
    sessions = Sessions()
    sessions.open("t", 0)
    sessions.close("t")
    assert not sessions.check("t", 1)
