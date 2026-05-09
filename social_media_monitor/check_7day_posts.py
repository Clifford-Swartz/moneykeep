#!/usr/bin/env python3
from src.database.database import get_session
from src.database.models import Post
from sqlalchemy import func
from datetime import datetime, timedelta

with get_session() as session:
    # Get posts from last 7 days
    seven_days_ago = datetime.now() - timedelta(days=7)
    
    # Count by category for last 7 days
    results = session.query(
        Post.dashboard_category, 
        func.count(Post.id)
    ).filter(
        Post.scraped_at >= seven_days_ago
    ).group_by(
        Post.dashboard_category
    ).all()
    
    print('\n=== Posts from Last 7 Days by Category ===')
    total = 0
    for category, count in results:
        if category:
            print(f'{category}: {count} posts')
            total += count
        else:
            print(f'uncategorized: {count} posts')
    print(f'Total posts (last 7 days): {total}')
    
    # Get microchip posts specifically
    microchip_posts = session.query(Post).filter(
        Post.scraped_at >= seven_days_ago,
        Post.dashboard_category.in_(['microchip', 'both'])
    ).count()
    
    print(f'\nPosts that should show on Microchip dashboard: {microchip_posts}')
    
    # Sample recent microchip posts
    recent_microchip = session.query(Post).filter(
        Post.scraped_at >= seven_days_ago,
        Post.dashboard_category.in_(['microchip', 'both'])
    ).order_by(Post.scraped_at.desc()).limit(5).all()
    
    print('\nMost recent Microchip-related posts:')
    for post in recent_microchip:
        print(f'  - {post.title[:60]}... ({post.dashboard_category}) - {post.scraped_at}')