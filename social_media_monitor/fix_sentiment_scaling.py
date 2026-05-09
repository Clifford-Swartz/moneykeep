#!/usr/bin/env python3
"""
Fix sentiment score scaling from -1 to 1 range to 0-100 range.
"""

import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))

from src.database.database import get_session
from src.database.models import Post

def rescale_sentiment_scores():
    """
    Rescale sentiment scores from -1 to 1 range to 0-100 range.
    Formula: new_score = (old_score + 1) * 50
    """

    with get_session() as session:
        # Find posts with sentiment scores in wrong range
        posts_to_fix = session.query(Post).filter(
            Post.sentiment_score.isnot(None),
            Post.sentiment_score >= -1.0,
            Post.sentiment_score <= 1.0
        ).all()

        print(f"Found {len(posts_to_fix)} posts with sentiment scores in -1 to 1 range")

        if not posts_to_fix:
            print("No posts need rescaling")
            return

        # Show some examples
        print("\nSample scores before rescaling:")
        for post in posts_to_fix[:5]:
            print(f"  Post {post.id}: {post.sentiment_score:.3f} ({post.sentiment_label})")

        # Rescale each score
        fixed_count = 0
        for post in posts_to_fix:
            old_score = post.sentiment_score
            # Convert from [-1, 1] to [0, 100]
            new_score = (old_score + 1) * 50
            post.sentiment_score = new_score
            fixed_count += 1

            # Also update sentiment label based on new score
            if new_score < 35:
                post.sentiment_label = 'negative'
            elif new_score > 65:
                post.sentiment_label = 'positive'
            else:
                post.sentiment_label = 'neutral'

        # Commit changes
        session.commit()

        print(f"\nFixed {fixed_count} posts!")
        print("\nSample scores after rescaling:")
        for post in posts_to_fix[:5]:
            print(f"  Post {post.id}: {post.sentiment_score:.1f} ({post.sentiment_label})")

if __name__ == "__main__":
    print("Rescaling sentiment scores from [-1, 1] to [0, 100]...")
    rescale_sentiment_scores()
    print("\nDone! Sentiment scores have been rescaled.")