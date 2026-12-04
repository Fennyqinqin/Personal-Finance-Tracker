import os

from app import create_app
from config import describe_db

app = create_app()

if __name__ == "__main__":
    host = os.getenv("HOST", "127.0.0.1")
    port = int(os.getenv("PORT", "5000"))
    print(f"\nDatabase : {describe_db()}")
    print(f"API      : http://{host}:{port}/api/health\n")
    # debug=True reloads the server when you edit a file. Turn it off for real use.
    app.run(host=host, port=port, debug=os.getenv("FLASK_DEBUG", "1") == "1")
