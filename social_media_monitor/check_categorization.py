#!/usr/bin/env python3
from src.database.database import get_session
from src.database.models import Post
from sqlalchemy import func

with get_session() as session:
    # Get categorization summary
    results = session.query(
        Post.dashboard_category, 
        func.count(Post.id)
    ).filter(
        Post.dashboard_category.isnot(None)
    ).group_by(
        Post.dashboard_category
    ).all()

    print('\n=== Post Categorization Summary ===')
    total = 0
    for category, count in results:
        print(f'{category}: {count} posts')
        total += count
    print(f'Total categorized: {total} posts')

    # Get sample posts for each category
    print('\n=== Sample Posts by Category ===')
    for category in ['microchip', 'competitor', 'both', 'none']:
        posts = session.query(Post).filter(Post.dashboard_category == category).limit(2).all()
        if posts:
            print(f'\n{category.upper()}:')
            for post in posts:
                print(f'  - {post.title[:60]}...')