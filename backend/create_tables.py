from app.db.base import Base
from app.db.session import engine
from app.models import User, UserProfile, Restaurant, Dish

Base.metadata.create_all(bind=engine)
print("Database tables created successfully!")
print(Base.metadata.tables.keys())
