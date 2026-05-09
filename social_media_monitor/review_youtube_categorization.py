"""
Review YouTube video categorization for accuracy
"""

import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))

from src.database.database import get_session
from src.database.models import Post, Platform

def review_categorization():
    with get_session() as session:
        # Get YouTube platform
        youtube = session.query(Platform).filter_by(name='YouTube').first()

        if not youtube:
            print("YouTube platform not found!")
            return

        # Get categorization counts by author
        print("\nYOUTUBE VIDEO CATEGORIZATION REVIEW")
        print("="*80)

        # Check Microchip official channel videos
        print("\n1. MICROCHIP OFFICIAL CHANNEL:")
        print("-"*40)
        microchip_official = session.query(Post).filter(
            Post.platform_id == youtube.id
        ).all()

        microchip_channel_videos = []
        for vid in microchip_official:
            author_name = vid.author.name if hasattr(vid.author, 'name') else str(vid.author)
            if 'Microchip Technology' in author_name:
                microchip_channel_videos.append({
                    'title': vid.title[:60] if vid.title else 'No title',
                    'category': vid.dashboard_category,
                    'author': author_name
                })

        for vid in microchip_channel_videos[:5]:
            print(f"Title: {vid['title']}")
            print(f"Category: {vid['category']} {'OK' if vid['category'] == 'microchip' else 'WRONG - Should be microchip'}")
            print()

        # Check competitor channels
        print("\n2. COMPETITOR CHANNELS (STM, ESP, Nordic, TI, Raspberry Pi):")
        print("-"*40)
        competitor_keywords = ['STMicroelectronics', 'Espressif', 'Nordic Semi', 'Texas Instruments', 'Raspberry Pi']

        for keyword in competitor_keywords:
            competitor_vids = []
            for vid in microchip_official:
                author_name = vid.author.name if hasattr(vid.author, 'name') else str(vid.author)
                if keyword in author_name:
                    competitor_vids.append({
                        'title': vid.title[:50] if vid.title else 'No title',
                        'category': vid.dashboard_category,
                        'author': author_name[:30]
                    })

            if competitor_vids:
                print(f"\n{keyword}:")
                for vid in competitor_vids[:2]:
                    print(f"  Title: {vid['title']}")
                    print(f"  Category: {vid['category']} {'OK' if vid['category'] == 'competitor' else 'WRONG - Should be competitor'}")

        # Check general creators who might discuss any brand
        print("\n\n3. GENERAL ELECTRONICS CREATORS:")
        print("-"*40)
        general_creators = ['Andreas Spiess', 'Ben Eater', 'EEVblog', 'GreatScott', 'Phil']

        for creator in general_creators:
            creator_vids = []
            for vid in microchip_official:
                author_name = vid.author.name if hasattr(vid.author, 'name') else str(vid.author)
                if creator in author_name:
                    # Check title/content for product mentions
                    title_lower = (vid.title or '').lower()
                    has_microchip = any(kw in title_lower for kw in ['pic', 'avr', 'atmega', 'atmel', 'microchip'])
                    has_competitor = any(kw in title_lower for kw in ['stm32', 'esp32', 'esp8266', 'nrf52', 'raspberry'])

                    creator_vids.append({
                        'title': vid.title[:50] if vid.title else 'No title',
                        'category': vid.dashboard_category,
                        'author': creator,
                        'has_microchip': has_microchip,
                        'has_competitor': has_competitor
                    })

            if creator_vids:
                print(f"\n{creator} videos:")
                for vid in creator_vids[:2]:
                    print(f"  Title: {vid['title']}")
                    print(f"  Category: {vid['category']}")
                    if vid['has_microchip'] and not vid['has_competitor']:
                        print(f"    Analysis: Contains Microchip keywords {'✓' if vid['category'] == 'microchip' else '✗ Should be microchip'}")
                    elif vid['has_competitor'] and not vid['has_microchip']:
                        print(f"    Analysis: Contains competitor keywords {'✓' if vid['category'] == 'competitor' else '✗ Should be competitor'}")
                    elif vid['has_microchip'] and vid['has_competitor']:
                        print(f"    Analysis: Contains both keywords {'✓' if vid['category'] == 'both' else '✗ Should be both'}")
                    else:
                        print(f"    Analysis: General content {'✓' if vid['category'] in ['both', 'none'] else '? Check categorization'}")

        # Summary statistics
        print("\n\n4. CATEGORIZATION SUMMARY:")
        print("-"*40)

        total = session.query(Post).filter_by(platform_id=youtube.id).count()
        microchip = session.query(Post).filter(
            Post.platform_id == youtube.id,
            Post.dashboard_category == 'microchip'
        ).count()
        competitor = session.query(Post).filter(
            Post.platform_id == youtube.id,
            Post.dashboard_category == 'competitor'
        ).count()
        both = session.query(Post).filter(
            Post.platform_id == youtube.id,
            Post.dashboard_category == 'both'
        ).count()
        none_cat = session.query(Post).filter(
            Post.platform_id == youtube.id,
            Post.dashboard_category.in_([None, 'none', ''])
        ).count()

        print(f"Total videos: {total}")
        print(f"Microchip: {microchip} ({microchip*100/total:.1f}%)")
        print(f"Competitor: {competitor} ({competitor*100/total:.1f}%)")
        print(f"Both: {both} ({both*100/total:.1f}%)")
        print(f"None/Uncategorized: {none_cat} ({none_cat*100/total:.1f}%)")

if __name__ == "__main__":
    review_categorization()