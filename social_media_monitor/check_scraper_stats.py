#!/usr/bin/env python3
"""Check scraper statistics."""

from src.database.database import get_session
from src.database.models import Post, Platform
from datetime import datetime, timedelta
from sqlalchemy import func

with get_session() as session:
    # Total posts
    total_posts = session.query(Post).count()
    
    # Posts collected today
    today_start = datetime.now().replace(hour=0, minute=0, second=0, microsecond=0)
    today_posts = session.query(Post).filter(Post.scraped_at >= today_start).count()
    
    # Posts collected in last hour
    hour_ago = datetime.now() - timedelta(hours=1)
    recent_posts = session.query(Post).filter(Post.scraped_at >= hour_ago).count()
    
    # Posts by platform today
    platform_stats = session.query(
        Platform.name,
        func.count(Post.id).label('count')
    ).join(Post).filter(
        Post.scraped_at >= today_start
    ).group_by(Platform.name).all()
    
    print("Scraper Statistics")
    print("=" * 40)
    print(f"Total posts in database: {total_posts}")
    print(f"Posts collected today: {today_posts}")
    print(f"Posts collected in last hour: {recent_posts}")
    print("\nToday's posts by platform:")
    for platform in platform_stats:
        print(f"  - {platform.name}: {platform.count}")