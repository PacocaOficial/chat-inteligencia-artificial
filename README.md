# Chat e moderador de Conteúdo com IA

Chat de IA utilizando Ollama localmente com Python para responder perguntas de uma rede social, além de moderar conteúdo

<img width="1919" height="927" alt="image" src="https://github.com/user-attachments/assets/c31ab745-66a2-4b17-a55d-1a7090501e93" />

<img width="1916" height="920" alt="image" src="https://github.com/user-attachments/assets/3e150e0e-95a4-49f0-a3e5-5c1b32417288" />

Design antigo
<img width="100%" alt="image" src="https://github.com/user-attachments/assets/9911e888-42f2-40ea-9c7e-5408133cf9d3" />


## Tecnologias Utilizadas
- **FastAPI**: Framework para a criação da API de validação
- **Ollama**: IA utilizada para analisar o conteúdo dos posts
- **gemma**: Modelo de IA performatico
- **Python**: Linguagem de programação principal do projeto

## Como Funciona
1. Sempre que um novo post é publicado na sua plataforma, uma requisição é enviada para esta API.
2. A IA analisa o conteúdo do post e determina se ele é permitido ou deve ser removido.
3. Caso o post seja inadequado, a API realiza uma requisição ao backend da plataforma para excluí-lo automaticamente.
4. Ao mandar uma mensagem no chat, a IA responde com base no contexto do Paçoca.

## Instalação e Execução

1. Clone este repositório:
   ```sh
   git clone https://github.com/JoaoEnrique/chat-inteligencia-artificial
   cd seu-repositorio
   ```
2. Crie um ambiente virtual (opcional, mas recomendado):
   ```sh
   python -m venv env
   source env/bin/activate  # Linux/macOS
   env\Scripts\activate  # Windows
   ```
3. Instale as dependências:
   ```sh
   pip install -r requirements.txt
   ```
4. Certifique-se de que o modelo está instalado no Ollama:
   ```sh
   ollama pull mistral
   ```
5. Execute a API:
   ```sh
   uvicorn main:app --reload --port 8082
   ```

## Uso da API

### Validação de Post
- **Endpoint:** `POST /analyze`
- **Request:**
  ```json
  {
    "content": "Texto do post aqui"
  }
  ```
- **Response:**
  ```json
  {
    "status": "permitido",
    "analysis": "Post Permitido"
  }
  ```
  ou
  ```json
  {
    "status": "removido",
    "analysis": "Motivo pelo qual o post foi removido"
  }
  ```

### Validação de Imagen
- **Endpoint:** `POST /analyze/image`
- **Request: (envia um dos dois formatos)**
  ```json
  {
    "image_path": "path"
    "image_base64": "path"
  }
  ```
- **Response:**
  ```json
  {
    "status": "permitido",
    "reason": "Post Permitido",
    "analysis": "Resposta completa"
  }
  ```
  ou
  ```json
  {
    "status": "removido",
    "reason": "Motivo pelo qual o post foi removido",
    "analysis": "Resposta completa"
  }
  ```

### Chat
- **Endpoints:** `POST /chat` e `POST /v2/chat`
- **Segurança:** o servidor cria a mensagem de sistema. O cliente não pode enviar mensagens com o papel `system`; o histórico aceita apenas `user` e `assistant`.
- **Privacidade:** dados de perfil não são usados no prompt. Antes de uma mensagem chegar ao modelo, a API mascara e-mails, telefones, CPF, possíveis cartões, tokens, chaves, senhas e códigos Bearer.

#### Mensagem única (`POST /chat`)
```json
{
  "content": "Como altero minhas configurações de privacidade?"
}
```

O campo opcional `user` é aceito somente por compatibilidade com clientes antigos; seus atributos não são incluídos no contexto da IA.

#### Histórico (`POST /v2/chat`)
```json
{
  "messages": [
    { "role": "user", "content": "O que é o Ranking Semanal?" },
    { "role": "assistant", "content": "É o ranking de atividades da plataforma." },
    { "role": "user", "content": "Onde vejo minha posição?" }
  ]
}
```

Limites aplicados: até 20 mensagens, 4.000 caracteres por mensagem e 24.000 caracteres no histórico. A última mensagem deve ser do usuário.

> Não envie senhas, tokens, códigos de autenticação, documentos, dados bancários ou informações de pagamento. A API os mascara antes de chamar o modelo, mas o cliente deve evitar transmiti-los.

## Melhorias Futuras
- Implementação de um sistema de feedback para aprimorar a precisão da IA.
- Logs e dashboard para monitoramento das remoções.

## Licença
Este projeto está licenciado sob a [Creative Commons BY-NC 4.0](https://creativecommons.org/licenses/by-nc/4.0/deed.pt_BR).  
Você pode copiar, modificar e redistribuir para fins **não comerciais**, desde que atribua os créditos ao autor original.
