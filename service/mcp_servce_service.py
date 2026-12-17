from mcp import Client

from interface.mcp_server import McpServer
from interface.tool import Tool


class McpServiceService:
    def __init__(self, mcp_servers: list[McpServer] | None = None):
        self.mcp_servers = list(mcp_servers or [])
        self.tools: dict[str, list[Tool]] = {}

    def add_mcp_server(self, mcp_server: McpServer):
        if self.get_mcp_server(mcp_server.name) is not None:
            raise ValueError("An MCP server with this name already exists.")
        self.mcp_servers.append(mcp_server)

    def get_mcp_server(self, server_name: str) -> McpServer | None:
        return next((s for s in self.mcp_servers if s.name == server_name), None)

    async def get_server_tools(self, server_name: str) -> list[Tool]:
        server = self.get_mcp_server(server_name)
        if not server:
            raise ValueError(f"Unknown MCP server: {server_name}")
        try:
            tools = await self.discover_tools(server)
        except Exception:
            self.tools.pop(server_name, None)
            raise
        self.tools[server_name] = tools
        return tools

    async def discover_tools(self, server: McpServer) -> list[Tool]:
        tools = []
        cursor = None
        seen_cursors = set()
        async with Client(server.url) as client:
            while True:
                result = await client.list_tools(cursor=cursor)
                tools.extend(Tool.from_mcp_tool(tool) for tool in result.tools)
                cursor = result.next_cursor
                if cursor is None:
                    return tools
                if cursor in seen_cursors:
                    raise ValueError("MCP server returned a repeated pagination cursor.")
                seen_cursors.add(cursor)

    async def run_tool(self, server_name: str, tool_name: str, params: dict):
        server = self.get_mcp_server(server_name)
        if not server:
            raise ValueError(f"Unknown MCP server: {server_name}")

        async with Client(server.url) as client:
            result = await client.call_tool(tool_name, arguments=params)
            return result
