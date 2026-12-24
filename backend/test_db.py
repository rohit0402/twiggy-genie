from sqlalchemy import text
from app.db.session import engine

with engine.connect() as connection:
    result = connection.execute(text("SELECT version()"))
    print("Neon connected successfully!")
    print(result.scalar())