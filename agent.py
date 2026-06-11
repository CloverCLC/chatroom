from pydantic_ai import Agent
from pydantic_ai.mcp import MCPServerStreamableHTTP
from pydantic_ai.models.openai import OpenAIChatModel
from pydantic_ai.providers.openai import OpenAIProvider
from pydantic import BaseModel,Field
import os
import asyncio
from datetime import date

class Person(BaseModel):
    name:str
    gender:str
    birthday:date
DASHSCOPE_API_KEY = os.getenv("DASHSCOPE_API_KEY")
MODEL_NAME = "qwen3.6-plus"

qweather_mcp = MCPServerStreamableHTTP('http://120.26.54.176:8000/mcp') 

provider=OpenAIProvider(api_key=DASHSCOPE_API_KEY,base_url="https://dashscope.aliyuncs.com/compatible-mode/v1")

model = OpenAIChatModel(MODEL_NAME,provider=provider)

agent1 = Agent(model=model,output_type=Person,model_settings={"extra_body":{"enable_thinking":False}})

agent2 =Agent(model=model)
@agent2.tool_plain()
def get_weather(city:str):
    return f"{city} 今天天气晴"

agent3 = Agent(model=model,toolsets=[qweather_mcp])

async def main():
    # rs = await agent1.run("请介绍一下毛泽东")
    # print(rs.output.model_dump_json())

    # rs = await agent2.run("我今天去沈阳玩是否合适,应该携带那些用具?")
    # print(rs.output)

    # rs = await agent3.run_stream("我2026年6月9号去沈阳玩是否合适,应该携带那些用具?")
    # print(rs.output)

    # history = rs.all_messages()
    # rs2 = await agent3.run("那我延迟去一天呢?",message_history=history)
    # print(rs2.output)
    async with agent3.run_stream("我2026年6月9号去沈阳玩是否合适,应该携带那些用具?") as stream:
        async for delta_text in stream.stream_text(delta=True):
            print(delta_text, end="", flush=True)
if __name__ == "__main__":
    asyncio.run(main())
