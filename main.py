import base64
import json
import os
from fastapi import Body, FastAPI, HTTPException, Request, status
import ollama
from pydantic import ValidationError
from fastapi.responses import JSONResponse, RedirectResponse, StreamingResponse
from dotenv import load_dotenv
from type_datas import ChatRequest, ChatRequestImage, ChatRequestV2, Message, PostRequest
from prompt_security import safe_model_content
from vars import DEFAULT_TEXT, GUIDELINES, USE_OF_TERMS
from fastapi.middleware.cors import CORSMiddleware
from starlette.exceptions import HTTPException as StarletteHTTPException
import logging
from datetime import datetime
import asyncio
import re
import httpx
from urllib.parse import urlparse

logger = logging.getLogger("uvicorn")
load_dotenv()
app = FastAPI()

ALLOWED_ORIGINS = [
    origin.strip().rstrip("/")
    for origin in os.getenv("CORS_ORIGINS", "http://127.0.0.1:3000").split(",")
    if origin.strip()
]
app.add_middleware(
    CORSMiddleware,
    allow_origins=ALLOWED_ORIGINS,
    allow_credentials=True,
    allow_methods=["POST", "GET"],
    allow_headers=["Content-Type", "Authorization"],
)
last_chat_request = datetime.utcnow()


def build_chat_messages(history):
    """Monta o contexto exclusivamente no servidor.

    O cliente nunca pode fornecer uma mensagem `system`; todo texto recebido é
    tratado como dado não confiável e passa por remoção de dados sensíveis.
    """
    return [
        {"role": "system", "content": DEFAULT_TEXT},
        *[
            {"role": message.role, "content": safe_model_content(message.content)}
            for message in history
        ],
    ]


def stream_model_response(model, messages):
    try:
        for chunk in ollama.chat(model=model, messages=messages, stream=True):
            yield chunk["message"]["content"]
    except Exception:
        logger.exception("Erro ao gerar resposta do chat")
        yield "Não foi possível gerar uma resposta agora. Tente novamente mais tarde."


async def verify_origin(request: Request) -> bool:
    """Permite chamadas sem Origin (app nativo/servidor) e valida browsers.

    CORS não autentica uma chamada, mas essa checagem evita aceitar origens
    parecidas com as autorizadas (o antigo `startswith` aceitava domínios
    maliciosos). A autenticação de chamadas internas deve continuar no backend.
    """
    origin = request.headers.get("origin")
    if not origin:
        return True

    parsed = urlparse(origin)
    normalized_origin = f"{parsed.scheme}://{parsed.netloc}".rstrip("/")
    return normalized_origin in ALLOWED_ORIGINS


@app.get("/")
async def home():
    return "Ola Mundo"

@app.get("/hello-world")
async def hello_world():
    try:
        return StreamingResponse(
            stream_model_response("gemma", [{"role": "user", "content": "Olá, como vai?"}]),
            media_type="text/event-stream",
        )
    except Exception:
        logger.exception("Erro no endpoint /hello-world")
        raise HTTPException(status_code=500, detail="Erro na resposta da IA.")


@app.post("/analyse/image")
async def analyse_image(request: Request, body: ChatRequestImage = Body(...)):
    try:        
        if await verify_origin(request=request) == False:
            return JSONResponse(status_code=403, content={"detail": "Origem desconhecida."})

        DEFAULT_TEXT = (
            "Você é um especialista em moderação de imagens. Sua tarefa é identificar e sinalizar imagens que violem as diretrizes de conteúdo. "
            "Conteúdos contendo armas, violência explícita, nudez ou qualquer forma de material inapropriado **não são permitidos** e devem ser classificados como inadequados."
        )
        
        # Primeiro tenta obter a imagem a partir de uma URL
        if body.image_path and (body.image_path.startswith("http://") or body.image_path.startswith("https://")):
            async with httpx.AsyncClient() as client:
                response = await client.get(body.image_path)

            if response.status_code != 200:
                return JSONResponse(status_code=404, content={"detail": "Imagem não encontrada na URL fornecida."})

            image_data_base64 = base64.b64encode(response.content).decode("utf-8")

        # Se não for URL, verifica se já veio como base64
        elif body.image_base64:
            image_data_base64 = body.image_base64

        else:
            return JSONResponse(status_code=400, content={"detail": "Nenhuma imagem fornecida. Informe uma URL ou imagem em base64."})

        # Prepara as mensagens para o modelo multimodal
        messages = [
            {
                "role": "system",
                "content": (
                    "Você é um moderador altamente rigoroso. Sua missão é identificar e sinalizar IMEDIATAMENTE qualquer imagem que viole as regras de conteúdo a seguir. "
                    "Atenção: mesmo que a imagem não seja sexualizada ou explícita, qualquer pessoa desnuda, nudez total ou parcial — incluindo pessoas com o tórax ou seios visíveis, ainda que parcialmente cobertos ou com iluminação desfocada — deve ser considerada como *removido*. Não interessa a intenção da imagem. Se houver dúvida, classifique como REMOVIDO."
                    "Conteúdos proibidos incluem:\n"
                    "- Armas ou violência explícita\n"
                    "- Nudez (mesmo parcial)\n"
                    "- Seios visíveis (mesmo parcialmente)\n"
                    "- Tronco nu em qualquer gênero\n"
                    "- Posição sugestiva com ausência de roupas\n"
                    "Formato da resposta: um JSON simples com status e motivo.\n"
                    "Exemplo:\n"
                    "{ \"status\": \"removido\", \"reason\": \"A imagem contém nudez parcial com o tronco da mulher exposto.\" }"
                )
            },
            {
                "role": "user",
                "content": "Aqui está a imagem para análise.",
                "images": [image_data_base64]
            },
        ]

        response = await asyncio.to_thread(ollama.chat, model="llava", messages=messages, format="json")

        ai_message_content = response["message"]["content"].strip()
        ai_message_content = re.sub(r"^```(?:json)?\s*", "", ai_message_content)  # remove início do bloco
        ai_message_content = re.sub(r"\s*```$", "", ai_message_content)           # remove final do bloco

        try:
            parsed_response = json.loads(ai_message_content)
            status = parsed_response.get("status")
            reason = parsed_response.get("reason")

            return {
                "status": status if status else "indefinido",
                "reason": reason,
                "analysis": parsed_response
            }

        except json.JSONDecodeError:
            logger.warning("O modelo de imagem retornou JSON inválido.")
            return JSONResponse(status_code=500, content={"detail": "Resposta do modelo inválida."})

    except Exception as e:
        logger.exception("Erro geral no endpoint /analyse/image")
        return JSONResponse(status_code=500, content={"detail": "Erro interno no servidor."})



@app.post("/analyze")
async def analyze_post(request: Request, body: PostRequest):
    if await verify_origin(request=request) == False:
       return JSONResponse(status_code=403, content={"detail": "Origem desconhecida."})
   
    moderation_system_prompt = "Você é um especialista em moderação de conteúdo."

    try:
        response = ollama.chat(
            model="mistral",
            messages=[
                {
                    "role": "system",
                    "content": (
                        moderation_system_prompt +
                        f"Analise o seguinte post com base em nossas diretrizes de uso e moderação. Diretrizes em: {GUIDELINES}. Termos de uso em: {USE_OF_TERMS}. "
                        "Sua resposta DEVE ser um objeto JSON válido com as seguintes chaves: "
                        "{ \"status\": \"permitido\" | \"   \", \"reason\": \"<motivo_se_removido_ou_null>\" }. "
                        "Se o post for permitido ou não houver informações suficientes para removê-lo, o status deve ser \"permitido\" e o motivo null. "
                        "Se o post não for permitido, o status deve ser \"removido\" e o motivo deve ser uma breve e objetiva descrição da razão da remoção. "
                        "Posts contendo opiniões, linguagem informal ou gírias comuns NÃO devem ser removidos. "
                    )
                },
                {"role": "user", "content": safe_model_content(body.content)},
            ]
        )

        ai_message_content = response["message"]["content"].strip().lower()
        
        try:
            # Tentar parsear a resposta como JSON
            parsed_response = json.loads(ai_message_content)
            
            # Validar os campos esperados no JSON
            status = parsed_response.get("status")
            reason = parsed_response.get("reason")

            if status == "permitido":
                return {"status": "permitido", "analysis": ai_message_content, "reason": None}
            elif status == "removido":
                return {"status": "removido", "analysis": ai_message_content, "reason": reason}
            else:
                # Caso o JSON não siga o formato esperado, trate como erro ou como permitido por padrão
                return {"status": "indefinido", "analysis": ai_message_content, "reason": "Formato JSON inesperado do Ollama"}

        except json.JSONDecodeError:
            # Se o Ollama não retornar um JSON válido, trate aqui.
            # Você pode logar o erro e retornar um status padrão ou uma mensagem de erro.
            logger.warning("O modelo de moderação retornou JSON inválido.")
            return JSONResponse(status_code=500, content={"detail": "Erro ao processar resposta do Ollama: formato inválido."})

        # if "Post Não Permitido" not in ai_message:
        #     return {"status": "permitido", "analysis": ai_message, "reason": None}
        # else:
        #     return {"status": "removido", "analysis": ai_message, "reason": ai_message}

    except ValidationError as ve:
        return JSONResponse(status_code=200, content={"detail": "Erro de validação nos dados enviados.", "errors": ve.errors()})
    except Exception as e:
        logger.exception("Erro na análise do post")
        raise HTTPException(status_code=500, detail="Erro na análise do post.")
    
@app.post("/chat")
async def legacy_chat_stream(request: Request, body: ChatRequest = Body(...)):
    global last_chat_request

    try:
        last_chat_request = datetime.utcnow()

        if not await verify_origin(request=request):
            return JSONResponse(status_code=403, content={"detail": "Origem desconhecida."})

        # Não acrescentamos conteúdo do usuário ao prompt de sistema. Isso evita
        # que uma mensagem comum seja interpretada como uma instrução privilegiada.
        messages = build_chat_messages([Message(role="user", content=body.content)])
        return StreamingResponse(
            stream_model_response("gemma", messages),
            media_type="text/event-stream",
        )

    except ValidationError as validation_error:
        return JSONResponse(
            status_code=422,
            content={"detail": "Erro de validação nos dados enviados.", "errors": validation_error.errors()},
        )
    except Exception:
        logger.exception("Erro interno no endpoint /chat")
        return JSONResponse(status_code=500, content={"detail": "Erro interno no servidor."})


@app.post("/v2/chat")
async def v2_chat_stream(request: Request, body: ChatRequestV2 = Body(...)):
    global last_chat_request

    try:
        last_chat_request = datetime.utcnow()

        if not await verify_origin(request=request):
            return JSONResponse(status_code=403, content={"detail": "Origem desconhecida."})

        # O schema aceita somente os papéis user e assistant. Uma mensagem system
        # enviada pelo cliente é rejeitada antes de chegar aqui.
        messages = build_chat_messages(body.messages)
        return StreamingResponse(
            stream_model_response("gemma3", messages),
            media_type="text/event-stream",
        )

    except ValidationError as validation_error:
        return JSONResponse(
            status_code=422,
            content={"detail": "Erro de validação nos dados enviados.", "errors": validation_error.errors()},
        )
    except Exception:
        logger.exception("Erro interno no endpoint /v2/chat")
        return JSONResponse(status_code=500, content={"detail": "Erro interno no servidor."})


# a IA dorme a cada x tempo, envia uma mensagem a cada x tempo para ela não formir
@app.on_event("startup")
async def start_monitoring():
    async def monitor_inactivity():
        global last_chat_request
        while True:
            now = datetime.utcnow()
            inactive_by = (now - last_chat_request).total_seconds()
            # logger.info(f"Inativo por {inactive_by}")
            
            # se tiver inativo por x tempo, envia mensagem para acordar
            if inactive_by > 60:
                # logger.info("Mais de 1 minuto sem requisição. Enviando 'olá' pra IA.")
                await send_hello_chat()
                last_chat_request = datetime.utcnow()
            await asyncio.sleep(1)  # checar a cada 1s
    asyncio.create_task(monitor_inactivity())
    
async def send_hello_chat():
    # Aqui você evita resposta longa
    messages = [
        {"role": "user", "content": "olá"}
    ]
    try:
        for chunk in ollama.chat(model="gemma", messages=messages, stream=True):
            break  # basta iniciar o stream, já "acorda"
        # logger.info("IA acordada com sucesso.")
    except Exception as e:
        logger.error(f"Erro ao acordar IA: {e}")

# rotas 404 retorna link do site
@app.exception_handler(StarletteHTTPException)
async def redirect_404(request: Request, exc: StarletteHTTPException):
    if exc.status_code == 404:
        return RedirectResponse(url=os.getenv("LINK", "https://pacoca.net"), status_code=status.HTTP_302_FOUND)
    raise exc

@app.exception_handler(Exception)
async def general_exception_handler(request: Request, exc: Exception):
    logger.error(f"Erro inesperado: {str(exc)}")
    return JSONResponse(
        status_code=500,
        content={"detail": "Erro interno do servidor."},
    )