#!/usr/bin/env python3
"""
Analyze existing posts for relevance and categorize them for dashboards.
"""

import sys
from pathlib import Path
from datetime import datetime
import time

# Add src to path
sys.path.insert(0, str(Path(__file__).parent))

from src.database.database import get_session
from src.database.models import Post
from src.ai.relevance_analyzer import RelevanceAnalyzer
from src.utils.logger import get_logger

logger = get_logger(__name__)

def analyze_posts(limit: int = None, force_reanalyze: bool = False):
    """
    Analyze posts for relevance and categorization.
    
    Args:
        limit: Maximum number of posts to analyze (None for all)
        force_reanalyze: Re-analyze posts that already have categories
    """
    
    analyzer = RelevanceAnalyzer()
    
    with get_session() as session:
        # Query posts that need analysis
        query = session.query(Post)
        
        if not force_reanalyze:
            # Only get posts without categorization
            query = query.filter(Post.dashboard_category.is_(None))
        
        if limit:
            query = query.limit(limit)
        
        posts = query.all()
        total = len(posts)
        
        logger.info(f"Found {total} posts to analyze")
        
        for idx, post in enumerate(posts, 1):
            try:
                logger.info(f"Analyzing post {idx}/{total}: {post.title[:60]}...")
                
                # Quick keyword check first
                quick_category = analyzer.quick_check(f"{post.title} {post.content or ''}")
                
                # If quick check finds relevance, do full AI analysis
                if quick_category != 'none':
                    analysis = analyzer.analyze_relevance(
                        title=post.title,
                        content=post.content or ""
                    )
                else:
                    # Use quick check result for clearly irrelevant posts
                    analysis = {
                        'dashboard_category': 'none',
                        'relevance_score': 0,
                        'microchip_products_str': '',
                        'competitors_mentioned_str': '',
                        'reasoning': 'No relevant keywords found'
                    }
                
                # Update post with analysis results
                post.dashboard_category = analysis['dashboard_category']
                post.relevance_score = analysis['relevance_score']
                post.microchip_products = analysis.get('microchip_products_str', '')
                post.competitors_mentioned = analysis.get('competitors_mentioned_str', '')
                
                session.commit()
                
                logger.info(f"  → Category: {analysis['dashboard_category']}, "
                          f"Score: {analysis['relevance_score']:.0f}")
                
                # Rate limiting to avoid overwhelming Ollama
                if quick_category != 'none':
                    time.sleep(2)  # Wait 2 seconds between AI analyses
                
            except Exception as e:
                logger.error(f"Error analyzing post {post.id}: {e}")
                continue
        
        # Print summary
        logger.info("\n" + "="*60)
        logger.info("ANALYSIS COMPLETE")
        logger.info("="*60)
        
        # Get statistics
        stats = {
            'microchip': session.query(Post).filter_by(dashboard_category='microchip').count(),
            'competitor': session.query(Post).filter_by(dashboard_category='competitor').count(),
            'both': session.query(Post).filter_by(dashboard_category='both').count(),
            'none': session.query(Post).filter_by(dashboard_category='none').count(),
            'unanalyzed': session.query(Post).filter(Post.dashboard_category.is_(None)).count()
        }
        
        logger.info(f"Microchip posts: {stats['microchip']}")
        logger.info(f"Competitor posts: {stats['competitor']}")
        logger.info(f"Both dashboards: {stats['both']}")
        logger.info(f"Irrelevant posts: {stats['none']}")
        logger.info(f"Still unanalyzed: {stats['unanalyzed']}")

if __name__ == "__main__":
    import argparse
    
    parser = argparse.ArgumentParser(description="Analyze post relevance for dashboard categorization")
    parser.add_argument("--limit", type=int, help="Limit number of posts to analyze")
    parser.add_argument("--force", action="store_true", help="Re-analyze posts with existing categories")
    
    args = parser.parse_args()
    
    analyze_posts(limit=args.limit, force_reanalyze=args.force)