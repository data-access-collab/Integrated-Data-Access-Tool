from __future__ import annotations

import pytest

from idat.dsa40_applications.states import (
    CASE_ACTION_TRANSITIONS,
    CASE_STATE_OF,
    INDEPENDENT_CASE_STATES,
    MESSAGE_TRANSITIONS,
    ApplicationState,
    CaseAction,
    CaseState,
    ReceivedMessageType,
    SentMessageType,
    case_state,
    expected_messages,
    is_expected,
    next_state,
)

State = ApplicationState
Received = ReceivedMessageType
Sent = SentMessageType
# Nothing is expected once the application is withdrawn
END_STATES = {State.WITHDRAWN}


def test_every_application_state_leads_to_a_case_state():
    assert set(CASE_STATE_OF) == set(ApplicationState)


def test_independent_states_are_never_derived():
    assert not set(INDEPENDENT_CASE_STATES) & set(CASE_STATE_OF.values())


def test_without_application_the_case_is_a_draft():
    assert case_state(None) == CaseState.DRAFT


@pytest.mark.parametrize("independent", INDEPENDENT_CASE_STATES)
def test_an_independent_state_wins(independent):
    assert case_state(ApplicationState.ACCEPTED, independent) == independent


# --- Messages ------------------------------------------------------------------------


def test_every_message_type_has_a_transition():
    assert set(MESSAGE_TRANSITIONS) == set(Received) | set(Sent)


def test_every_application_state_can_be_reached():
    reached = {t.leads_to for t in MESSAGE_TRANSITIONS.values()}
    # A new application starts as a draft
    assert reached | {State.DRAFT} >= set(State)


@pytest.mark.parametrize("state", sorted(set(State) - END_STATES))
def test_every_state_but_the_end_has_an_expected_way_out(state):
    assert any(
        next_state(state, message_type) != state
        for message_type in expected_messages(state)
    )


@pytest.mark.parametrize("state", sorted(END_STATES))
def test_nothing_is_expected_in_an_end_state(state):
    assert expected_messages(state) == set()


@pytest.mark.parametrize("state", sorted(set(State) - {State.DRAFT, State.WITHDRAWN}))
def test_a_submitted_application_can_be_withdrawn(state):
    assert is_expected(state, Sent.WITHDRAWAL)
    assert next_state(state, Sent.WITHDRAWAL) == State.WITHDRAWN


def test_a_message_without_a_state_keeps_the_current_one():
    assert next_state(State.REQUIRES_RESPONSE, Sent.INQUIRY) == State.REQUIRES_RESPONSE


def test_an_unexpected_message_still_leads_to_its_state():
    assert not is_expected(State.WITHDRAWN, Received.GRANT)
    assert next_state(State.WITHDRAWN, Received.GRANT) == State.ACCEPTED


# --- Case actions --------------------------------------------------------------------


def test_every_case_action_has_a_transition():
    assert set(CASE_ACTION_TRANSITIONS) == set(CaseAction)


def test_case_actions_set_exactly_the_independent_states():
    reached = {t.leads_to for t in CASE_ACTION_TRANSITIONS.values()}
    assert reached == set(INDEPENDENT_CASE_STATES)
