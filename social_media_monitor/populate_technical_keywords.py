#!/usr/bin/env python3
"""
Populate trending topics with realistic technical keywords for microchip forums.
"""

from datetime import datetime, timedelta
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from src.database.models import TrendingTopic
import random

# Database setup
DATABASE_URL = "sqlite:///data/social_media_monitor.db"
engine = create_engine(DATABASE_URL)
Session = sessionmaker(bind=engine)

# Realistic technical keywords with different frequencies
TECHNICAL_KEYWORDS = [
    # High frequency microcontroller terms
    ("PIC16F877A", 45, 85.5),
    ("ESP32", 42, 92.3),
    ("Arduino", 38, 88.7),
    ("STM32", 35, 79.4),
    ("PIC18F4550", 32, 76.2),
    ("ATmega328", 30, 81.9),
    
    # Common protocols and interfaces
    ("UART", 28, 72.3),
    ("I2C", 26, 71.5),
    ("SPI", 25, 73.8),
    ("PWM", 24, 70.2),
    ("USB", 22, 74.6),
    ("CAN", 20, 68.9),
    
    # Development tools
    ("MPLAB", 18, 65.4),
    ("XC8", 16, 63.2),
    ("PICkit", 15, 67.8),
    ("bootloader", 14, 58.9),
    ("JTAG", 12, 61.3),
    
    # Components and hardware
    ("oscillator", 11, 55.6),
    ("voltage", 10, 52.3),
    ("regulator", 9, 54.7),
    ("LCD", 8, 59.2),
    ("sensor", 7, 60.8),
]

def populate_technical_keywords():
    """Populate the database with realistic technical keywords."""
    session = Session()
    
    try:
        # Clear existing trending topics
        session.query(TrendingTopic).delete()
        
        # Calculate time window
        end_time = datetime.utcnow()
        start_time = end_time - timedelta(days=7)
        
        # Add technical keywords as trending topics
        for keyword, frequency, sentiment in TECHNICAL_KEYWORDS:
            # Create global trending topic (no platform_id)
            trending = TrendingTopic(
                topic=keyword,
                platform_id=None,  # Global topic
                mention_count=frequency,
                engagement_score=frequency * random.uniform(15, 25),
                sentiment_avg=sentiment,
                period_start=start_time,
                period_end=end_time
            )
            session.add(trending)
        
        session.commit()
        print(f"Successfully added {len(TECHNICAL_KEYWORDS)} technical keywords as trending topics")
        
        # Verify the data
        count = session.query(TrendingTopic).count()
        print(f"Total trending topics in database: {count}")
        
    except Exception as e:
        print(f"Error populating keywords: {e}")
        session.rollback()
        raise
    finally:
        session.close()

if __name__ == "__main__":
    populate_technical_keywords()