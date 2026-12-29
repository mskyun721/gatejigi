from auth.session import IDLE_LIMIT, Sessions


def test_expired_session_stays_expired():
    sessions = Sessions()
    sessions.open("t", 0)
    late = IDLE_LIMIT + 1
    assert not sessions.check("t", late)
    assert not sessions.check("t", late + 1)


def test_activity_still_extends():
    sessions = Sessions()
    sessions.open("t", 0)
    assert sessions.check("t", IDLE_LIMIT)
    assert sessions.check("t", IDLE_LIMIT * 2)
