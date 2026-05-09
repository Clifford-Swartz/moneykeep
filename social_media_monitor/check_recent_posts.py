#!/usr/bin/env python3
"""Check recent posts in database."""

from src.database.database import get_session
from src.database.models import Post, Platform
from datetime import datetime, timedelta

with get_session() as session:
    # Check all platforms
    platforms = session.query(Platform).all()
    print("Recent posts by platform (last 2 hours):")
    print("=" * 50)
    
    for platform in platforms:
        recent = session.query(Post).filter(
            Post.platform_id == platform.id,
            Post.scraped_at > datetime.now() - timedelta(hours=2)
        ).count()
        
        total = session.query(Post).filter(
            Post.platform_id == platform.id
        ).count()
        
        print(f"{platform.name}: {recent} new posts (total: {total})")