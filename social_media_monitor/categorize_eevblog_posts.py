"""
Script to analyze and categorize EEVblog posts based on content
"""

import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))

from src.database.database import get_session
from src.database.models import Post, Platform
from sqlalchemy import desc
import re

def analyze_post_category(title, content):
    """
    Analyze post title and content to determine appropriate category
    """
    title_lower = title.lower() if title else ''
    content_lower = content.lower() if content else ''
    combined = title_lower + ' ' + content_lower[:1000]  # Check first 1000 chars

    # Microchip/Atmel products and technologies
    microchip_keywords = [
        'pic', 'pic16', 'pic18', 'pic24', 'pic32', 'dspic',
        'avr', 'atmega', 'attiny', 'atmel', 'at32', 'atsam',
        'mplab', 'microchip', 'harmony', 'mcc', 'xc8', 'xc16', 'xc32',
        'samd', 'sama5', 'sam3', 'sam4', 'same', 'saml',
        'avr-da', 'avr-db', 'avr-dd', 'avr128'
    ]

    # Competitor products and brands
    competitor_keywords = {
        'stm': ['stm32', 'stm8', 'stmicro', 'st micro', 'stm32f', 'stm32h', 'stm32l', 'nucleo', 'discovery board'],
        'nxp': ['nxp', 'lpc', 'kinetis', 'imx', 's32k', 'freescale', 'mcu expresso', 'lpcxpresso'],
        'ti': ['msp430', 'cc26', 'cc32', 'cc13', 'texas instruments', 'tiva', 'c2000', 'launchpad', 'tm4c'],
        'espressif': ['esp32', 'esp8266', 'esp-idf', 'espressif', 'esp32-s', 'esp32-c'],
        'nordic': ['nrf52', 'nrf53', 'nrf91', 'nordic semi', 'nordic semiconductor'],
        'infineon': ['infineon', 'cypress', 'psoc', 'aurix', 'xmc', 'traveo'],
        'renesas': ['renesas', 'rx', 'ra', 'rl78', 'synergy', 'rz'],
        'analog': ['analog devices', 'adi', 'aduc', 'max32', 'maxim', 'max78'],
        'silicon_labs': ['silicon labs', 'silabs', 'efm32', 'efr32', 'gecko'],
        'raspberry': ['raspberry pi', 'rp2040', 'raspberrypi', 'pi pico'],
        'arduino': ['arduino uno', 'arduino mega', 'arduino nano', 'arduino due']
    }

    category = 'none'
    detected_competitor = None
    confidence = 'low'

    # Check for Microchip keywords
    microchip_score = 0
    for keyword in microchip_keywords:
        # Use word boundaries for short keywords to avoid false positives
        if len(keyword) <= 3:
            pattern = r'\b' + re.escape(keyword) + r'\b'
            if re.search(pattern, combined, re.IGNORECASE):
                microchip_score += 1
        elif keyword in combined:
            microchip_score += 1

    if microchip_score > 0:
        category = 'microchip'
        confidence = 'high' if microchip_score > 2 else 'medium'

    # Check for competitor keywords if not clearly Microchip
    if microchip_score == 0:
        for competitor, keywords in competitor_keywords.items():
            competitor_score = 0
            for keyword in keywords:
                if keyword in combined:
                    competitor_score += 1

            if competitor_score > 0:
                category = 'competitor'
                detected_competitor = competitor
                confidence = 'high' if competitor_score > 2 else 'medium'
                break

    # If both Microchip and competitor keywords found, categorize as 'both'
    if microchip_score > 0 and detected_competitor:
        category = 'both'
        confidence = 'medium'

    return category, detected_competitor, confidence

def main():
    with get_session() as session:
        # Get the EEVblog platform
        eevblog_platform = session.query(Platform).filter_by(name='EEVblog').first()

        if not eevblog_platform:
            print("EEVblog platform not found!")
            return

        # Get recent EEVblog posts
        recent_posts = session.query(Post).filter_by(
            platform_id=eevblog_platform.id
        ).order_by(desc(Post.scraped_at)).limit(20).all()

        print(f"Analyzing {len(recent_posts)} recent EEVblog posts for categorization...")
        print("="*80)

        updates = []

        for post in recent_posts:
            category, competitor, confidence = analyze_post_category(post.title, post.content)

            print(f"\nTitle: {post.title[:70]}")
            print(f"Current category: {post.dashboard_category}")
            print(f"Suggested category: {category} (confidence: {confidence})")

            if competitor:
                print(f"Detected competitor: {competitor}")

            # Show why we categorized it this way
            if category != 'none':
                print(f"Content preview: {post.content[:200] if post.content else 'No content'}...")

            # Update if category is different and we have good confidence
            if post.dashboard_category != category and confidence in ['high', 'medium']:
                post.dashboard_category = category
                updates.append(post.title[:50])
                print(f">>> Will update to: {category}")

            print("-"*80)

        if updates:
            print(f"\n{len(updates)} posts will be updated:")
            for title in updates:
                print(f"  - {title}")

            confirm = input("\nProceed with updates? (y/n): ")
            if confirm.lower() == 'y':
                session.commit()
                print(f"Successfully updated {len(updates)} posts!")
            else:
                session.rollback()
                print("Updates cancelled.")
        else:
            print("\nNo updates needed - all posts are properly categorized.")

if __name__ == "__main__":
    main()