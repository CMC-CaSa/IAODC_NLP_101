import os
from dotenv import load_dotenv

load_dotenv()

HOST = os.getenv("HOST", "0.0.0.0")
PORT = int(os.getenv("PORT", 8000))
MODEL_DIR = os.getenv("MODEL_DIR", "./model")
# Hugging Face model used when MODEL_DIR has no weights, e.g. "user/my-sentiment-model"
MODEL_NAME = os.getenv("MODEL_FALLBACK", "")
# DEMO_MODE=1: answers from a keyword list when no model is loaded, marked "simulated"
DEMO_MODE = os.getenv("DEMO_MODE", "0") == "1"
MAX_LEN = int(os.getenv("MAX_LEN", 128))
CORS_ORIGINS = os.getenv("CORS_ORIGINS", "*").split(",")
LOG_LEVEL = os.getenv("LOG_LEVEL", "INFO")