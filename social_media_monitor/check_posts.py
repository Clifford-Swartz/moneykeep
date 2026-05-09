#!/usr/bin/env python3
"""Check posts in database by platform."""

from src.database.database import get_session
from src.database.models import Platform, Post

with get_session() as session:
    platforms = session.query(Platform).all()
    
    print("Posts by platform:")
    print("-" * 50)
    
    for platform in platforms:
        post_count = session.query(Post).filter_by(platform_id=platform.id).count()
        print(f"{platform.name}: {post_count} posts")
    
    total = session.query(Post).count()
    print("-" * 50)
    print(f"Total posts: {total}")