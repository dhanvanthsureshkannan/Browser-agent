# config.py

import os
from dotenv import load_dotenv

load_dotenv()

# --- API Keys ---
TELEGRAM_BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN")
GROQ_API_KEY = os.getenv("GROQ_API_KEY")

# --- Target ---
TARGET_URL = os.getenv("TARGET_URL", "https://jamaru.ai")

# --- Groq Model ---
GROQ_MODEL       = "llama-3.3-70b-versatile"  # for classify, concise, decompose
GROQ_SCORE_MODEL = "llama-3.1-8b-instant"     # for scoring only (80% cheaper)

# --- Confidence Thresholds ---
CONFIDENCE_STOP   = 0.80   # BFS stops when any path hits this
CONFIDENCE_WEAK   = 0.30   # Below this = irrelevant, ignored
CONFIDENCE_MEDIUM = 0.60   # Candidate but BFS keeps going

# --- Score Pattern Thresholds ---
SINGLE_WIN_GAP    = 0.30   # One winner is this much above the rest
CLUSTER_GAP       = 0.10   # Winners within this range = ALL_EQUAL

# --- BFS Limits ---
BFS_MAX_LEVELS    = 3      # Max depth BFS will go
BFS_MAX_URLS      = 15     # Max total URLs scored in one BFS run

# --- DFS Limits ---
DFS_MAX_DEPTH     = 3      # Max recursion depth per stream
DFS_MAX_PAGES     = 5      # Max page visits per stream

# --- Browser ---
MAX_CONCURRENT_PAGES = 3   # Max parallel Playwright pages

# --- Telegram ---
TELEGRAM_MAX_CHARS = 4096  # Telegram message character limit

# --- Playwright ---
PLAYWRIGHT_TIMEOUT    = 10000   # ms — page load timeout
PLAYWRIGHT_WAIT_STATE = "networkidle"