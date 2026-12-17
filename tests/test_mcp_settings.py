import asyncio
import socket
import tempfile
import unittest
from pathlib import Path
from unittest.mock import AsyncMock, Mock, patch

import uvicorn
from mcp.server.mcpserver import MCPServer
from mcp.types import ListToolsResult, Tool as McpTool
from nicegui import ui

from interface.mcp_server import McpServer
from interface.llm_api import CompletionMessage, ToolCall, ToolFunctionCall
from interface.tool import Tool
from interface.user_config import UserConfig
from repository.user_config_repository import FileUserConfigRepository
from service.mcp_servce_service import McpServiceService
from service.chat_service import ChatService
from service.user_config_service import UserConfigService
from ui.components.model_settings import ModelSettings


class McpSettingsTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp_dir.cleanup)
        path_patch = patch(
            "repository.user_config_repository.get_save_dir",
            return_value=Path(self.temp_dir.name),
        )
        path_patch.start()
        self.addCleanup(path_patch.stop)
        self.repository = FileUserConfigRepository()
        self.config = UserConfigService.load(self.repository)
        self.ui = Mock()
        self.settings = ModelSettings(self.ui, self.config)

    async def test_real_url_connection_persists_server_and_lists_tools(self):
        server = MCPServer("test")

        @server.tool()
        def greet(name: str) -> str:
            """Greet someone."""
            return f"Hello {name}"

        app = server.streamable_http_app()
        sock = socket.socket()
        sock.bind(("127.0.0.1", 0))
        sock.listen()
        url = f"http://127.0.0.1:{sock.getsockname()[1]}/mcp"
        uvicorn_server = uvicorn.Server(uvicorn.Config(app, log_level="error"))
        task = asyncio.create_task(uvicorn_server.serve(sockets=[sock]))
        try:
            async with asyncio.timeout(10):
                while not uvicorn_server.started:
                    if task.done():
                        await task
                        self.fail("MCP server stopped before starting")
                    await asyncio.sleep(0.01)
            self.assertTrue(await self.settings.connect_mcp_server(" Test ", url))
            self.assertEqual(self.repository.load().mcp_servers, [McpServer(name="Test", url=url)])
            tools = self.settings.mcp_service.tools["Test"]
            self.assertEqual([tool.function.name for tool in tools], ["greet"])
            self.assertIn("name", tools[0].function.parameters["properties"])

            reloaded = ModelSettings(self.ui, UserConfigService.load(self.repository))
            await reloaded.mcp_service.get_server_tools("Test")
            self.assertEqual(reloaded.mcp_service.tools["Test"][0].function.name, "greet")
            result = await reloaded.mcp_service.run_tool("Test", "greet", {"name": "Ada"})
            self.assertFalse(result.is_error)
            self.assertIn("Hello Ada", result.content[0].text)

            api = Mock()
            chat = ChatService(api, reloaded.mcp_service)
            alias = chat._available_tools()[0][0].function.name
            api.completion_with_tools = AsyncMock(side_effect=[
                CompletionMessage(role="assistant", tool_calls=[
                    ToolCall(id="call", type="function", function=ToolFunctionCall(
                        name=alias, arguments='{"name":"Ada"}'
                    ))
                ]),
                CompletionMessage(role="assistant", content="Hello Ada"),
            ])
            approve = AsyncMock(return_value=True)
            self.assertEqual(await chat.completion("source", "model", "greet", approve), "Hello Ada")
            approve.assert_awaited_once_with("Test", "greet", {"name": "Ada"})
            sent_messages = api.completion_with_tools.await_args_list[1].args[2]
            self.assertIn("Hello Ada", sent_messages[-1].content)
        finally:
            uvicorn_server.should_exit = True
            await task
            sock.close()

    async def test_invalid_duplicate_and_failed_connections_are_not_saved(self):
        discover = AsyncMock(side_effect=ConnectionError("offline"))
        self.settings.mcp_service.discover_tools = discover
        self.assertFalse(await self.settings.connect_mcp_server("", "http://localhost/mcp"))
        self.assertFalse(await self.settings.connect_mcp_server("server", "ftp://localhost/mcp"))
        discover.assert_not_awaited()
        with self.assertLogs("utils.logger", level="ERROR"):
            self.assertFalse(await self.settings.connect_mcp_server("server", "http://localhost/mcp"))
        self.assertEqual(self.repository.load().mcp_servers, [])
        self.assertEqual(self.settings.mcp_service.mcp_servers, [])

        discover.side_effect = None
        discover.return_value = []
        self.assertTrue(await self.settings.connect_mcp_server("server", "http://localhost/mcp"))
        self.assertFalse(await self.settings.connect_mcp_server("server", "http://other/mcp"))
        self.assertEqual(discover.await_count, 2)

    async def test_save_failure_does_not_add_server(self):
        self.settings.mcp_service.discover_tools = AsyncMock(return_value=[])
        with patch.object(self.repository, "save", side_effect=OSError("disk full")):
            with self.assertLogs("utils.logger", level="ERROR"):
                self.assertFalse(await self.settings.connect_mcp_server("server", "http://localhost/mcp"))
        self.assertEqual(self.config.config.mcp_servers, [])
        self.assertEqual(self.settings.mcp_service.mcp_servers, [])
        self.ui.notify.assert_called_with("Could not save the MCP server.", type="negative")

    async def test_pagination_and_failed_refresh_clear_stale_tools(self):
        server = McpServer(name="server", url="http://localhost/mcp")
        service = McpServiceService([server])
        client = AsyncMock()
        client.list_tools.side_effect = [
            ListToolsResult(tools=[McpTool(name="one", inputSchema={})], nextCursor="next"),
            ListToolsResult(tools=[McpTool(name="two", inputSchema={})]),
        ]
        context = Mock()
        context.__aenter__ = AsyncMock(return_value=client)
        context.__aexit__ = AsyncMock(return_value=False)
        with patch("service.mcp_servce_service.Client", return_value=context):
            tools = await service.get_server_tools("server")
        self.assertEqual([tool.function.name for tool in tools], ["one", "two"])
        self.assertEqual(client.list_tools.await_args_list[1].kwargs, {"cursor": "next"})

        with patch.object(service, "discover_tools", side_effect=ConnectionError("offline")):
            with self.assertRaises(ConnectionError):
                await service.get_server_tools("server")
        self.assertNotIn("server", service.tools)


class McpDialogTests(unittest.TestCase):
    def test_dialog_lists_tools_with_their_server(self):
        config = UserConfig(model={}, mcp_servers=[McpServer(name="Test", url="http://localhost/mcp")])
        settings = ModelSettings(ui, UserConfigService(config))
        settings.mcp_service.tools["Test"] = [
            Tool.from_mcp_tool(McpTool(name="greet", inputSchema={}, description="Greeting tool"))
        ]
        dialog = settings.render()
        try:
            texts = [getattr(element, "text", "") for element in dialog.descendants()]
            self.assertIn("Test", texts)
            self.assertIn("greet", texts)
            self.assertIn("Greeting tool", texts)
        finally:
            dialog.delete()


if __name__ == "__main__":
    unittest.main()
