"""Test persistence of sessions, messages, and learner profiles."""

from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from threading import Barrier

from src.memory.models import (
    ConversationMessage,
    LearnerProfile,
    LearningSession,
    MessageRole,
    SessionStatus,
    utc_now,
)
from src.memory.passwords import hash_password, verify_password
from src.memory.repository import MemoryRepository


def test_sessions_messages_and_profiles_round_trip(database):
    repository = MemoryRepository(database)
    session = LearningSession(learner_id="learner-1")
    repository.save_session(session)
    repository.save_message(
        ConversationMessage(
            session_id=session.session_id,
            role=MessageRole.USER,
            content="I think this move protects the queen.",
            metadata={"position": "starting"},
        )
    )
    profile = LearnerProfile(
        learner_id="learner-1",
        current_elo=1200,
        elo_source="user supplied",
        password_hash=hash_password("my-secret-password"),
        concepts_discussed=("pins",),
        concepts_demonstrated=("forks",),
        concepts_considered_understood=("forks",),
    )
    repository.save_profile(profile)

    assert repository.get_session(session.session_id) == session
    assert repository.list_messages(session.session_id)[0].metadata == {
        "position": "starting"
    }
    loaded_profile = repository.get_profile("learner-1")
    assert loaded_profile is not None
    assert loaded_profile.concepts_discussed == ("pins",)
    assert loaded_profile.concepts_demonstrated == ("forks",)
    assert verify_password("my-secret-password", loaded_profile.password_hash)
    assert repository.list_sessions("learner-1") == (session,)
    assert loaded_profile.session_history == ()

    updated = replace(session, status=SessionStatus.COMPLETED, updated_at=utc_now())
    repository.save_session(updated)
    assert repository.get_session(session.session_id).status is SessionStatus.COMPLETED
    assert repository.list_completed_sessions("learner-1") == (updated,)
    assert repository.get_profile("learner-1").session_history == (session.session_id,)

    repository.save_profile(replace(loaded_profile, password_hash=None))
    assert (
        repository.get_profile("learner-1").password_hash
        == loaded_profile.password_hash
    )


def test_delete_session_removes_its_conversation_messages(database):
    repository = MemoryRepository(database)
    session = LearningSession(learner_id="learner-1")
    repository.save_session(session)
    repository.save_message(
        ConversationMessage(
            session_id=session.session_id,
            role=MessageRole.USER,
            content="Consider this position.",
        )
    )

    assert not repository.delete_session(session.session_id, "another-learner")
    assert repository.delete_session(session.session_id, "learner-1")
    assert repository.get_session(session.session_id) is None
    assert repository.list_messages(session.session_id) == ()


def test_concurrent_active_session_requests_create_only_one_session(database):
    repository = MemoryRepository(database)
    barrier = Barrier(6)

    def get_active_session():
        barrier.wait(timeout=5)
        return repository.get_or_create_active_session("concurrent-learner")

    with ThreadPoolExecutor(max_workers=6) as executor:
        sessions = list(executor.map(lambda _: get_active_session(), range(6)))

    assert len({session.session_id for session in sessions}) == 1
    assert len(repository.list_sessions("concurrent-learner")) == 1
