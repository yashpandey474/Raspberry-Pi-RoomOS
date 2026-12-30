
import pytest

from pi_controller.core.conversation_store import ConversationStore
from shared.contracts import ChatMessageRole


@pytest.fixture
def store(tmp_path):
    return ConversationStore(
        db_path=tmp_path / "conversation_test.db"
    )


def test_database_health(store):
    assert store.health_check() is True


def test_messages_persist_and_retrieve(store):
    store.add_message(
        "session-1",
        ChatMessageRole.USER,
        "Hello",
    )

    store.add_message(
        "session-1",
        ChatMessageRole.ASSISTANT,
        "Hello! How can I help?",
    )

    messages = store.get_messages("session-1")

    assert len(messages) == 2
    assert messages[0].role == ChatMessageRole.USER
    assert messages[1].role == ChatMessageRole.ASSISTANT


def test_retrieves_latest_messages_in_chronological_order(store):
    for i in range(5):
        store.add_message(
            "session-1",
            ChatMessageRole.USER,
            f"Message {i}",
        )

    messages = store.get_messages(
        session_id="session-1",
        limit=3,
    )

    assert [message.content for message in messages] == [
        "Message 2",
        "Message 3",
        "Message 4",
    ]


def test_sessions_are_isolated(store):
    store.add_message(
        "session-1",
        ChatMessageRole.USER,
        "First session",
    )

    store.add_message(
        "session-2",
        ChatMessageRole.USER,
        "Second session",
    )

    messages = store.get_messages("session-1")

    assert len(messages) == 1
    assert messages[0].content == "First session"


def test_empty_message_is_rejected(store):
    with pytest.raises(ValueError):
        store.add_message(
            "session-1",
            ChatMessageRole.USER,
            "",
        )


def test_database_persists_across_instances(tmp_path):
    db_path = tmp_path / "persistent.db"

    first_store = ConversationStore(db_path=db_path)
    first_store.add_message(
        "session-1",
        ChatMessageRole.USER,
        "Persist this",
    )

    second_store = ConversationStore(db_path=db_path)

    messages = second_store.get_messages("session-1")

    assert len(messages) == 1
    assert messages[0].content == "Persist this"
