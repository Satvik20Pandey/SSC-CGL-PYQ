"""WSGI entry point for Render / Gunicorn."""

from app.app import app

if __name__ == "__main__":
    app.run()
