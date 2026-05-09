#!/usr/bin/env python3
"""
Fix dashboard categorization for Microchip Forum posts.
Ensures posts from Microchip's own forums are properly categorized.
"""

from sqlalchemy import create_engine, and_
from sqlalchemy.orm import sessionmaker
from src.database.models import Post, Platform
import logging

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

DATABASE_URL = "sqlite:///data/social_media_monitor.db"
engine = create_engine(DATABASE_URL)
Session = sessionmaker(bind=engine)

def fix_microchip_categorization():
    """Update dashboard_category for Microchip Forum posts."""
    session = Session()

    try:
        # Get Microchip Forum platform ID
        microchip_platform = session.query(Platform).filter_by(name="Microchip Forum").first()
        if not microchip_platform:
            logger.error("Microchip Forum platform not found!")
            return

        # Get AVR Freaks platform ID (also Microchip-owned)
        avr_platform = session.query(Platform).filter_by(name="AVR Freaks").first()

        # Update posts from Microchip Forum to have 'microchip' category
        microchip_posts = session.query(Post).filter(
            Post.platform_id == microchip_platform.id,
            Post.dashboard_category.in_([None, 'none', ''])
        ).all()

        updated_count = 0
        for post in microchip_posts:
            post.dashboard_category = 'microchip'
            updated_count += 1

        logger.info(f"Updated {updated_count} Microchip Forum posts to 'microchip' category")

        # Also update AVR Freaks posts (Microchip acquired Atmel)
        if avr_platform:
            avr_posts = session.query(Post).filter(
                Post.platform_id == avr_platform.id,
                Post.dashboard_category.in_([None, 'none', ''])
            ).all()

            avr_updated = 0
            for post in avr_posts:
                post.dashboard_category = 'microchip'
                avr_updated += 1

            logger.info(f"Updated {avr_updated} AVR Freaks posts to 'microchip' category")

        # Update Arduino posts that mention Microchip products
        arduino_platform = session.query(Platform).filter_by(name="Arduino Forum").first()
        if arduino_platform:
            # Keywords that indicate Microchip relevance
            microchip_keywords = ['PIC', 'AVR', 'MPLAB', 'Atmel', 'ATmega', 'ATtiny', 'SAMD', 'PICkit']

            arduino_posts = session.query(Post).filter(
                Post.platform_id == arduino_platform.id
            ).all()

            arduino_updated = 0
            for post in arduino_posts:
                title_lower = (post.title or '').lower()
                content_lower = (post.content or '').lower()

                # Check for Microchip keywords
                for keyword in microchip_keywords:
                    if keyword.lower() in title_lower or keyword.lower() in content_lower:
                        if post.dashboard_category in [None, 'none', '']:
                            post.dashboard_category = 'microchip'
                            arduino_updated += 1
                            break

            logger.info(f"Updated {arduino_updated} Arduino Forum posts mentioning Microchip products")

        session.commit()

        # Print summary
        total_microchip = session.query(Post).filter_by(dashboard_category='microchip').count()
        total_competitor = session.query(Post).filter_by(dashboard_category='competitor').count()
        total_both = session.query(Post).filter_by(dashboard_category='both').count()
        total_none = session.query(Post).filter(
            Post.dashboard_category.in_([None, 'none', ''])
        ).count()

        logger.info("\nDashboard Category Summary:")
        logger.info(f"  Microchip: {total_microchip} posts")
        logger.info(f"  Competitor: {total_competitor} posts")
        logger.info(f"  Both: {total_both} posts")
        logger.info(f"  Uncategorized: {total_none} posts")

    except Exception as e:
        logger.error(f"Error updating categorization: {e}")
        session.rollback()
    finally:
        session.close()

if __name__ == "__main__":
    fix_microchip_categorization()