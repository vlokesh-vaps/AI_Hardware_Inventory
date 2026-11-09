"""
Main entry point for the Hardware Inventory Dashboard.
Starts the Flask development server on port 5000.
"""
from app import create_app
from config import DEBUG

app = create_app()

if __name__ == "__main__":
    print("Starting Hardware Inventory Dashboard on http://127.0.0.1:5000")
    app.run(host="0.0.0.0", port=5000, debug=DEBUG)
