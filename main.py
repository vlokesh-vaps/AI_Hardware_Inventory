"""
Main entry point for the Hardware Inventory Dashboard.
Starts the Flask server on the configured host and port (default 0.0.0.0:5010).
"""
from app import create_app
from config import DEBUG, HOST, PORT, APP_PREFIX

app = create_app()

if __name__ == "__main__":
    print(f"Starting Hardware Inventory Dashboard on http://127.0.0.1:{PORT} (prefix: {APP_PREFIX or '/'})")
    app.run(host=HOST, port=PORT, debug=DEBUG)
