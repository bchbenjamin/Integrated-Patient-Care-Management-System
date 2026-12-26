from app.core.oauth_state import consume_oauth_state, issue_oauth_state


def test_oauth_state_is_random_session_bound_and_one_time():
    session = {}
    state = issue_oauth_state(session, "provider_state")
    assert len(state) >= 40
    assert consume_oauth_state(session, "provider_state", state)
    assert not consume_oauth_state(session, "provider_state", state)


def test_oauth_state_rejects_mismatch_and_consumes_attempt():
    session = {}
    state = issue_oauth_state(session, "provider_state")
    assert not consume_oauth_state(session, "provider_state", "attacker-controlled")
    assert not consume_oauth_state(session, "provider_state", state)


def test_oauth_state_rejects_missing_values():
    assert not consume_oauth_state({}, "provider_state", "anything")
    session = {"provider_state": "expected"}
    assert not consume_oauth_state(session, "provider_state", None)
