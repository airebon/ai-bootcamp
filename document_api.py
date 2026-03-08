import os
import httpx
from fastapi import FastAPI, HTTPException, status
from pydantic import BaseModel, Field
from typing import Optional
from datetime import datetime

# ==========================================
# 1. 数据模型定义 (引入了 summary 字段)
# ==========================================
class DocumentBase(BaseModel):
    title: str = Field(..., min_length=2, max_length=100, description="文档标题")
    content: str = Field(..., min_length=10, description="文档正文内容")
    author: str = Field(default="system", description="创建者")

class DocumentCreate(DocumentBase):
    pass

class DocumentUpdate(BaseModel):
    title: Optional[str] = None
    content: Optional[str] = None
    author: Optional[str] = None

class DocumentResponse(DocumentBase):
    id: int
    created_at: datetime
    # 新增：用于存储大模型生成的摘要
    summary: Optional[str] = Field(default=None, description="AI 自动生成的摘要")

    class Config:
        from_attributes = True

# ==========================================
# 2. 核心 AI 服务端点定义
# ==========================================
app = FastAPI(title="AI 知识库与摘要 API", version="1.1.0")
fake_db: dict[int, DocumentResponse] = {}
auto_increment_id = 1

# 💡 行业经验：目前国内主流大模型 (DeepSeek, Qwen, 智谱) 均已兼容 OpenAI 的接口格式
# 这里我们采用标准的 OpenAI API 调用格式，方便随时无缝切换底层模型
LLM_API_URL = "https://api.deepseek.com/v1/chat/completions" # 以 DeepSeek 为例
# 在生产环境中，千万不要把 Key 硬编码在代码里！
LLM_API_KEY = os.getenv("LLM_API_KEY", "your_api_key_here") 

# ==========================================
# 3. 异步调用大模型的底层函数
# ==========================================
async def generate_summary(content: str) -> str:
    """
    异步调用大模型生成摘要。
    这相当于 Go 中的非阻塞网络调用，不会卡死主线程。
    """
    headers = {
        "Authorization": f"Bearer {LLM_API_KEY}",
        "Content-Type": "application/json"
    }
    
    payload = {
        "model": "deepseek-chat", # 替换为你实际使用的模型名称
        "messages": [
            {"role": "system", "content": "你是一个专业的文档摘要助手。请用一句话总结用户提供的文档核心内容。"},
            {"role": "user", "content": f"请总结以下文档：\n{content}"}
        ],
        "temperature": 0.3, # 摘要任务建议调低温度，降低幻觉风险
        "max_tokens": 100
    }
    
    # 使用异步上下文管理器
    async with httpx.AsyncClient(timeout=15.0) as client:
        try:
            # 发起异步 POST 请求
            response = await client.post(LLM_API_URL, json=payload, headers=headers)
            response.raise_for_status() # 如果 HTTP 状态码不是 200，立刻抛出异常
            
            # 解析大模型返回的嵌套 JSON 结构
            result = response.json()
            return result["choices"][0]["message"]["content"].strip()
            
        except httpx.TimeoutException:
            return "【系统提示】大模型生成摘要超时，请稍后重试。"
        except Exception as e:
            # 真实工程中这里应该接入日志系统 (如 ELK/Prometheus 打点)
            print(f"大模型调用失败: {e}")
            return "【系统提示】摘要生成失败。"

# ==========================================
# 4. 路由逻辑 (将 AI 能力注入 Create 接口)
# ==========================================
@app.post("/api/v1/documents", response_model=DocumentResponse, status_code=status.HTTP_201_CREATED)
async def create_document(doc_in: DocumentCreate):
    global auto_increment_id
    
    now = datetime.now()
    
    # 🌟 核心魔法发生在这里：等待大模型返回摘要
    # 虽然这里使用了 await，但在等待网络 IO 的这段时间，
    # FastAPI 底层的事件循环会去处理其他用户的并发请求，吞吐量极高。
    generated_summary = await generate_summary(doc_in.content)
    
    new_doc = DocumentResponse(
        id=auto_increment_id,
        created_at=now,
        summary=generated_summary,
        **doc_in.model_dump()
    )
    
    fake_db[auto_increment_id] = new_doc
    auto_increment_id += 1
    
    return new_doc

@app.get("/api/v1/documents", response_model=list[DocumentResponse])
async def get_documents():
    return list(fake_db.values())