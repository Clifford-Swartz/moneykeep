#!/usr/bin/env python3
"""
Test script to verify solution detection in Microchip forum posts.
"""

import sys
from pathlib import Path
from datetime import datetime, timedelta

# Add src to path for database access
sys.path.insert(0, str(Path(__file__).parent))

from src.database.database import get_session
from src.database.models import Post, Platform
from src.utils.logger import get_logger

logger = get_logger(__name__)

def check_solution_stats():
    """Check statistics about posts with solutions."""
    with get_session() as session:
        # Get Microchip Forum platform
        platform = session.query(Platform).filter_by(name='Microchip Forum').first()

        if not platform:
            logger.error("Microchip Forum platform not found")
            return

        # Count total posts
        total_posts = session.query(Post).filter_by(platform_id=platform.id).count()

        # Count posts with solutions
        posts_with_solutions = session.query(Post).filter_by(
            platform_id=platform.id,
            has_solution=True
        ).count()

        # Get recent posts with solutions
        recent_solutions = session.query(Post).filter(
            Post.platform_id == platform.id,
            Post.has_solution == True,
            Post.scraped_at >= datetime.utcnow() - timedelta(days=7)
        ).all()

        print("\n" + "="*60)
        print("MICROCHIP FORUM SOLUTION DETECTION STATS")
        print("="*60)

        print(f"\nTotal posts from Microchip Forum: {total_posts}")
        print(f"Posts marked as having solutions: {posts_with_solutions}")

        if total_posts > 0:
            solution_rate = (posts_with_solutions / total_posts) * 100
            print(f"Solution rate: {solution_rate:.1f}%")

        print(f"\nRecent posts with solutions (last 7 days): {len(recent_solutions)}")

        if recent_solutions:
            print("\nRecent posts marked as solved:")
            print("-" * 60)
            for post in recent_solutions[:10]:  # Show up to 10
                print(f"- {post.title[:80]}")
                print(f"  URL: {post.url}")
                print(f"  Scraped: {post.scraped_at.strftime('%Y-%m-%d %H:%M')}")
                print()

        # Check posts without solutions but with many replies
        active_unsolved = session.query(Post).filter(
            Post.platform_id == platform.id,
            Post.has_solution == False,
            Post.comment_count >= 5
        ).order_by(Post.comment_count.desc()).limit(5).all()

        if active_unsolved:
            print("\nActive discussions without solutions (5+ replies):")
            print("-" * 60)
            for post in active_unsolved:
                print(f"- {post.title[:80]}")
                print(f"  Replies: {post.comment_count}")
                print(f"  Views: {post.view_count}")
                print()

def test_scraper_on_sample():
    """Run the scraper on a small sample to test solution detection."""
    print("\n" + "="*60)
    print("TESTING SOLUTION DETECTION")
    print("="*60)

    print("\nTo test solution detection, run:")
    print("  python microchip_forum_scraper_auto.py --pages 1")
    print("\nThis will scrape 1 page and show if any posts have solutions.")
    print("\nAfter scraping, run this script again to see updated stats.")

if __name__ == "__main__":
    check_solution_stats()
    test_scraper_on_sample()