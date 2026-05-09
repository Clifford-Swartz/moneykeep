#!/usr/bin/env python3
"""Check AI analysis status for new posts."""

from src.database.database import get_session
from src.database.models import Post, AnalysisResult
from datetime import datetime, timedelta
from sqlalchemy import func

with get_session() as session:
    # Posts scraped today
    today = datetime.now().replace(hour=0, minute=0, second=0, microsecond=0)
    
    # Get new posts
    new_posts = session.query(Post).filter(
        Post.scraped_at >= today
    ).all()
    
    print(f"Posts scraped today: {len(new_posts)}")
    
    # Check which have been analyzed
    analyzed_count = 0
    unanalyzed = []
    
    for post in new_posts:
        analysis = session.query(AnalysisResult).filter(
            AnalysisResult.post_id == post.id,
            AnalysisResult.analysis_type == 'relevance'
        ).first()
        
        if analysis:
            analyzed_count += 1
        else:
            unanalyzed.append(post.title[:50])
    
    print(f"Already analyzed: {analyzed_count}")
    print(f"Need analysis: {len(unanalyzed)}")
    
    if unanalyzed:
        print("\nUnanalyzed posts:")
        for title in unanalyzed[:10]:  # Show first 10
            print(f"  - {title}")