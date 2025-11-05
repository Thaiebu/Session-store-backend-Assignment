# FastAPI GenAI Chat App Backend (single-file)

How it works
- In-memory store (dict) tracks chat sessions and their messages
- Thread-safe with a lock for concurrent requests

Run:
    pip install fastapi uvicorn
    uvicorn main:app --reload --port 8000

Example requests:
# Create a session
curl -s -X POST http://127.0.0.1:8000/sessions | jq

# Add a message
curl -s -X POST http://127.0.0.1:8000/sessions/<SESSION_ID>/messages \
  -H "Content-Type: application/json" \
  -d '{"role": "user", "content": "Hello!"}' | jq

# Get messages
curl -s http://127.0.0.1:8000/sessions/<SESSION_ID>/messages | jq

This file contains a minimal, well-documented implementation suitable for a test assignment.
