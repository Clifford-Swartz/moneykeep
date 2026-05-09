#!/usr/bin/env python3
"""
Test the query to find unanalyzed posts.
"""

import sys
sys.path.insert(0, '.')

from src.database.database import get_session
from src.database.models import Post
from datetime import datetime, timedelta

def main():
    """Test query for unanalyzed posts."""
    print("Testing query for unanalyzed posts...")

    with get_session() as db:
        # Get recent posts without sentiment analysis
        recent_time = datetime.now() - timedelta(hours=24)

        # Test the query
        print(f"Looking for posts after: {recent_time}")
        print("Executing query...")

        posts = db.query(Post).filter(
            Post.scraped_at >= recent_time,
            Post.sentiment_label.is_(None)
        ).limit(5).all()

        print(f"Found {len(posts)} posts")

        if posts:
            for post in posts[:3]:
                print(f"  - ID {post.id}: {post.title[:50]}...")
                print(f"    Sentiment: {post.sentiment_label}")
                print(f"    Scraped: {post.scraped_at}")

if __name__ == "__main__":
    main()