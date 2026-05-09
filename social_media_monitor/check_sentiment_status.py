#!/usr/bin/env python3
"""Check sentiment analysis status in database."""

from src.database.database import get_session
from src.database.models import Post

with get_session() as session:
    posts_with_sentiment = session.query(Post).filter(Post.sentiment_score.isnot(None)).count()
    posts_without_sentiment = session.query(Post).filter(Post.sentiment_score.is_(None)).count()
    total_posts = session.query(Post).count()
    
    print(f"Total posts: {total_posts}")
    print(f"Posts with sentiment: {posts_with_sentiment}")
    print(f"Posts without sentiment: {posts_without_sentiment}")
    
    # Check recent posts
    recent_posts = session.query(Post).order_by(Post.scraped_at.desc()).limit(10).all()
    print("\nRecent posts sentiment status:")
    for post in recent_posts:
        print(f"  - {post.title[:50]}... | Score: {post.sentiment_score} | Label: {post.sentiment_label}")