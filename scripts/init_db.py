"""Create the tables (without demo data): python -m scripts.init_db"""
from app import models  # noqa: F401
from app.database import Base, engine

if __name__ == "__main__":
    Base.metadata.create_all(bind=engine)
    print("Tables OK:", ", ".join(sorted(Base.metadata.tables)))
