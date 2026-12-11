import os
from dotenv import load_dotenv
from groq import Groq

load_dotenv()
client = Groq(api_key=os.getenv("GROQ_API_KEY"))
DEFAULT_MODEL = "openai/gpt-oss-120b"  # Supports tool calling & JSON mode

def chat_completion(messages: list, tools: list = None, json_mode: bool = False):
    kwargs = {"model": DEFAULT_MODEL, "messages": messages}
    if tools:
        kwargs["tools"] = tools
    if json_mode:
        kwargs["response_format"] = {"type": "json_object"}
    response = client.chat.completions.create(**kwargs)
    return response.choices[0].message

def ask_llm(prompt: str) -> str:
    msg = chat_completion([{"role": "user", "content": prompt}])
    return msg.content or ""