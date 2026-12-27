import os


def database_url() -> str:
    host = os.environ.get("DB_HOST", "localhost")
    user = os.environ.get("DB_USER", "app")
    password = os.environ["DB_PASSWORD"]
    return f"postgresql://{user}:{password}@{host}/app"
