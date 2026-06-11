from fastapi import FastAPI,WebSocket
import uuid
from datetime import datetime,timezone

from pydantic_ai import Agent
from pydantic_ai.mcp import MCPServerStreamableHTTP
from pydantic_ai.models.openai import OpenAIChatModel
from pydantic_ai.providers.openai import OpenAIProvider
from pydantic import BaseModel

import logging

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)-8s | %(message)s",
    datefmt="%H:%M:%S"
)
logger = logging.getLogger(__name__)

app = FastAPI()


def get_time_now()->str:
    time_str = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    return time_str

def generate_uuid_hex():
    return uuid.uuid4().hex

class ConnectionManager:
    def __init__(self):
        # 核心存储 用户信息
        self.active_connections: dict[WebSocket, dict] = {}

    async def connect(self, websocket: WebSocket):
        """建立连接，但此时还没有用户信息"""
        await websocket.accept()
        self.active_connections[websocket] = None # 临时占位

    async def disconnect(self, websocket: WebSocket):
        """移除连接"""
        data = self.active_connections.get(websocket)
        logger.info(f"离开用户信息:{data}")
        if data:
            user_id = data["user_id"]
            username = data["username"]
            await self.broadcast({
                "type": "system",
                "event": "user.leave",
                "content": f"{username}离开了聊天室",
                "user": {
                    "id": user_id,
                    "username": username
                },
                "time": get_time_now()
            })
        else:
            logger.info("未登录断开连接")

        user_data = self.active_connections.pop(websocket, None)
        user_list = manager.get_all_users()
        await manager.broadcast({
            "type": "users",
            "users": user_list,
            "time": get_time_now()
        })
        logger.info(f"WebSocket连接更新,当前连接数: {manager.print_status()}")
        return user_data

    def get_user_by_id(self, user_id: str):
        """根据 ID 查找用户连接"""
        for websocket, user in self.active_connections.items():
            if user and user["user_id"] == user_id:
                return websocket, user
        return None, None

    def get_all_users(self):
        """获取所有在线用户列表"""
        return [{"id": user["user_id"], "username": user["username"]} for user in self.active_connections.values() if user]

    async def broadcast(self, message: dict):
        """广播给所有人"""
        for connection in self.active_connections.keys():
            try:
                await connection.send_json(message)
            except Exception:
                pass

    async def send_to_user(self, target_websocket: WebSocket, message: dict):
        """发送给指定用户"""
        try:
            await target_websocket.send_json(message)
        except Exception:
            pass

    def print_status(self):
        """获取占位人数"""
        total_connections = len(self.active_connections)
        return total_connections
    
    def is_username_taken(self, username: str) -> bool:
        """检查重名"""
        return any([user and user.get("username") == username for user in self.active_connections.values()])
    
manager = ConnectionManager()
class Model(BaseModel):
    provider:str
    model:list[str]

MODELS = [
    Model(provider="qwen",model=["qwen3.6-plus","qwen3.6-flash","qwen3.7-plus"]),
    Model(provider="deepseek",model=["deepseek-v4-flash","deepseek-v4-pro"]),
    Model(provider="glm",model=["glm-5.1"])
]

@app.get("/models")
async def get_models():
    return {"models": MODELS}

@app.websocket("/ws")
async def websocket_endpoint(websocket:WebSocket):
    await manager.connect(websocket)
    user_id = generate_uuid_hex()
    logger.info(f"WebSocket连接建立,当前连接数: {len(manager.active_connections)}")
    

    try:
        while True:
            data = await websocket.receive_json()
            msg_type = data.get("type")

            logger.info(f"用户消息:{data}")
            # await websocket.send_json(data)
            if msg_type == "join":
                username = data["username"]
                if manager.is_username_taken(username):
                    await websocket.send_json({
                        "type": "error",
                        "code": "USER_IS_TAKEN",
                        "message": "昵称已被占用",
                        "time": get_time_now()
                    })
                else:
                    await websocket.send_json({
                        "type":"join.ok",
                        "user_id":user_id,
                        "username":username,
                        "time":get_time_now()
                    })
                    await manager.broadcast({
                        "type": "system",
                        "event": "user.joined",
                        "content": f"{username}进入了聊天室",
                        "user": {
                            "id": user_id,
                            "username": username
                        },
                        "time": get_time_now()
                    })
                    user_data = {
                        "user_id":user_id,
                        "username":username
                    }
                    manager.active_connections[websocket] = user_data
                    user_list = manager.get_all_users()
                    logger.info(f"用户列表:{user_list}")
                    await manager.broadcast({
                        "type": "users",
                        "users": user_list,
                        "time": get_time_now()
                    })
                    
            elif msg_type == "chat":
                sender_data = manager.active_connections.get(websocket)
                if not sender_data:
                    await websocket.send_json({
                        "type": "error",
                        "code": "NOT_JOINED",
                        "message": "请先加入聊天室",
                        "time": get_time_now()
                    })
                    continue 

                target = data.get("target")
                content = data.get("content")
                
                sender_info = {
                    "id": sender_data["user_id"],
                    "username": sender_data["username"]
                }

                if target == "broadcast":
                    await manager.broadcast({
                        "type": "message",
                        "target": "broadcast",
                        "from": sender_info,
                        "content": content,
                        "time": get_time_now()
                    })
                elif target == "user":
                    to_user_id = data.get("to")

                    target_ws, target_data = manager.get_user_by_id(to_user_id)
                    if target_ws and target_data:
                        receiver_info = {
                            "id": target_data["user_id"],
                            "username": target_data["username"]
                        }
                        private_msg = {
                            "type": "message",
                            "target": "user",
                            "from": sender_info,
                            "to": receiver_info,
                            "content": content,
                            "time": get_time_now()
                        }
                        await manager.send_to_user(target_ws, private_msg)
                        await manager.send_to_user(websocket, private_msg)
                elif target == "llm":
                    MODEL_NAME = data.get("model", "qwen3.6-plus")
                    content = data.get("content")
                    DASHSCOPE_API_KEY = data.get("api_key")
                    qweather_mcp = MCPServerStreamableHTTP('http://120.26.54.176:8000/mcp') 
                    provider=OpenAIProvider(api_key=DASHSCOPE_API_KEY,base_url="https://dashscope.aliyuncs.com/compatible-mode/v1")
                    model = OpenAIChatModel(MODEL_NAME,provider=provider)
                    try:
                        
                        agent = Agent(model=model, output_type=str, toolsets=[qweather_mcp])
                        
                        async with agent.run_stream(content) as stream:
                            async for delta_text in stream.stream_text(delta=True):
                                if delta_text:
                                    await manager.send_to_user(websocket, {
                                        "type": "llm.delta",
                                        "model": MODEL_NAME,
                                        "content": delta_text,
                                        "done": False
                                    })

                        await manager.send_to_user(websocket, {
                            "type": "llm.done",
                            "model": MODEL_NAME,
                            "done": True
                        })

                    except Exception as e:
                        await manager.send_to_user(websocket, {
                            "type": "error",
                            "code": "LLM_ERROR",
                            "message": f"大模型调用失败: {str(e)}",
                            "time": get_time_now()
                        })


            elif msg_type == "leave":
                await manager.disconnect(websocket)


    except:
        await manager.disconnect(websocket)
        
