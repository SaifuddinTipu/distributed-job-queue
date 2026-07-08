"""Unit tests for the WebSocket ConnectionManager."""
import json
import pytest
from unittest.mock import AsyncMock, MagicMock, patch

from app.websocket.manager import ConnectionManager


@pytest.fixture()
def manager():
    return ConnectionManager()


@pytest.fixture()
def mock_ws():
    ws = AsyncMock()
    ws.accept = AsyncMock()
    ws.send_text = AsyncMock()
    return ws


class TestConnectionManager:
    @pytest.mark.asyncio
    async def test_connect_accepts_websocket(self, manager, mock_ws):
        await manager.connect("job-1", mock_ws)
        mock_ws.accept.assert_awaited_once()
        assert manager.active_count == 1

    @pytest.mark.asyncio
    async def test_disconnect_removes_connection(self, manager, mock_ws):
        await manager.connect("job-1", mock_ws)
        manager.disconnect("job-1", mock_ws)
        assert manager.active_count == 0

    @pytest.mark.asyncio
    async def test_disconnect_cleans_up_empty_key(self, manager, mock_ws):
        await manager.connect("job-1", mock_ws)
        manager.disconnect("job-1", mock_ws)
        assert "job-1" not in manager._connections

    @pytest.mark.asyncio
    async def test_broadcast_sends_to_all_connections(self, manager):
        ws1, ws2 = AsyncMock(), AsyncMock()
        ws1.accept = AsyncMock()
        ws2.accept = AsyncMock()
        await manager.connect("job-2", ws1)
        await manager.connect("job-2", ws2)

        await manager.broadcast("job-2", {"status": "running"})

        ws1.send_text.assert_awaited_once_with(json.dumps({"status": "running"}))
        ws2.send_text.assert_awaited_once_with(json.dumps({"status": "running"}))

    @pytest.mark.asyncio
    async def test_broadcast_removes_dead_connections(self, manager):
        ws_dead = AsyncMock()
        ws_dead.accept = AsyncMock()
        ws_dead.send_text.side_effect = Exception("connection closed")

        await manager.connect("job-3", ws_dead)
        await manager.broadcast("job-3", {"status": "done"})

        assert manager.active_count == 0

    @pytest.mark.asyncio
    async def test_multiple_jobs_tracked_independently(self, manager):
        ws1, ws2 = AsyncMock(), AsyncMock()
        ws1.accept = AsyncMock()
        ws2.accept = AsyncMock()
        await manager.connect("job-a", ws1)
        await manager.connect("job-b", ws2)

        assert manager.active_count == 2
        manager.disconnect("job-a", ws1)
        assert manager.active_count == 1
