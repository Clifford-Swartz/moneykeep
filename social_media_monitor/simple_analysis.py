#!/usr/bin/env python3
"""
Simple comprehensive analysis script.
"""

import sys
sys.path.insert(0, '.')

from src.database.database import get_session
from src.database.models import Post
from src.ai.comprehensive_analyzer import ComprehensiveOllamaAnalyzer
from datetime import datetime, timedelta

def main():
    """Run simple comprehensive analysis."""
    print("\nStarting Simple Comprehensive Analysis")
    print("=" * 60)

    # Initialize analyzer
    analyzer = ComprehensiveOllamaAnalyzer()

    if not analyzer.available:
        print("[ERROR] Ollama is not available")
        return

    print("[OK] Ollama is ready")

    with get_session() as db:
        # Simple query - just get recent posts with no sentiment
        posts = db.query(Post).filter(
            Post.sentiment_label.is_(None)
        ).order_by(Post.id.desc()).limit(5).all()

        print(f"Found {len(posts)} posts to analyze\n")

        for i, post in enumerate(posts, 1):
            print(f"\n[{i}/{len(posts)}] Analyzing: {post.title[:50]}...")

            try:
                # Analyze
                result = analyzer.analyze_full_post(
                    title=post.title,
                    content=post.content
                )

                if result:
                    # Update post
                    sentiment = result.get('sentiment', 'neutral').lower()
                    post.sentiment_label = sentiment

                    if sentiment == 'positive':
                        post.sentiment_score = 0.7
                    elif sentiment == 'negative':
                        post.sentiment_score = -0.7
                    else:
                        post.sentiment_score = 0

                    post.dashboard_category = 'microchip'

                    # Save immediately
                    db.commit()

                    print(f"  [SUCCESS] Sentiment: {sentiment}")
                    if result.get('main_issue'):
                        print(f"  Issue: {result['main_issue'][:60]}...")
                else:
                    print("  [FAILED] No analysis result")

            except Exception as e:
                print(f"  [ERROR] {str(e)[:100]}")
                continue

    print("\n" + "=" * 60)
    print("Analysis complete!")

if __name__ == "__main__":
    main()