#!/usr/bin/env python3
"""
Automatic AI analysis for newly scraped posts.
Runs analysis on posts that haven't been analyzed yet.
"""

import sys
import time
from datetime import datetime, timedelta
from typing import Optional
import logging
from pathlib import Path

# Add parent directory to path
sys.path.insert(0, str(Path(__file__).parent.parent.parent))

from src.database.database import get_session
from src.database.models import Post, AnalysisResult, Comment
from src.ai.simple_analyzer import SimpleOllamaAnalyzer
from src.ai.comprehensive_analyzer import ComprehensiveOllamaAnalyzer

logger = logging.getLogger(__name__)

class AutoAnalyzer:
    """Automatically analyze posts with AI."""
    
    def __init__(self, use_comprehensive: bool = True):
        """Initialize auto analyzer."""
        self.use_comprehensive = use_comprehensive
        if use_comprehensive:
            self.analyzer = ComprehensiveOllamaAnalyzer()
        else:
            self.analyzer = SimpleOllamaAnalyzer()
        
    def analyze_unanalyzed_posts(self, limit: int = 10) -> int:
        """
        Analyze posts that haven't been analyzed yet.
        
        Args:
            limit: Maximum number of posts to analyze
            
        Returns:
            Number of posts analyzed
        """
        if not self.analyzer.available:
            logger.warning("Ollama not available - skipping auto analysis")
            return 0
        
        analyzed_count = 0
        
        with get_session() as session:
            # Find posts without analysis
            posts = session.query(Post).outerjoin(
                AnalysisResult, 
                Post.id == AnalysisResult.post_id
            ).filter(
                AnalysisResult.id == None  # Posts without analysis
            ).order_by(
                Post.posted_at.desc()
            ).limit(limit).all()
            
            logger.info(f"Found {len(posts)} posts to analyze")
            
            for post in posts:
                try:
                    if self.use_comprehensive:
                        # Get post comments for comprehensive analysis
                        comments_data = []
                        comments = session.query(Comment).filter_by(post_id=post.id).limit(10).all()
                        for comment in comments:
                            comments_data.append({
                                'author': comment.author.username if comment.author else 'Unknown',
                                'content': comment.content
                            })
                        
                        # Comprehensive analysis including content and comments
                        analysis_result = self.analyzer.analyze_full_post(
                            title=post.title,
                            content=post.content,
                            comments=comments_data
                        )
                        
                        # Store comprehensive analysis result
                        analysis = AnalysisResult(
                            post_id=post.id,
                            analysis_type="ai_comprehensive",
                            result_data=analysis_result,
                            confidence_score=0.85 if analysis_result.get('analyzer_model') != 'unavailable' else 0.5,
                            analyzed_at=datetime.utcnow()
                        )
                    else:
                        # Simple analysis (title only)
                        category = self.analyzer.categorize_post(post.title)
                        sentiment = self.analyzer.analyze_sentiment(post.title)
                        products = self.analyzer.extract_products(post.title)
                        
                        analysis = AnalysisResult(
                            post_id=post.id,
                            analysis_type="ai_simple",
                            result_data={
                                "sentiment": sentiment,
                                "category": category.get("category", "general"),
                                "problem_type": category.get("type", "discussion"),
                                "priority": category.get("priority", "normal"),
                                "products": products,
                                "analyzer_model": "gpt-oss:20b"
                            },
                            confidence_score=0.7,
                            analyzed_at=datetime.utcnow()
                        )
                    
                    session.add(analysis)
                    session.commit()
                    
                    analyzed_count += 1
                    logger.info(f"Analyzed post {post.id}: {post.title[:50]}...")
                    
                    # Small delay to not overload Ollama
                    time.sleep(0.5)
                    
                except Exception as e:
                    logger.error(f"Error analyzing post {post.id}: {e}")
                    session.rollback()
                    continue
        
        return analyzed_count
    
    def analyze_recent_posts(self, hours: int = 24) -> int:
        """
        Analyze posts from the last N hours.
        
        Args:
            hours: Number of hours to look back
            
        Returns:
            Number of posts analyzed
        """
        if not self.analyzer.available:
            return 0
        
        since_date = datetime.utcnow() - timedelta(hours=hours)
        analyzed_count = 0
        
        with get_session() as session:
            # Find recent posts without analysis
            posts = session.query(Post).outerjoin(
                AnalysisResult,
                Post.id == AnalysisResult.post_id
            ).filter(
                Post.posted_at >= since_date,
                AnalysisResult.id == None
            ).all()
            
            for post in posts:
                try:
                    # Quick analysis
                    sentiment = self.analyzer.analyze_sentiment(post.title)
                    products = self.analyzer.extract_products(post.title)
                    
                    analysis = AnalysisResult(
                        post_id=post.id,
                        analysis_type="ai_quick",
                        result_data={
                            "sentiment": sentiment,
                            "products": products
                        },
                        confidence_score=0.7,
                        analyzed_at=datetime.utcnow()
                    )
                    
                    session.add(analysis)
                    analyzed_count += 1
                    
                except Exception as e:
                    logger.error(f"Error in quick analysis: {e}")
            
            session.commit()
        
        return analyzed_count
    
    def run_continuous(self, interval_seconds: int = 300):
        """
        Run continuous analysis loop.
        
        Args:
            interval_seconds: Seconds between analysis runs
        """
        logger.info(f"Starting continuous AI analysis (interval: {interval_seconds}s)")
        
        while True:
            try:
                # Analyze unanalyzed posts
                count = self.analyze_unanalyzed_posts(limit=20)
                if count > 0:
                    logger.info(f"Analyzed {count} posts")
                
                # Wait before next run
                time.sleep(interval_seconds)
                
            except KeyboardInterrupt:
                logger.info("Stopping continuous analysis")
                break
            except Exception as e:
                logger.error(f"Error in continuous analysis: {e}")
                time.sleep(interval_seconds)


def integrate_with_scraper(scraper_class):
    """
    Decorator to add automatic AI analysis to a scraper.
    
    Usage:
        @integrate_with_scraper
        class MyScraper:
            def save_topic_to_database(self, topic_data):
                # ... existing code ...
    """
    original_save = scraper_class.save_topic_to_database
    
    def save_with_analysis(self, topic_data):
        # Call original save method
        post_id = original_save(self, topic_data)
        
        if post_id:
            # Try to analyze the post
            try:
                analyzer = SimpleOllamaAnalyzer()
                if analyzer.available:
                    sentiment = analyzer.analyze_sentiment(topic_data.get('title', ''))
                    products = analyzer.extract_products(topic_data.get('title', ''))
                    
                    with get_session() as session:
                        # Check if analysis already exists
                        existing = session.query(AnalysisResult).filter_by(
                            post_id=post_id
                        ).first()
                        
                        if not existing:
                            analysis = AnalysisResult(
                                post_id=post_id,
                                analysis_type="ai_auto",
                                result_data={
                                    "sentiment": sentiment,
                                    "products": products
                                },
                                confidence_score=0.7,
                                analyzed_at=datetime.utcnow()
                            )
                            session.add(analysis)
                            session.commit()
                            logger.debug(f"Auto-analyzed post {post_id}")
            except Exception as e:
                logger.error(f"Auto-analysis failed for post {post_id}: {e}")
        
        return post_id
    
    scraper_class.save_topic_to_database = save_with_analysis
    return scraper_class


def main():
    """Run standalone auto analyzer."""
    import argparse
    
    parser = argparse.ArgumentParser(description='Auto AI Analyzer')
    parser.add_argument('--once', action='store_true', help='Run once and exit')
    parser.add_argument('--limit', type=int, default=20, help='Posts to analyze per run')
    parser.add_argument('--interval', type=int, default=300, help='Seconds between runs')
    args = parser.parse_args()
    
    analyzer = AutoAnalyzer()
    
    if args.once:
        # Run once
        count = analyzer.analyze_unanalyzed_posts(limit=args.limit)
        print(f"Analyzed {count} posts")
    else:
        # Run continuously
        analyzer.run_continuous(interval_seconds=args.interval)


if __name__ == "__main__":
    main()