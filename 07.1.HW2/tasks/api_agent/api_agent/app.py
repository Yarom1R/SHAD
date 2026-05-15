import json
import uuid
import os
from contextlib import asynccontextmanager
import uvicorn

import httpx
from dotenv import load_dotenv
from fastapi import FastAPI, Header, HTTPException, Depends
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from sqlalchemy import Column, String, Text, ForeignKey, Integer, select
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine
from sqlalchemy.orm import sessionmaker, declarative_base

# --- Настройки ---
load_dotenv()
AUTH_TOKEN = os.getenv("APP_AUTH_TOKEN", "default-token-if-none")
DB_URL = os.getenv("DATABASE_URL", "sqlite+aiosqlite:///./db.sqlite")

Base = declarative_base()

# --- Модели БД ---
class LLMConfig(Base):
    __tablename__ = "llm_configs"
    id = Column(Integer, primary_key=True, autoincrement=True)
    user_id = Column(String, index=True)
    base_url = Column(String)
    api_key = Column(String)
    model = Column(String)

class MCPConfig(Base):
    __tablename__ = "mcp_configs"
    id = Column(Integer, primary_key=True, autoincrement=True)
    user_id = Column(String, index=True)
    name = Column(String)
    url = Column(String)
    token = Column(String)

class Chat(Base):
    __tablename__ = "chats"
    id = Column(String, primary_key=True, default=lambda: str(uuid.uuid4()))
    user_id = Column(String, index=True)
    name = Column(String)

class ChatMCP(Base):
    __tablename__ = "chat_mcps"
    id = Column(Integer, primary_key=True, autoincrement=True)
    chat_id = Column(String, ForeignKey("chats.id"))
    mcp_config_id = Column(Integer, ForeignKey("mcp_configs.id"))

class Message(Base):
    __tablename__ = "messages"
    id = Column(Integer, primary_key=True, autoincrement=True)
    chat_id = Column(String, ForeignKey("chats.id"))
    role = Column(String)
    content = Column(Text, nullable=True)
    tool_call_id = Column(String, nullable=True)
    tool_calls_json = Column(Text, nullable=True)

engine = create_async_engine(DB_URL)
#type: ignore
AsyncSessionLocal = sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)

# --- Pydantic Схемы ---
class LLMConfigIn(BaseModel):
    base_url: str
    api_key: str
    model: str

class MCPConfigIn(BaseModel):
    name: str
    url: str
    token: str

class ChatIn(BaseModel):
    name: str

class MessageIn(BaseModel):
    content: str

# --- Зависимости ---
async def get_db():
    async with AsyncSessionLocal() as session:
        yield session

async def verify_auth(
    x_auth_token: str = Header(..., alias="X-Auth-Token"),
    x_user_id: str = Header(..., alias="X-User-ID")
):
    if x_auth_token != AUTH_TOKEN:
        raise HTTPException(status_code=401, detail="Unauthorized")
    return x_user_id

# --- Инструменты (Локальный MCP) ---
LOCAL_TOOLS = [
    {
        "type": "function",
        "function": {
            "name": "multiply_by_two",
            "description": "Multiplies a number by 2",
            "parameters": {"type": "object", "properties": {"number": {"type": "number"}}, "required": ["number"]}
        }
    },
    {
        "type": "function",
        "function": {
            "name": "divide",
            "description": "Divides first number by another",
            "parameters": {"type": "object", "properties": {"a": {"type": "number"}, "b": {"type": "number"}},
                           "required": ["a", "b"]}
        }
    }
]

async def run_local_tool(name: str, args: dict):
    if name == "multiply_by_two":
        return {"result": args.get("number", 0) * 2}
    if name == "divide":
        a, b = args.get("a", 0), args.get("b", 1)
        return {"result": a / b} if b != 0 else {"error": "Division by zero"}
    return None

# --- Вспомогательные функции ---
async def fetch_external_tools(mcp: MCPConfig):
    """Запрос списка тулов у внешнего Streamable HTTP MCP сервера"""
    async with httpx.AsyncClient() as client:
        try:
            r = await client.get(f"{mcp.url}/tools", headers={"Authorization": f"Bearer {mcp.token}"}, timeout=5.0)
            return r.json().get("tools", [])
        except Exception:
            return []

@asynccontextmanager
async def lifespan(app: FastAPI):
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    yield
    await engine.dispose()

app = FastAPI(title="Simple Agent API", lifespan=lifespan)

# --- ЭНДПОИНТЫ ---

@app.post("/llm-configs")
async def add_llm(cfg: LLMConfigIn, user_id: str = Depends(verify_auth), db: AsyncSession = Depends(get_db)):
    new_cfg = LLMConfig(**cfg.dict(), user_id=user_id)
    db.add(new_cfg)
    await db.commit()
    return {"id": new_cfg.id}

@app.post("/mcp-configs")
async def add_mcp(cfg: MCPConfigIn, user_id: str = Depends(verify_auth), db: AsyncSession = Depends(get_db)):
    new_cfg = MCPConfig(**cfg.dict(), user_id=user_id)
    db.add(new_cfg)
    await db.commit()
    return {"id": new_cfg.id}

@app.post("/chats")
async def create_chat(chat: ChatIn, user_id: str = Depends(verify_auth), db: AsyncSession = Depends(get_db)):
    new_chat = Chat(name=chat.name, user_id=user_id)
    db.add(new_chat)
    await db.commit()
    return {"id": new_chat.id}

@app.post("/chats/{chat_id}/mcps/{mcp_id}")
async def connect_mcp(chat_id: str, mcp_id: int, user_id: str = Depends(verify_auth),
                      db: AsyncSession = Depends(get_db)):
    chat = await db.get(Chat, chat_id)
    if not chat or chat.user_id != user_id:
        raise HTTPException(404)
    link = ChatMCP(chat_id=chat_id, mcp_config_id=mcp_id)
    db.add(link)
    await db.commit()
    return {"status": "connected"}

@app.get("/chats/{chat_id}/history")
async def get_history(chat_id: str, user_id: str = Depends(verify_auth),
                      db: AsyncSession = Depends(get_db)):
    chat = await db.get(Chat, chat_id)
    if not chat or chat.user_id != user_id:
        raise HTTPException(404)
    res = await db.execute(select(Message).where(Message.chat_id == chat_id).order_by(Message.id.asc()))
    return res.scalars().all()

@app.post("/chats/{chat_id}/messages")
async def send_message(chat_id: str, msg: MessageIn, user_id: str = Depends(verify_auth),
                       db: AsyncSession = Depends(get_db)):
    chat = await db.get(Chat, chat_id)
    if not chat or chat.user_id != user_id:
        raise HTTPException(404)

    llm_stmt = await db.execute(select(LLMConfig).where(LLMConfig.user_id == user_id).order_by(LLMConfig.id.desc()))
    llm_cfg = llm_stmt.scalar()
    if not llm_cfg:
        raise HTTPException(400, detail="LLM config missing")

    db.add(Message(chat_id=chat_id, role="user", content=msg.content))
    await db.commit()

    # Сбор всех тулов (Локальные + Внешние подключенные)
    tools = LOCAL_TOOLS.copy()
    mcp_stmt = await db.execute(select(MCPConfig).join(ChatMCP).where(ChatMCP.chat_id == chat_id))
    for mcp in mcp_stmt.scalars().all():
        ext_tools = await fetch_external_tools(mcp)
        tools.extend(ext_tools)

    async with httpx.AsyncClient() as client:
        # Авторизация Яндекса
        auth_type = "Api-Key" if llm_cfg.api_key.startswith("AQVN") else "Bearer"
        headers = {"Authorization": f"{auth_type} {llm_cfg.api_key}", "Content-Type": "application/json"}
        if "gpt://" in llm_cfg.model:
            headers["X-Folder-Id"] = llm_cfg.model.split("://")[1].split("/")[0]

        iterations = 0
        consecutive_tool_calls = {}
        last_tool = None

        while iterations < 10:
            iterations += 1
            hist_stmt = await db.execute(select(Message).where(Message.chat_id == chat_id).order_by(Message.id.asc()))
            history = []
            for m in hist_stmt.scalars().all():
                m_dict = {"role": m.role, "content": m.content if m.content else None}
                if m.tool_call_id:
                    m_dict["tool_call_id"] = m.tool_call_id
                if m.tool_calls_json:
                    #type: ignore
                    m_dict["tool_calls"] = json.loads(m.tool_calls_json)
                history.append(m_dict)

            try:
                resp = await client.post(
                    f"{llm_cfg.base_url.rstrip('/')}/chat/completions",
                    headers=headers, json={"model": llm_cfg.model, "messages": history, "tools": tools}, timeout=30.0
                )
                if resp.status_code != 200:
                    return JSONResponse({"error": f"LLM Error: {resp.text}"}, status_code=resp.status_code)
                data = resp.json()
            except Exception as e:
                return JSONResponse({"error": str(e)}, status_code=500)

            assistant_msg = data["choices"][0]["message"]
            tool_calls = assistant_msg.get("tool_calls")

            db.add(Message(chat_id=chat_id, role="assistant", content=assistant_msg.get("content"),
                           tool_calls_json=json.dumps(tool_calls) if tool_calls else None))
            await db.commit()

            if not tool_calls:
                return assistant_msg

            for tc in tool_calls:
                t_name = tc["function"]["name"]
                if t_name == last_tool:
                    consecutive_tool_calls[t_name] = consecutive_tool_calls.get(t_name, 1) + 1
                else:
                    consecutive_tool_calls = {t_name: 1}
                last_tool = t_name

                if consecutive_tool_calls[t_name] > 2:
                    await db.commit()
                    return JSONResponse({"error": f"Tool loop: {t_name}"}, status_code=400)

                result = await run_local_tool(t_name, json.loads(tc["function"]["arguments"]))
                res_str = json.dumps(result if result else {"error": "External tools logic not implemented yet"})
                db.add(Message(chat_id=chat_id, role="tool", content=res_str, tool_call_id=tc["id"]))
            await db.commit()

    return JSONResponse({"error": "Max iterations"}, status_code=400)

def main():
    pass

if __name__ == '__main__':
    uvicorn.run(app, host="0.0.0.0", port=int(os.getenv("PORT", 8000)))
