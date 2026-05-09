#!/usr/bin/env python3
"""
Example usage of the ContentProcessor class.

This script demonstrates how to:
1. Process raw scraped data from the database
2. Clean and normalize text
3. Extract keywords and entities
4. Calculate engagement metrics
5. Prepare data for LLM analysis
"""

import sys
import json
from pathlib import Path
from datetime import datetime, timedelta

# Add parent directory to path for imports
sys.path.append(str(Path(__file__).parent.parent))

from src.analyzers.content_processor import ContentProcessor
from src.database.database import get_session
from src.database.models import Post, Platform
from src.utils.logger import get_logger

logger = get_logger(__name__)

def demonstrate_text_cleaning():
    """Demonstrate text cleaning capabilities."""
    logger.info("\n=== Text Cleaning Demonstration ===")
    
    processor = ContentProcessor()
    
    # Sample electronics forum text with various formatting issues
    sample_texts = [
        "Check out my ESP32 project at https://github.com/example/project! Using I2C to connect BME280 sensor.",
        "HELP!!! My Arduino won't work... I connected 5V to GND and now it's [deleted]",
        "/u/electronics_guru helped me fix my MOSFET driver circuit. See /r/AskElectronics for more.",
        "```cpp\nvoid setup() {\n  pinMode(13, OUTPUT);\n}\n```\nThis code controls an LED on pin 13.",
        "Using a 10kΩ pull-up resistor with 100nF decoupling capacitor at 3.3V VCC"
    ]
    
    for text in sample_texts:
        cleaned = processor.clean_text(text, preserve_technical=True)
        logger.info(f"Original: {text[:100]}...")
        logger.info(f"Cleaned:  {cleaned[:100]}...")
        logger.info("-" * 50)

def demonstrate_keyword_extraction():
    """Demonstrate keyword extraction."""
    logger.info("\n=== Keyword Extraction Demonstration ===")
    
    processor = ContentProcessor()
    
    # Sample technical discussion
    sample_text = """
    I'm building a battery management system using an STM32F4 microcontroller.
    The BMS monitors individual cell voltages through an ADC with multiplexing.
    I'm using I2C communication to read from a BQ76940 battery monitor IC.
    The system includes overcurrent protection using MOSFETs and current sensing
    with a shunt resistor. Power regulation is handled by a buck-boost converter
    to maintain stable 3.3V and 5V rails. The firmware implements cell balancing
    algorithms and communicates data over UART to a Raspberry Pi for logging.
    """
    
    keywords = processor.extract_keywords(sample_text, max_keywords=15)
    
    logger.info("Extracted keywords (with scores):")
    for keyword, score in keywords:
        logger.info(f"  {keyword}: {score:.4f}")

def demonstrate_entity_extraction():
    """Demonstrate entity extraction."""
    logger.info("\n=== Entity Extraction Demonstration ===")
    
    processor = ContentProcessor()
    
    sample_text = """
    I'm using an LM7805 voltage regulator with 100µF input capacitor and 10µF output cap.
    The circuit draws about 150mA at 12V input. I added a 1N4007 diode for reverse protection.
    My STM32F103C8T6 runs at 72MHz with a 8MHz crystal. The ADC samples at 1kHz.
    Connected sensors include BME280 for temperature and MPU6050 for motion detection.
    """
    
    entities = processor.extract_entities(sample_text)
    
    logger.info("Extracted entities:")
    for entity_type, values in entities.items():
        logger.info(f"  {entity_type}: {values}")

def demonstrate_engagement_metrics():
    """Demonstrate engagement metrics calculation."""
    logger.info("\n=== Engagement Metrics Demonstration ===")
    
    processor = ContentProcessor()
    
    with get_session() as session:
        # Get a sample post from Reddit
        reddit_platform = session.query(Platform).filter_by(name='Reddit').first()
        
        if reddit_platform:
            # Get top posts
            posts = session.query(Post)\
                .filter(Post.platform_id == reddit_platform.id)\
                .order_by(Post.score.desc())\
                .limit(5)\
                .all()
            
            for post in posts:
                metrics = processor.calculate_engagement_metrics(post)
                
                logger.info(f"\nPost: {post.title[:60]}...")
                logger.info(f"  Score: {metrics['score']}")
                logger.info(f"  Comments: {metrics['comment_count']}")
                logger.info(f"  Engagement Rate: {metrics['engagement_rate']:.4f}")
                logger.info(f"  Score/Comment: {metrics['score_per_comment']:.2f}")
                logger.info(f"  Engagement Score: {metrics['engagement_score']:.3f}")
        else:
            logger.warning("No Reddit posts found. Run the Reddit scraper first.")

def demonstrate_llm_preparation():
    """Demonstrate LLM data preparation."""
    logger.info("\n=== LLM Data Preparation Demonstration ===")
    
    processor = ContentProcessor()
    
    with get_session() as session:
        # Get a post with comments
        post = session.query(Post)\
            .filter(Post.comment_count > 0)\
            .first()
        
        if post:
            llm_data = processor.prepare_for_llm(
                post,
                include_comments=True,
                max_tokens=2000
            )
            
            logger.info(f"Prepared data for post: {post.title[:60]}...")
            logger.info(f"Structure:")
            logger.info(f"  - Post ID: {llm_data['post_id']}")
            logger.info(f"  - Platform: {llm_data['platform']}")
            logger.info(f"  - Keywords: {llm_data['extracted']['keywords'][:5]}")
            logger.info(f"  - Technical Terms: {llm_data['extracted']['technical_terms'][:5]}")
            logger.info(f"  - Comments Included: {len(llm_data.get('comments', []))}")
            logger.info(f"  - Engagement Score: {llm_data['metrics']['engagement_score']:.3f}")
            
            # Save sample to file
            output_file = Path("examples/sample_llm_data.json")
            output_file.parent.mkdir(exist_ok=True)
            
            with open(output_file, 'w', encoding='utf-8') as f:
                json.dump(llm_data, f, indent=2, ensure_ascii=False, default=str)
            
            logger.info(f"\nFull LLM data saved to: {output_file}")
        else:
            logger.warning("No posts with comments found. Run the Reddit scraper first.")

def demonstrate_batch_processing():
    """Demonstrate batch processing."""
    logger.info("\n=== Batch Processing Demonstration ===")
    
    processor = ContentProcessor()
    
    # Process recent posts
    results = processor.process_batch(
        platform_name='Reddit',
        limit=20,
        days_back=7
    )
    
    logger.info(f"Batch processing results:")
    logger.info(f"  - Posts Processed: {results['processed']}")
    logger.info(f"  - Failed: {results['failed']}")
    
    if results['topics']:
        logger.info(f"\nTrending Topics:")
        for topic in results['topics'][:5]:
            logger.info(f"  - {topic['main_keyword']}")
            logger.info(f"    Related: {', '.join(topic['related_keywords'][:3])}")
            logger.info(f"    Appears in {topic['post_count']} posts")
    
    if results['avg_metrics']:
        logger.info(f"\nAverage Metrics:")
        logger.info(f"  - Avg Score: {results['avg_metrics'].get('score', 0):.1f}")
        logger.info(f"  - Avg Comments: {results['avg_metrics'].get('comment_count', 0):.1f}")
        logger.info(f"  - Avg Engagement: {results['avg_metrics'].get('engagement_score', 0):.3f}")

def demonstrate_sentiment_analysis():
    """Demonstrate sentiment analysis."""
    logger.info("\n=== Sentiment Analysis Demonstration ===")
    
    processor = ContentProcessor()
    
    sample_texts = [
        "This circuit works perfectly! Thanks for the help, solved my problem.",
        "My Arduino keeps crashing and I've tried everything. So frustrated!",
        "The ESP32 has a dual-core processor running at 240MHz with WiFi and Bluetooth.",
        "Warning: This component gets extremely hot and may damage your board.",
        "Interesting approach, but I think using a MOSFET would be more efficient."
    ]
    
    for text in sample_texts:
        sentiment = processor.analyze_sentiment(text)
        logger.info(f"\nText: {text[:60]}...")
        logger.info(f"  Polarity: {sentiment['polarity']:.3f} ({sentiment['label']})")
        logger.info(f"  Subjectivity: {sentiment['subjectivity']:.3f}")

def demonstrate_export():
    """Demonstrate data export for training."""
    logger.info("\n=== Data Export Demonstration ===")
    
    processor = ContentProcessor()
    
    # Export to JSON
    json_file = Path("examples/training_data.json")
    json_file.parent.mkdir(exist_ok=True)
    
    processor.export_for_training(
        output_file=str(json_file),
        platform_name='Reddit',
        days_back=30
    )
    
    logger.info(f"Training data exported to: {json_file}")
    
    # Export to CSV
    csv_file = Path("examples/training_data.csv")
    
    processor.export_for_training(
        output_file=str(csv_file),
        platform_name='Reddit',
        days_back=30
    )
    
    logger.info(f"Training data exported to: {csv_file}")

def main():
    """Run all demonstrations."""
    
    demonstrations = [
        ("Text Cleaning", demonstrate_text_cleaning),
        ("Keyword Extraction", demonstrate_keyword_extraction),
        ("Entity Extraction", demonstrate_entity_extraction),
        ("Sentiment Analysis", demonstrate_sentiment_analysis),
        ("Engagement Metrics", demonstrate_engagement_metrics),
        ("LLM Preparation", demonstrate_llm_preparation),
        ("Batch Processing", demonstrate_batch_processing),
        ("Data Export", demonstrate_export)
    ]
    
    for name, demo_func in demonstrations:
        try:
            demo_func()
        except Exception as e:
            logger.error(f"Failed to run {name}: {str(e)}")
    
    logger.info("\n=== All demonstrations completed! ===")

if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        logger.info("\nScript interrupted by user")
    except Exception as e:
        logger.error(f"Script failed: {str(e)}")
        sys.exit(1)