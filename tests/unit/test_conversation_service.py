
from datetime import datetime, timezone
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock

import pytest

from pi_controller.core.conversation_service import ConversationService
from shared.contracts import (
    AssistantChatRequest,
    ChatMessageRole,
)


@pytest.mark.asyncio
async def test_assistant_response_is_saved_once():
    store = Mock()
    store.get_messages.return_value = []

    ai_client = Mock()
    ai_client.chat = AsyncMock(
        return_value=SimpleNamespace(
            response="Hello! RoomOS is ready.",
            timestamp=datetime.now(timezone.utc),
            tool_calls=[],
        )
    )

    command_router = Mock()
    command_router.handle.return_value = None

    registry = Mock()
    registry.describe_tools.return_value = []

    service = ConversationService(
        conversation_store=store,
        ai_engine_client=ai_client,
        command_router=command_router,
        tool_registry=registry,
    )

    await service.chat(
        AssistantChatRequest(
            session_id="test-session",
            message="Hello",
        )
    )

    assistant_writes = [
        call
        for call in store.add_message.call_args_list
        if call.kwargs["role"] == ChatMessageRole.ASSISTANT
    ]

    assert len(assistant_writes) == 1
    assert (
        assistant_writes[0].kwargs["content"]
        == "Hello! RoomOS is ready."
    )
