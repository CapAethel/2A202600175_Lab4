from typing import Annotated
from typing_extensions import TypedDict
from langgraph.graph import StateGraph, START, END
from langgraph.graph.message import add_messages
from langgraph.prebuilt import ToolNode, tools_condition
from langchain_openai import ChatOpenAI
from langchain_core.messages import SystemMessage, HumanMessage, AIMessage
from tools import search_flights, search_hotels, calculate_budget
from dotenv import load_dotenv
from datetime import datetime
import json
import os

load_dotenv()

# Initialize log file
LOG_FILE = "agent_log.md"
MEMORY_FILE = "agent_memory.json"

def log_to_file(message: str):
    """Ghi log vào file agent_log.md"""
    with open(LOG_FILE, "a", encoding="utf-8") as f:
        f.write(message + "\n")

def save_memory(conversation_history):
    """Lưu lịch sử cuộc trò chuyện vào file"""
    try:
        with open(MEMORY_FILE, "w", encoding="utf-8") as f:
            # Chuyển đổi messages thành format có thể serialize
            serializable_history = []
            for msg in conversation_history[-50:]:  # Giữ 50 tin nhắn gần nhất
                if isinstance(msg, HumanMessage):
                    serializable_history.append({"type": "human", "content": msg.content})
                elif isinstance(msg, AIMessage):
                    serializable_history.append({"type": "ai", "content": msg.content})
            json.dump(serializable_history, f, ensure_ascii=False, indent=2)
    except Exception as e:
        print(f"Lỗi khi lưu memory: {e}")

def load_memory():
    """Tải lịch sử cuộc trò chuyện từ file"""
    if not os.path.exists(MEMORY_FILE):
        return []
    
    try:
        with open(MEMORY_FILE, "r", encoding="utf-8") as f:
            data = json.load(f)
            conversation_history = []
            for item in data:
                if item["type"] == "human":
                    conversation_history.append(HumanMessage(content=item["content"]))
                elif item["type"] == "ai":
                    conversation_history.append(AIMessage(content=item["content"]))
            return conversation_history
    except Exception as e:
        print(f"Lỗi khi tải memory: {e}")
        return []

# 1. Đọc System Prompt

with open("system_prompt.txt", "r", encoding="utf-8") as f:
    SYSTEM_PROMPT = f.read()

# 2. Khai báo State

class AgentState(TypedDict):
    messages: Annotated[list, add_messages]

# 3. Khởi tạo LLM và Tools

tools_list = [search_flights, search_hotels, calculate_budget]
llm = ChatOpenAI(model="gpt-4o-mini")
llm_with_tools = llm.bind_tools(tools_list)

# 4. Agent Node

def agent_node(state: AgentState):
    messages = state["messages"]
    if not isinstance(messages[0], SystemMessage):
        messages = [SystemMessage(content=SYSTEM_PROMPT)] + messages
    response = llm_with_tools.invoke(messages)
    # === LOGGING ===
    if response.tool_calls:
        for tc in response.tool_calls:
            log_msg = f"🔧 Gọi tool: {tc['name']}({tc['args']})"
            print(log_msg)
            log_to_file(log_msg)
    else:
        log_msg = "✓ Trả lời trực tiếp"
        print(log_msg)
        log_to_file(log_msg)
    
    # Lưu memory sau mỗi phản hồi
    current_messages = messages + [response]
    save_memory(current_messages)
    
    return {"messages": [response]}

# 5. Xây dựng Graph

builder = StateGraph(AgentState)
builder.add_node("agent", agent_node)
tool_node = ToolNode(tools_list)
builder.add_node("tools", tool_node)

# TODO: Sinh viên khai báo edges
builder.add_edge(START, "agent")
builder.add_conditional_edges("agent", tools_condition)
builder.add_edge("tools", "agent")

graph = builder.compile()

# 6. Chat loop

if __name__ == "__main__":
    print("=" * 60)
    print("TravelBuddy — Trợ lý Du lịch Thông minh")
    print(" Gõ 'quit' để thoát")
    print("=" * 60)
    
    # Tải memory từ các phiên trước
    conversation_memory = load_memory()
    if conversation_memory:
        print(f"📚 Đã tải {len(conversation_memory)} tin nhắn từ phiên trước")
        # Hiển thị tóm tắt cuộc trò chuyện gần nhất
        recent_messages = conversation_memory[-4:]  # 4 tin nhắn gần nhất
        print("💬 Phiên trước:")
        for msg in recent_messages:
            if isinstance(msg, HumanMessage):
                print(f"  Bạn: {msg.content[:50]}..." if len(msg.content) > 50 else f"  Bạn: {msg.content}")
            elif isinstance(msg, AIMessage):
                print(f"  TravelBuddy: {msg.content[:50]}..." if len(msg.content) > 50 else f"  TravelBuddy: {msg.content}")
        print()
    
    # Clear log file at start
    with open(LOG_FILE, "w", encoding="utf-8") as f:
        f.write(f"# TravelBuddy Agent Log\n")
        f.write(f"Ngày: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n")
        f.write(f"Memory loaded: {len(conversation_memory)} messages\n")
        f.write(f"{'='*60}\n\n")
    
    while True:
        user_input = input("\nBạn: ").strip()
        if user_input.lower() in ("quit", "exit", "q"):
            log_to_file(f"\n{'='*60}\n📝 Kết thúc phiên chat\n")
            break
        
        # Thêm tin nhắn người dùng vào memory
        conversation_memory.append(HumanMessage(content=user_input))
        
        # Log user input
        log_to_file(f"\n## Câu hỏi #{datetime.now().strftime('%H:%M:%S')}")
        log_to_file(f"**Bạn:** {user_input}\n")
        
        print("\nTravelBuddy đang suy nghĩ...")
        
        # Tạo messages cho agent (bao gồm system prompt + lịch sử)
        agent_messages = [SystemMessage(content=SYSTEM_PROMPT)] + conversation_memory
        
        result = graph.invoke({"messages": agent_messages})
        final = result["messages"][-1]
        
        # Thêm phản hồi của agent vào memory
        conversation_memory.append(final)
        
        # Log agent response
        log_to_file(f"**TravelBuddy:** {final.content}\n")
        print(f"\nTravelBuddy: {final.content}")