#!/usr/bin/env python3
"""Analyze why posts don't have content."""

from src.database.database import get_session
from src.database.models import Post, Platform
from sqlalchemy import func

with get_session() as session:
    # Check posts by platform and content status
    print('Posts by platform and content status:')
    print('=' * 60)
    
    platforms = session.query(Platform).all()
    for platform in platforms:
        total = session.query(Post).filter(Post.platform_id == platform.id).count()
        with_content = session.query(Post).filter(
            Post.platform_id == platform.id,
            Post.content.isnot(None),
            Post.content != ''
        ).count()
        without_content = total - with_content
        
        if total > 0:
            print(f'\n{platform.name}:')
            print(f'  Total posts: {total}')
            print(f'  With content: {with_content} ({with_content*100//total if total else 0}%)')
            print(f'  Without content: {without_content} ({without_content*100//total if total else 0}%)')
    
    # Sample posts without content
    print('\n' + '=' * 60)
    print('Sample posts WITHOUT content:')
    posts_no_content = session.query(Post).filter(
        (Post.content.is_(None)) | (Post.content == '')
    ).limit(10).all()
    
    for post in posts_no_content:
        platform = session.query(Platform).filter_by(id=post.platform_id).first()
        print(f'\n- Platform: {platform.name}')
        print(f'  Title: {post.title[:60]}...')
        print(f'  URL: {post.url}')
        print(f'  Content: {repr(post.content)}')
        print(f'  Scraped at: {post.scraped_at}')