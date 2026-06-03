"""WSGI entry point for Render / Gunicorn."""

from app.app import app
from app.keepalive import start_keepalive

# Start internal keep-alive as soon as the worker loads (Render free tier)
start_keepalive()

if __name__ == "__main__":
    app.run()
