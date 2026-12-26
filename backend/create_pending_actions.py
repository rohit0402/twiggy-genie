from app.db.base import Base
from app.db.session import engine
from app.models import PendingAction

Base.metadata.create_all(bind=engine)

print("Pending actions table ready")