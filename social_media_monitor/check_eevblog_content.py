#!/usr/bin/env python3
"""Check why EEVblog posts are missing content."""

from src.database.database import get_session
from src.database.models import Post, Platform

with get_session() as session:
    # Get EEVblog platform
    eev_platform = session.query(Platform).filter_by(name='EEVblog').first()
    
    # Get posts without content
    posts_no_content = session.query(Post).filter(
        Post.platform_id == eev_platform.id,
        (Post.content.is_(None)) | (Post.content == '')
    ).all()
    
    print('EEVblog posts WITHOUT content:')
    print('=' * 60)
    for i, post in enumerate(posts_no_content[:5], 1):
        print(f'\n{i}. Title: {post.title}')
        print(f'   URL: {post.url}')
        print(f'   Platform Post ID: {post.platform_post_id}')
        print(f'   Content: {repr(post.content)}')
        print(f'   Scraped at: {post.scraped_at}')
    
    # Get posts WITH content
    posts_with_content = session.query(Post).filter(
        Post.platform_id == eev_platform.id,
        Post.content.isnot(None),
        Post.content != ''
    ).all()
    
    print('\n' + '=' * 60)
    print('EEVblog posts WITH content:')
    print('=' * 60)
    for i, post in enumerate(posts_with_content[:3], 1):
        print(f'\n{i}. Title: {post.title}')
        print(f'   URL: {post.url}')
        print(f'   Platform Post ID: {post.platform_post_id}')
        print(f'   Content length: {len(post.content)} chars')
        print(f'   Content preview: {post.content[:150]}...')
    
    print('\n' + '=' * 60)
    print('SUMMARY:')
    print(f'Total EEVblog posts: {len(posts_no_content) + len(posts_with_content)}')
    print(f'Posts without content: {len(posts_no_content)} ({len(posts_no_content)*100//(len(posts_no_content) + len(posts_with_content))}%)')
    print(f'Posts with content: {len(posts_with_content)} ({len(posts_with_content)*100//(len(posts_no_content) + len(posts_with_content))}%)')