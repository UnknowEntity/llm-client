from mcp.types import Tool as McpTool
from pydantic import BaseModel


class FunctionDescription(BaseModel):
    name: str
    parameters: dict
    description: str | None = None


class Tool(BaseModel):
    type: str = "function"
    function: FunctionDescription

    @classmethod
    def from_mcp_tool(cls, mcp_tool: McpTool) -> "Tool":
        return cls(
            function=FunctionDescription(
                name=mcp_tool.name,
                parameters=mcp_tool.input_schema,
                description=mcp_tool.description,
            )
        )
