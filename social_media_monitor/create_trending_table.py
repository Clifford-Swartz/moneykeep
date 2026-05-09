#!/usr/bin/env python3
"""
Create the trending_topics table if it doesn't exist.
"""

from sqlalchemy import create_engine
from src.database.models import Base
import logging

# Configure logging
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

# Database setup
DATABASE_URL = "sqlite:///data/social_media_monitor.db"
engine = create_engine(DATABASE_URL)

def create_tables():
    """Create all tables that don't exist yet."""
    logger.info("Creating missing database tables...")
    
    # This will create any tables that are defined in models but don't exist in the database
    Base.metadata.create_all(engine)
    
    logger.info("Tables created successfully!")

if __name__ == "__main__":
    create_tables()