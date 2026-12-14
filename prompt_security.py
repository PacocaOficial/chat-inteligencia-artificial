"""Proteções para o contexto enviado ao modelo de linguagem.

A validação estrutural fica nos modelos Pydantic; este módulo limita o
conteúdo que chega ao modelo e remove identificadores que não são necessários
para responder uma conversa.
"""

from __future__ import annotations

import re
from collections.abc import Iterable

MAX_MESSAGE_LENGTH = 4_000
MAX_HISTORY_MESSAGES = 20
MAX_HISTORY_LENGTH = 24_000

REDACTION = "[dado sensível removido]"

# Os padrões são deliberadamente conservadores: se um dado parece segredo ou
# identificador pessoal, ele não deve ser incluído no contexto do provedor de IA.
SENSITIVE_PATTERNS = (
    re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----.*?-----END [A-Z ]*PRIVATE KEY-----", re.IGNORECASE | re.DOTALL),
    re.compile(r"\b(?:api[_ -]?key|access[_ -]?token|refresh[_ -]?token|client[_ -]?secret|senha|password)\b\s*[:=]\s*[^\s,;]+", re.IGNORECASE),
    re.compile(r"\bBearer\s+[A-Za-z0-9._~+\-/]+=*", re.IGNORECASE),
    re.compile(r"\beyJ[a-zA-Z0-9_-]{10,}\.[a-zA-Z0-9_-]{10,}\.[a-zA-Z0-9_-]{10,}\b"),
    re.compile(r"\b[A-Z]{2}\d{2}\s?\d{4}\s?\d{4}\s?\d{4}\s?\d{4}\s?\d{2}\b"),  # IBAN
    re.compile(r"\b\d{3}\.?\d{3}\.?\d{3}-?\d{2}\b"),  # CPF
    re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b"),
    re.compile(r"(?<!\d)(?:\+?\d{1,3}[ .-]?)?(?:\(?\d{2}\)?[ .-]?)?9?\d{4}[ .-]?\d{4}(?!\d)"),
    re.compile(r"(?<!\d)(?:\d[ -]?){12,18}\d(?!\d)"),  # possível cartão
)

CONTROL_CHARACTERS = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")


def normalize_chat_text(value: str) -> str:
    """Remove caracteres de controle e espaços supérfluos de uma mensagem."""
    return CONTROL_CHARACTERS.sub("", value).strip()


def redact_sensitive_data(value: str) -> str:
    """Mascará dados pessoais, credenciais e meios de pagamento antes do envio ao modelo."""
    redacted = value
    for pattern in SENSITIVE_PATTERNS:
        redacted = pattern.sub(REDACTION, redacted)
    return redacted


def safe_model_content(value: str) -> str:
    """Normaliza e remove dados sensíveis de conteúdo não confiável."""
    return redact_sensitive_data(normalize_chat_text(value))


def history_length(contents: Iterable[str]) -> int:
    return sum(len(content) for content in contents)
