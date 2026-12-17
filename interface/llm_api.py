from typing import Literal

from pydantic import BaseModel


class BaseMessage(BaseModel):
    role: str
    content: str | None
    name: str | None = None


class UserMessage(BaseMessage):
    role: str = "user"


class ToolFunctionCall(BaseModel):
    name: str
    arguments: str


class ToolCall(BaseModel):
    id: str
    type: Literal["function"]
    function: ToolFunctionCall


class AssistantMessage(BaseMessage):
    role: Literal["assistant"] = "assistant"
    content: str | None = None
    tool_calls: list[ToolCall] | None = None
    reasoning_details: list[dict] | None = None


class ToolMessage(BaseMessage):
    role: str = "tool"
    tool_call_id: str


class CompletionError(Exception):
    pass


class CompletionMessage(BaseModel):
    role: Literal["assistant"]
    content: str | None = None
    tool_calls: list[ToolCall] | None = None
    reasoning_details: list[dict] | None = None


class CompletionChoice(BaseModel):
    message: CompletionMessage
    finish_reason: str | None = None


class CompletionResponse(BaseModel):
    choices: list[CompletionChoice]
