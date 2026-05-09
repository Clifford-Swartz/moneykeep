"""
Analyze sentiment for EEVblog posts that don't have sentiment scores
"""

import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))

from src.database.database import get_session
from src.database.models import Post, Platform
from src.ai_analysis.sentiment_analyzer import SentimentAnalyzer

def main():
    with get_session() as session:
        # Get EEVblog platform
        eevblog = session.query(Platform).filter_by(name='EEVblog').first()

        if not eevblog:
            print("EEVblog platform not found")
            return

        # Get posts without sentiment
        posts_to_analyze = session.query(Post).filter(
            Post.platform_id == eevblog.id,
            Post.sentiment_score == None
        ).all()

        print(f"Found {len(posts_to_analyze)} EEVblog posts without sentiment analysis")

        if not posts_to_analyze:
            print("All EEVblog posts already have sentiment scores!")
            return

        # Initialize sentiment analyzer
        analyzer = SentimentAnalyzer()

        for i, post in enumerate(posts_to_analyze, 1):
            print(f"\n[{i}/{len(posts_to_analyze)}] Analyzing: {post.title[:60]}...")

            try:
                # Analyze sentiment
                sentiment_data = analyzer.analyze_sentiment(
                    post.content or post.title,
                    post.title
                )

                # Update post with sentiment score (scale to 0-100)
                if sentiment_data and 'score' in sentiment_data:
                    score = sentiment_data['score']
                    # Ensure score is in 0-100 range
                    if -1 <= score <= 1:
                        score = (score + 1) * 50  # Convert from -1,1 to 0-100
                    post.sentiment_score = score
                    post.sentiment_label = sentiment_data.get('sentiment', 'neutral')

                    print(f"  Sentiment: {post.sentiment_label} (Score: {post.sentiment_score:.1f})")

                    # Commit after each successful analysis
                    session.commit()
                else:
                    print(f"  Failed to get sentiment data")

            except Exception as e:
                print(f"  Error analyzing sentiment: {str(e)}")
                session.rollback()
                continue

        print(f"\nCompleted sentiment analysis for {len(posts_to_analyze)} posts")

if __name__ == "__main__":
    main()