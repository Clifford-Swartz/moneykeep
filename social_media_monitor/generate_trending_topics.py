#!/usr/bin/env python3
"""
Generate trending topics from posts data.
Analyzes post titles and content to identify frequently mentioned topics.
"""

import re
import sys
from datetime import datetime, timedelta
from collections import Counter
from sqlalchemy import create_engine, func, and_, or_
from sqlalchemy.orm import sessionmaker
from src.database.models import Base, Post, Platform, TrendingTopic, Comment
import nltk
from nltk.corpus import stopwords
from nltk.tokenize import word_tokenize
import logging

# Configure logging
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

# Download NLTK data if needed
try:
    nltk.data.find('tokenizers/punkt')
except LookupError:
    logger.info("Downloading NLTK punkt tokenizer...")
    nltk.download('punkt')

try:
    nltk.data.find('corpora/stopwords')
except LookupError:
    logger.info("Downloading NLTK stopwords...")
    nltk.download('stopwords')

# Database setup
DATABASE_URL = "sqlite:///data/social_media_monitor.db"
engine = create_engine(DATABASE_URL)
Session = sessionmaker(bind=engine)

# Common electronics/microchip-related terms to look for
TECH_KEYWORDS = [
    # Microchip products
    'pic', 'pic16', 'pic18', 'pic24', 'pic32', 'dspic', 'avr', 'atmega', 'attiny',
    'samd', 'same', 'samv', 'mplab', 'xc8', 'xc16', 'xc32', 'harmony',
    
    # General electronics
    'arduino', 'esp32', 'esp8266', 'stm32', 'raspberry', 'pi', 'fpga', 'cpld',
    'adc', 'dac', 'pwm', 'uart', 'spi', 'i2c', 'can', 'usb', 'ethernet',
    
    # Common issues/topics
    'bootloader', 'firmware', 'debug', 'programmer', 'pickit', 'icd', 'jtag',
    'voltage', 'current', 'power', 'supply', 'regulator', 'oscillator', 'crystal',
    'sensor', 'motor', 'display', 'lcd', 'oled', 'led', 'relay', 'transistor',
    
    # Software/tools
    'compiler', 'ide', 'library', 'driver', 'code', 'example', 'tutorial',
    'schematic', 'pcb', 'circuit', 'design', 'simulation', 'proteus', 'kicad'
]

def extract_topics(text, min_length=3):
    """Extract potential topics from text."""
    if not text:
        return []
    
    # Convert to lowercase
    text = text.lower()
    
    # Remove URLs
    text = re.sub(r'http[s]?://(?:[a-zA-Z]|[0-9]|[$-_@.&+]|[!*\\(\\),]|(?:%[0-9a-fA-F][0-9a-fA-F]))+', '', text)
    
    # Tokenize
    tokens = word_tokenize(text)
    
    # Get English stopwords
    stop_words = set(stopwords.words('english'))
    
    # Filter tokens
    topics = []
    for token in tokens:
        # Skip if too short
        if len(token) < min_length:
            continue
        # Skip if stopword
        if token in stop_words:
            continue
        # Skip if not alphanumeric
        if not re.match(r'^[a-z0-9]+$', token):
            continue
        topics.append(token)
    
    # Also extract known tech keywords
    text_lower = ' ' + text + ' '
    for keyword in TECH_KEYWORDS:
        if f' {keyword} ' in text_lower or f' {keyword}s ' in text_lower:
            topics.append(keyword)
    
    return topics

def calculate_engagement_score(posts):
    """Calculate engagement score based on post metrics."""
    total_score = 0
    total_comments = 0
    
    for post in posts:
        # Weight recent posts higher
        age_days = (datetime.utcnow() - post.posted_at).days if post.posted_at else 30
        recency_weight = max(0.1, 1.0 - (age_days / 30))
        
        # Calculate post engagement
        post_engagement = (post.score or 0) + (post.comment_count or 0) * 2
        total_score += post_engagement * recency_weight
        total_comments += post.comment_count or 0
    
    return total_score

def generate_trending_topics(days_back=7, min_mentions=2):
    """Generate trending topics from recent posts."""
    session = Session()
    
    try:
        # Calculate time window
        end_time = datetime.utcnow()
        start_time = end_time - timedelta(days=days_back)
        
        logger.info(f"Analyzing posts from {start_time} to {end_time}")
        
        # Clear old trending topics for this period
        session.query(TrendingTopic).filter(
            TrendingTopic.period_start >= start_time
        ).delete()
        
        # Get platforms
        platforms = session.query(Platform).all()
        
        # Track topics across all platforms
        all_topics_counter = Counter()
        all_topics_posts = {}  # topic -> list of posts
        
        for platform in platforms:
            logger.info(f"Processing platform: {platform.name}")
            
            # Get recent posts for this platform
            posts = session.query(Post).filter(
                and_(
                    Post.platform_id == platform.id,
                    Post.posted_at >= start_time,
                    Post.posted_at <= end_time
                )
            ).all()
            
            logger.info(f"  Found {len(posts)} posts")
            
            # Extract topics from posts
            platform_topics = Counter()
            platform_topics_posts = {}  # topic -> list of posts
            
            for post in posts:
                # Extract topics from title and content
                topics = extract_topics(post.title)
                if post.content:
                    topics.extend(extract_topics(post.content[:500]))  # Limit content length
                
                # Count each unique topic once per post
                unique_topics = set(topics)
                for topic in unique_topics:
                    platform_topics[topic] += 1
                    all_topics_counter[topic] += 1
                    
                    # Track which posts mention this topic
                    if topic not in platform_topics_posts:
                        platform_topics_posts[topic] = []
                    platform_topics_posts[topic].append(post)
                    
                    if topic not in all_topics_posts:
                        all_topics_posts[topic] = []
                    all_topics_posts[topic].append(post)
            
            # Save top trending topics for this platform
            for topic, count in platform_topics.most_common(20):
                if count < min_mentions:
                    continue
                
                # Get posts mentioning this topic
                topic_posts = platform_topics_posts[topic]
                
                # Calculate average sentiment
                sentiments = [p.sentiment_score for p in topic_posts if p.sentiment_score is not None]
                avg_sentiment = sum(sentiments) / len(sentiments) if sentiments else None
                
                # Calculate engagement score
                engagement = calculate_engagement_score(topic_posts)
                
                # Create trending topic entry
                trending = TrendingTopic(
                    topic=topic,
                    platform_id=platform.id,
                    mention_count=count,
                    engagement_score=engagement,
                    sentiment_avg=avg_sentiment,
                    period_start=start_time,
                    period_end=end_time
                )
                session.add(trending)
                
                logger.info(f"    Topic '{topic}': {count} mentions, engagement={engagement:.1f}")
        
        # Also save top global trending topics (across all platforms)
        logger.info("\nTop global trending topics:")
        for topic, count in all_topics_counter.most_common(10):
            if count < min_mentions * 2:  # Higher threshold for global
                continue
            
            # Get posts mentioning this topic
            topic_posts = all_topics_posts[topic]
            
            # Calculate average sentiment
            sentiments = [p.sentiment_score for p in topic_posts if p.sentiment_score is not None]
            avg_sentiment = sum(sentiments) / len(sentiments) if sentiments else None
            
            # Calculate engagement score
            engagement = calculate_engagement_score(topic_posts)
            
            # Create global trending topic entry (no platform_id)
            trending = TrendingTopic(
                topic=topic,
                platform_id=None,  # Global topic
                mention_count=count,
                engagement_score=engagement,
                sentiment_avg=avg_sentiment,
                period_start=start_time,
                period_end=end_time
            )
            session.add(trending)
            
            logger.info(f"  '{topic}': {count} mentions, engagement={engagement:.1f}")
        
        # Commit changes
        session.commit()
        logger.info(f"\nSuccessfully generated trending topics!")
        
        # Return count of trending topics
        trending_count = session.query(TrendingTopic).filter(
            TrendingTopic.period_start >= start_time
        ).count()
        
        return trending_count
        
    except Exception as e:
        logger.error(f"Error generating trending topics: {e}")
        session.rollback()
        raise
    finally:
        session.close()

def main():
    """Main function."""
    # Parse command line arguments
    days = 7
    if len(sys.argv) > 1:
        try:
            days = int(sys.argv[1])
        except ValueError:
            logger.error("Invalid days argument. Using default (7 days).")
    
    logger.info(f"Generating trending topics for the last {days} days...")
    
    try:
        count = generate_trending_topics(days_back=days)
        logger.info(f"Generated {count} trending topics.")
    except Exception as e:
        logger.error(f"Failed to generate trending topics: {e}")
        sys.exit(1)

if __name__ == "__main__":
    main()