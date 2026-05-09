#!/usr/bin/env python3
"""Check for posts without content."""

from src.database.database import get_session
from src.database.models import Post
from datetime import datetime, timedelta

with get_session() as session:
    # Find posts without content
    posts_no_content = session.query(Post).filter(
        Post.content == None
    ).all()
    
    print(f"Posts without content: {len(posts_no_content)}")
    
    if posts_no_content:
        print("\nPosts missing content:")
        for post in posts_no_content[:20]:  # Show first 20
            print(f"  - {post.title[:60]}...")
            print(f"    URL: {post.url}")
            print(f"    Platform: {post.platform.name if post.platform else 'Unknown'}")
            print(f"    Scraped: {post.scraped_at}")
            print()
    
    # Check today's posts specifically
    today = datetime.now().replace(hour=0, minute=0, second=0, microsecond=0)
    today_no_content = session.query(Post).filter(
        Post.scraped_at >= today,
        Post.content == None
    ).count()
    
    print(f"\nToday's posts without content: {today_no_content}")