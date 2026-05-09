#!/usr/bin/env python3
"""
Categorize existing posts by competitor based on content analysis.
Updates the competitors_mentioned and dashboard_category fields.
"""

import sys
import os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from src.database.database import get_database
from src.database.models import Post, Platform
import re
from datetime import datetime
import logging

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Competitor keywords mapping
COMPETITOR_KEYWORDS = {
    'Espressif': {
        'keywords': ['esp32', 'esp8266', 'esp-idf', 'espressif', 'esp32-s2', 'esp32-s3', 'esp32-c3', 'esp32-c6'],
        'short': 'ESP'
    },
    'STMicroelectronics': {
        'keywords': ['stm32', 'stm8', 'stmicro', 'stm32f', 'stm32l', 'stm32h', 'nucleo', 'discovery', 'cubemx', 'stm32cube'],
        'short': 'STM'
    },
    'Nordic': {
        'keywords': ['nrf52', 'nrf53', 'nrf91', 'nrf5', 'nordic', 'nrf52840', 'nrf52832', 'nrf5340', 'nrf9160'],
        'short': 'Nordic'
    },
    'NXP': {
        'keywords': ['lpc', 'imx', 'i.mx', 'kinetis', 'nxp', 'lpc1768', 'lpc2148', 'rt1060', 'mcuxpresso', 'lpcxpresso'],
        'short': 'NXP'
    },
    'TI': {
        'keywords': ['msp430', 'tm4c', 'tiva', 'cc26', 'cc32', 'cc13', 'texas instruments', 'launchpad', 'energia', 'code composer'],
        'short': 'TI'
    },
    'RaspberryPi': {
        'keywords': ['rp2040', 'raspberry pi pico', 'pico', 'rp2350', 'raspberry pi'],
        'short': 'RPi'
    }
}

def detect_competitors(text):
    """
    Detect which competitors are mentioned in the text.

    Args:
        text: Text to analyze (title + content)

    Returns:
        List of competitor short names
    """
    text_lower = text.lower() if text else ""
    competitors_found = []

    for company, data in COMPETITOR_KEYWORDS.items():
        for keyword in data['keywords']:
            if keyword in text_lower:
                if data['short'] not in competitors_found:
                    competitors_found.append(data['short'])
                break

    return competitors_found

def categorize_posts():
    """Categorize all posts by competitor."""
    db = get_database()

    with db.get_session() as session:
        # Get all posts
        posts = session.query(Post).all()

        logger.info(f"Processing {len(posts)} posts for competitor categorization...")

        categorized_count = 0
        competitor_counts = {}

        for post in posts:
            # Combine title and content for analysis
            text_to_analyze = (post.title or "") + " " + (post.content or "")

            # Detect competitors
            competitors = detect_competitors(text_to_analyze)

            if competitors:
                # Update post with competitor info
                post.competitors_mentioned = ",".join(competitors)

                # Set dashboard category
                if 'NXP' in competitors:
                    # Posts from NXP forum about NXP products
                    post.dashboard_category = 'competitor'
                else:
                    # Posts mentioning other competitors
                    post.dashboard_category = 'competitor'

                categorized_count += 1

                # Track counts
                for comp in competitors:
                    competitor_counts[comp] = competitor_counts.get(comp, 0) + 1

                logger.info(f"Post '{post.title[:50]}...' mentions: {competitors}")
            else:
                # No specific competitor mentioned
                post.dashboard_category = 'none'

        session.commit()

        logger.info(f"\nCategorization complete!")
        logger.info(f"Total posts processed: {len(posts)}")
        logger.info(f"Posts with competitor mentions: {categorized_count}")
        logger.info(f"\nCompetitor mention counts:")
        for comp, count in sorted(competitor_counts.items(), key=lambda x: x[1], reverse=True):
            logger.info(f"  {comp}: {count} posts")

if __name__ == "__main__":
    categorize_posts()