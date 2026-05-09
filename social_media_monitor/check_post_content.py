#!/usr/bin/env python3
"""Check which posts have content."""

import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))

from src.database.database import get_session
from src.database.models import Post

with get_session() as session:
    # Get total posts
    total = session.query(Post).count()
    print(f"Total posts: {total}")
    
    # Posts with content
    with_content = session.query(Post).filter(
        Post.content != None, 
        Post.content != ''
    ).count()
    print(f"Posts with content: {with_content}")
    
    # Show some examples
    print("\nPosts with content:")
    posts = session.query(Post).filter(
        Post.content != None,
        Post.content != ''
    ).limit(10).all()
    
    for p in posts:
        print(f"- {p.title[:60]}: {len(p.content)} chars, platform: {p.platform.name}")
    
    # Show posts without content
    print("\nRecent posts without content:")
    no_content = session.query(Post).filter(
        (Post.content == None) | (Post.content == '')
    ).order_by(Post.created_at.desc()).limit(10).all()
    
    for p in no_content:
        print(f"- {p.title[:60]}: platform: {p.platform.name}")