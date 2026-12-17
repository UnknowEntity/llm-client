from typing import Literal

from pydantic import BaseModel


class BaseMessage(BaseModel):
    role: str
    content: str
    name: str | None = None


class UserMessage(BaseMessage):
    role: str = "user"


class AssistantMessage(BaseMessage):
    role: str = "assistant"


class ToolMessage(BaseMessage):
    role: str = "tool"
    tool_call_id: str


class CompletionError(Exception):
    pass


class CompletionMessage(BaseModel):
    role: Literal["assistant"]
    content: str


class CompletionChoice(BaseModel):
    message: CompletionMessage
    finish_reason: str | None = None


class CompletionResponse(BaseModel):
    choices: list[CompletionChoice]
