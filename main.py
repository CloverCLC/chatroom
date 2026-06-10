from fastapi import FastAPI,WebSocket
import uuid
from datetime import datetime,timezone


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
        print(data)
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
            print("未登录断开连接")

        user_data = self.active_connections.pop(websocket, None)
        user_list = manager.get_all_users()
        await manager.broadcast({
            "type": "users",
            "users": user_list,
            "time": get_time_now()
        })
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

@app.websocket("/ws")
async def websocket_endpoint(websocket:WebSocket):
    await manager.connect(websocket)
    user_id = generate_uuid_hex()
    print(manager.print_status())
    

    try:
        while True:
            data = await websocket.receive_json()
            msg_type = data.get("type")

            print(data)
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
                    print(user_list)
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
                    pass


            elif msg_type == "leave":
                await manager.disconnect(websocket)


    except:
        await manager.disconnect(websocket)
        print(manager.print_status())
