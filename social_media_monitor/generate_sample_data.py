#!/usr/bin/env python3
"""
Generate sample data for testing the trending topics feature.
"""

from datetime import datetime, timedelta
import random
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from src.database.models import Base, Platform, Post, Author, TrendingTopic
import logging

# Configure logging
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

# Database setup
DATABASE_URL = "sqlite:///data/social_media_monitor.db"
engine = create_engine(DATABASE_URL)
Session = sessionmaker(bind=engine)

# Sample post titles with microchip-related topics
SAMPLE_TITLES = [
    "PIC16F877A UART communication issues",
    "How to program ESP32 with Arduino IDE",
    "STM32 vs PIC32 for motor control",
    "MPLAB X IDE not detecting PICkit 3",
    "Best voltage regulator for 3.3V circuits",
    "I2C communication between Arduino and PIC",
    "PWM frequency calculation for PIC18F",
    "Bootloader problems with ATmega328",
    "CAN bus implementation on dsPIC33",
    "LCD display interfacing with PIC16",
    "ADC accuracy issues on PIC24",
    "SPI communication troubleshooting",
    "Crystal oscillator not working properly",
    "Power supply design for embedded systems",
    "Debugging firmware with JTAG",
    "USB CDC implementation on PIC32",
    "Timer interrupts in XC8 compiler",
    "PCB design tips for microcontrollers",
    "OLED display driver for PIC",
    "Motor driver circuit with transistors",
    "ESP32 WiFi connection dropping",
    "PIC18F4550 USB bootloader",
    "Sensor interfacing with I2C",
    "MPLAB Harmony framework issues",
    "Arduino vs PIC for beginners"
]

# Sample content
SAMPLE_CONTENT = """
I'm working on a project with {topic} and having some issues. I've tried various approaches
but can't seem to get it working properly. The main problem is with the {subtopic} configuration.
I've checked the datasheet and followed the examples, but still no luck. Any suggestions would
be greatly appreciated. I'm using {tool} for development.
"""

def generate_sample_data():
    """Generate sample posts and trending topics."""
    session = Session()
    
    try:
        # Create platforms if they don't exist
        platforms_data = [
            {"name": "Microchip Forum", "base_url": "https://forum.microchip.com", "type": "forum"},
            {"name": "AVR Freaks", "base_url": "https://www.avrfreaks.net", "type": "forum"},
            {"name": "EEVblog Forum", "base_url": "https://www.eevblog.com/forum", "type": "forum"},
            {"name": "All About Circuits", "base_url": "https://forum.allaboutcircuits.com", "type": "forum"}
        ]
        
        platforms = []
        for pdata in platforms_data:
            platform = session.query(Platform).filter_by(name=pdata["name"]).first()
            if not platform:
                platform = Platform(**pdata)
                session.add(platform)
                session.flush()
            platforms.append(platform)
        
        # Create sample authors
        authors = []
        for i in range(10):
            author = Author(
                username=f"user_{i+1}",
                platform_id=random.choice(platforms).id
            )
            session.add(author)
            authors.append(author)
        session.flush()
        
        # Generate posts with dates spread over the last 30 days
        posts_created = 0
        for days_ago in range(30):
            post_date = datetime.utcnow() - timedelta(days=days_ago)
            
            # Create 2-5 posts per day
            num_posts = random.randint(2, 5)
            for _ in range(num_posts):
                title = random.choice(SAMPLE_TITLES)
                platform = random.choice(platforms)
                author = random.choice(authors)
                
                # Extract topics from title for content
                topics = title.lower().split()
                topic = next((t for t in topics if len(t) > 3), "microcontroller")
                subtopic = random.choice(["timing", "voltage", "communication", "configuration"])
                tool = random.choice(["MPLAB X", "Arduino IDE", "XC8", "XC32", "Harmony"])
                
                post = Post(
                    platform_id=platform.id,
                    author_id=author.id,
                    title=title,
                    content=SAMPLE_CONTENT.format(topic=topic, subtopic=subtopic, tool=tool),
                    url=f"https://example.com/post/{posts_created+1}",
                    platform_post_id=f"post_{posts_created+1}",
                    posted_at=post_date + timedelta(hours=random.randint(0, 23)),
                    score=random.randint(0, 50),
                    comment_count=random.randint(0, 15),
                    sentiment_score=random.uniform(20, 80),
                    sentiment_label=random.choice(["positive", "neutral", "negative"])
                )
                session.add(post)
                posts_created += 1
        
        session.commit()
        logger.info(f"Created {posts_created} sample posts")
        
        # Now generate trending topics from the posts
        logger.info("Generating trending topics from sample data...")
        session.close()  # Close session before calling the trending generator
        
        # Import and run the trending topics generator
        from generate_trending_topics import generate_trending_topics
        trending_count = generate_trending_topics(days_back=7)
        logger.info(f"Generated {trending_count} trending topics")
        
        return posts_created, trending_count
        
    except Exception as e:
        logger.error(f"Error generating sample data: {e}")
        session.rollback()
        raise
    finally:
        if session:
            session.close()

def main():
    """Main function."""
    logger.info("Generating sample data for testing...")
    
    try:
        posts, trending = generate_sample_data()
        logger.info(f"Successfully generated {posts} posts and {trending} trending topics!")
    except Exception as e:
        logger.error(f"Failed to generate sample data: {e}")
        return 1
    
    return 0

if __name__ == "__main__":
    exit(main())