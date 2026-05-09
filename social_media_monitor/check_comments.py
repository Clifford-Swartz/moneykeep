#!/usr/bin/env python3
"""Check comment counts in database."""

import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))

from src.database.database import get_session
from src.database.models import Post, Comment

with get_session() as session:
    # Check total comments
    total_comments = session.query(Comment).count()
    print(f"Total comments in database: {total_comments}")
    
    # Check posts that have comment_count set
    posts_with_count = session.query(Post).filter(Post.comment_count > 0).count()
    print(f"Posts with comment_count > 0: {posts_with_count}")
    
    # Check posts that actually have comments
    posts_with_actual_comments = 0
    posts = session.query(Post).all()
    for post in posts:
        comment_count = session.query(Comment).filter(Comment.post_id == post.id).count()
        if comment_count > 0:
            posts_with_actual_comments += 1
            if posts_with_actual_comments <= 3:
                print(f"Post ID {post.id}: has {comment_count} comments, comment_count field: {post.comment_count}")
    
    print(f"\nPosts with actual comments: {posts_with_actual_comments}")
    
    # Show sample comments
    if total_comments > 0:
        comments = session.query(Comment).limit(3).all()
        print(f"\nSample comments:")
        for comment in comments:
            print(f"  Comment ID: {comment.id}, Post ID: {comment.post_id}")