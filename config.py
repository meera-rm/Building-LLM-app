# config.py
import os

BASE_URL = os.environ.get("LLM_BASE_URL", "http://localhost:11434/v1")
API_KEY  = os.environ.get("LLM_API_KEY", "ollama")
MODEL    = os.environ.get("LLM_MODEL", "qwen2.5:1.5b-instruct-q4_K_M")