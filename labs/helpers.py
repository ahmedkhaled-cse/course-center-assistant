# labs/helpers.py
"""What every lab needs: where the API is, a fresh key."""
import uuid

API = "http://127.0.0.1:8000"


def new_key() -> str:
    return str(uuid.uuid4())
