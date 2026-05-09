#!/usr/bin/env python3
"""Check for duplicate posts in the database."""

from src.database.database import get_session
from src.database.models import Post, Platform
from sqlalchemy import func
from collections import defaultdict

with get_session() as session:
    # Check for duplicates by platform_post_id (most reliable)
    duplicates_by_id = session.query(
        Post.platform_post_id, 
        Post.platform_id,
        func.count(Post.id).label('count')
    ).group_by(
        Post.platform_post_id, 
        Post.platform_id
    ).having(
        func.count(Post.id) > 1
    ).all()
    
    # Check for duplicates by title within same platform
    duplicates_by_title = session.query(
        Post.title,
        Post.platform_id,
        func.count(Post.id).label('count')
    ).group_by(
        Post.title,
        Post.platform_id
    ).having(
        func.count(Post.id) > 1
    ).all()
    
    print("=" * 60)
    print("DUPLICATE POST ANALYSIS")
    print("=" * 60)
    
    if duplicates_by_id:
        print("\nDuplicates by platform_post_id:")
        for dup in duplicates_by_id:
            platform = session.query(Platform).get(dup.platform_id)
            print(f"  Platform: {platform.name}, Post ID: {dup.platform_post_id}, Count: {dup.count}")
            
            # Show the duplicate posts
            posts = session.query(Post).filter(
                Post.platform_post_id == dup.platform_post_id,
                Post.platform_id == dup.platform_id
            ).all()
            for post in posts:
                try:
                    print(f"    - DB ID: {post.id}, Title: {post.title[:50]}..., Scraped: {post.scraped_at}")
                except UnicodeEncodeError:
                    # Handle non-ASCII characters in title
                    safe_title = post.title[:50].encode('ascii', 'replace').decode('ascii')
                    print(f"    - DB ID: {post.id}, Title: {safe_title}..., Scraped: {post.scraped_at}")
    else:
        print("\nNo duplicates found by platform_post_id")
    
    if duplicates_by_title:
        print(f"\nDuplicates by title (found {len(duplicates_by_title)} groups):")
        # Group by platform for better readability
        by_platform = defaultdict(list)
        for dup in duplicates_by_title:
            platform = session.query(Platform).get(dup.platform_id)
            by_platform[platform.name].append((dup.title, dup.count))
        
        for platform_name, dups in by_platform.items():
            print(f"\n  {platform_name}:")
            for title, count in dups[:5]:  # Show first 5 duplicates per platform
                print(f"    - '{title[:60]}...' ({count} copies)")
        
        if len(duplicates_by_title) > 5:
            print(f"\n  ... and {len(duplicates_by_title) - 5} more duplicate groups")
    else:
        print("\nNo duplicates found by title")
    
    # Summary statistics
    total_posts = session.query(func.count(Post.id)).scalar()
    unique_by_id = session.query(func.count(func.distinct(Post.platform_post_id))).scalar()
    unique_by_title = session.query(func.count(func.distinct(Post.title))).scalar()
    
    print("\n" + "=" * 60)
    print("SUMMARY")
    print("=" * 60)
    print(f"Total posts: {total_posts}")
    print(f"Unique platform_post_ids: {unique_by_id}")
    print(f"Unique titles: {unique_by_title}")
    
    if duplicates_by_id:
        total_duplicate_posts = sum(dup.count - 1 for dup in duplicates_by_id)
        print(f"\nDuplicate posts that could be removed: {total_duplicate_posts}")
        print(f"Database would have {total_posts - total_duplicate_posts} posts after cleanup")
