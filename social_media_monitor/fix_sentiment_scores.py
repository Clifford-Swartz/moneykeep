#!/usr/bin/env python3
"""
Fix sentiment scores to use 0-100 range instead of -1 to 1.
"""

import sys
sys.path.insert(0, '.')

from src.database.database import get_session
from src.database.models import Post

def main():
    """Fix sentiment scores in database."""
    print("Fixing sentiment scores to 0-100 range...")

    with get_session() as db:
        posts = db.query(Post).filter(Post.sentiment_score != None).all()

        fixed_count = 0
        for post in posts:
            old_score = post.sentiment_score

            # Convert from -1 to 1 range to 0-100 range
            if old_score < -1 or old_score > 1:
                # Already in 0-100 range, skip
                continue

            # Map sentiment based on label and old score
            if post.sentiment_label == 'positive':
                # Old positive scores were 0 to 1, map to 60-100
                post.sentiment_score = 60 + (abs(old_score) * 40)
            elif post.sentiment_label == 'negative':
                # Old negative scores were -1 to 0, map to 0-40
                post.sentiment_score = (1 - abs(old_score)) * 40
            else:  # neutral
                # Neutral was 0, map to 50
                post.sentiment_score = 50

            fixed_count += 1
            print(f"  Post {post.id}: {old_score:.2f} -> {post.sentiment_score:.0f} ({post.sentiment_label})")

        db.commit()
        print(f"\nFixed {fixed_count} sentiment scores")

if __name__ == "__main__":
    main()