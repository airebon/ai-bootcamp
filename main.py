import asyncio
import httpx
from pydantic import BaseModel

class NetworkResponse(BaseModel):
    url: str
    origin: str
    
async def fetch_data():
    # 这就像你在 Go 里发起一个 http.Get
    async with httpx.AsyncClient() as client:
        print("开始请求...")
        response = await client.get("https://httpbin.org/get")
        # print(f"状态码: {response.status_code}")
        
        data_obj = NetworkResponse(**response.json())
        
        # 直接解析 JSON 返回字典
        print(f"你的IP是: {data_obj.origin}")
        print(f"你的url是: {data_obj.url}")

if __name__ == "__main__":
    # Python 异步程序的入口点
    asyncio.run(fetch_data())