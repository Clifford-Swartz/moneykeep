#!/usr/bin/env python3
"""Analyze relevance for specific posts."""

import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))

from src.database.database import get_session
from src.database.models import Post, AnalysisResult
from src.ai.relevance_analyzer import RelevanceAnalyzer
from src.utils.logger import get_logger
import json
from datetime import datetime

logger = get_logger(__name__)

def analyze_specific_posts():
    """Analyze relevance for re-scraped posts."""
    
    # Posts we just re-scraped
    post_ids = [84, 85, 242, 265, 267, 269, 270, 271, 272, 273, 274, 275, 276, 277, 278]
    
    analyzer = RelevanceAnalyzer()
    
    with get_session() as session:
        analyzed_count = 0
        
        for post_id in post_ids:
            post = session.query(Post).filter_by(id=post_id).first()
            if not post or not post.content:
                continue
            
            # Check if already has relevance analysis
            existing = session.query(AnalysisResult).filter_by(
                post_id=post_id,
                analysis_type='relevance'
            ).first()
            
            if existing:
                logger.info(f"Post {post_id} already has relevance analysis")
                continue
            
            logger.info(f"Analyzing post {post_id}: {post.title[:50]}...")
            
            # Analyze relevance
            relevance_result = analyzer.analyze_relevance(
                title=post.title,
                content=post.content[:2000]  # Limit for analysis
            )
            
            if relevance_result:
                # Store relevance analysis
                analysis = AnalysisResult(
                    post_id=post.id,
                    analysis_type='relevance',
                    result_data=json.dumps(relevance_result),
                    confidence_score=relevance_result.get('confidence', 0.5),
                    analyzed_at=datetime.now()
                )
                session.add(analysis)
                session.commit()
                
                logger.info(f"  Relevance: {relevance_result.get('relevance')}")
                logger.info(f"  Category: {relevance_result.get('category')}")
                analyzed_count += 1
            else:
                logger.warning(f"Failed to analyze post {post_id}")
        
        logger.info(f"\nAnalyzed {analyzed_count} posts for relevance")

if __name__ == "__main__":
    analyze_specific_posts()