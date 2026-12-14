from typing import Literal, Optional

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from prompt_security import (
    MAX_HISTORY_LENGTH,
    MAX_HISTORY_MESSAGES,
    MAX_MESSAGE_LENGTH,
    history_length,
    normalize_chat_text,
)


class PostRequest(BaseModel):
    content: str = Field(min_length=1, max_length=MAX_MESSAGE_LENGTH)

    @field_validator("content")
    @classmethod
    def validate_content(cls, value: str) -> str:
        value = normalize_chat_text(value)
        if not value:
            raise ValueError("O conteúdo não pode estar vazio.")
        return value


class User(BaseModel):
    """Compatibilidade com clientes antigos sem encaminhar perfil à IA.

    Campos adicionais enviados por versões legadas do cliente são ignorados e
    nenhum atributo de perfil é incluído no prompt.
    """

    model_config = ConfigDict(extra="ignore")
    name: Optional[str] = Field(default=None, max_length=80)

    @field_validator("name")
    @classmethod
    def normalize_name(cls, value: Optional[str]) -> Optional[str]:
        if value is None:
            return None
        return normalize_chat_text(value) or None


class ChatRequest(BaseModel):
    content: str = Field(min_length=1, max_length=MAX_MESSAGE_LENGTH)
    user: Optional[User] = None

    @field_validator("content")
    @classmethod
    def validate_content(cls, value: str) -> str:
        value = normalize_chat_text(value)
        if not value:
            raise ValueError("A mensagem não pode estar vazia.")
        return value


class Message(BaseModel):
    role: Literal["user", "assistant"]
    content: str = Field(min_length=1, max_length=MAX_MESSAGE_LENGTH)

    @field_validator("content")
    @classmethod
    def validate_content(cls, value: str) -> str:
        value = normalize_chat_text(value)
        if not value:
            raise ValueError("A mensagem não pode estar vazia.")
        return value


class ChatRequestV2(BaseModel):
    user: Optional[User] = None
    messages: list[Message] = Field(min_length=1, max_length=MAX_HISTORY_MESSAGES)

    @model_validator(mode="after")
    def validate_history(self):
        if self.messages[-1].role != "user":
            raise ValueError("A última mensagem do histórico deve ser do usuário.")
        if history_length(message.content for message in self.messages) > MAX_HISTORY_LENGTH:
            raise ValueError("O histórico de mensagens excede o tamanho permitido.")
        return self


class ChatRequestImage(BaseModel):
    image_path: Optional[str] = None
    image_base64: Optional[str] = None
