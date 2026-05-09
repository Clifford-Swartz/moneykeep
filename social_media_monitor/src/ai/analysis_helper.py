#!/usr/bin/env python3
"""
Helper module for automatic AI analysis integration.
Provides a simple function to analyze posts immediately after saving.
"""

import logging
from typing import Optional
from datetime import datetime

logger = logging.getLogger(__name__)

def analyze_post_if_available(post_id: int, session=None, use_comprehensive: bool = True) -> bool:
    """
    Attempt to analyze a post using Ollama if available.
    
    Args:
        post_id: Database ID of the post to analyze
        session: Optional database session (will create one if not provided)
        use_comprehensive: Whether to use comprehensive analysis (includes content/comments)
        
    Returns:
        True if analysis was performed, False otherwise
    """
    try:
        from src.ai.comprehensive_analyzer import ComprehensiveOllamaAnalyzer
        from src.ai.simple_analyzer import SimpleOllamaAnalyzer
        from src.database.models import Post, AnalysisResult, Comment
        
        # Initialize appropriate analyzer
        if use_comprehensive:
            analyzer = ComprehensiveOllamaAnalyzer()
        else:
            analyzer = SimpleOllamaAnalyzer()
            
        if not analyzer.available:
            logger.debug("Ollama not available, skipping auto-analysis")
            return False
        
        # Handle session
        if session:
            # Use provided session
            return _analyze_with_session(post_id, session, analyzer)
        else:
            # Create new session
            from src.database.database import get_session
            with get_session() as new_session:
                return _analyze_with_session(post_id, new_session, analyzer)
                
    except Exception as e:
        logger.error(f"Error in auto-analysis for post {post_id}: {e}")
        return False

def _analyze_with_session(post_id: int, session, analyzer) -> bool:
    """
    Perform analysis with a given session.
    
    Args:
        post_id: Database ID of the post
        session: Database session
        analyzer: ComprehensiveOllamaAnalyzer or SimpleOllamaAnalyzer instance
        
    Returns:
        True if analysis was performed, False otherwise
    """
    from src.database.models import Post, AnalysisResult, Comment
    from src.ai.comprehensive_analyzer import ComprehensiveOllamaAnalyzer
    
    try:
        # Check if already analyzed
        existing = session.query(AnalysisResult).filter_by(post_id=post_id).first()
        if existing:
            logger.debug(f"Post {post_id} already analyzed")
            return False
        
        # Get the post
        post = session.query(Post).filter_by(id=post_id).first()
        if not post:
            logger.warning(f"Post {post_id} not found")
            return False
        
        # Perform analysis
        logger.debug(f"Analyzing post {post_id}: {post.title[:50]}...")
        
        if isinstance(analyzer, ComprehensiveOllamaAnalyzer):
            # Get comments for comprehensive analysis
            comments_data = []
            comments = session.query(Comment).filter_by(post_id=post.id).limit(10).all()
            for comment in comments:
                comments_data.append({
                    'author': comment.author.username if comment.author else 'Unknown',
                    'content': comment.content
                })
            
            # Comprehensive analysis
            analysis_result = analyzer.analyze_full_post(
                title=post.title,
                content=post.content,
                comments=comments_data
            )
            
            analysis = AnalysisResult(
                post_id=post_id,
                analysis_type="ai_comprehensive",
                result_data=analysis_result,
                confidence_score=0.85 if analysis_result.get('analyzer_model') != 'unavailable' else 0.5,
                analyzed_at=datetime.utcnow()
            )
        else:
            # Simple analysis (title only)
            category = analyzer.categorize_post(post.title)
            sentiment = analyzer.analyze_sentiment(post.title)
            products = analyzer.extract_products(post.title)
            
            analysis = AnalysisResult(
                post_id=post_id,
                analysis_type="ai_simple",
                result_data={
                    "sentiment": sentiment,
                    "category": category.get("category", "general"),
                    "problem_type": category.get("type", "discussion"),
                    "priority": category.get("priority", "normal"),
                    "products": products,
                    "analyzer_model": "gpt-oss:20b"
                },
                confidence_score=0.75,
                analyzed_at=datetime.utcnow()
            )
        
        session.add(analysis)
        session.commit()
        
        logger.info(f"Successfully analyzed post {post_id}")
        return True
        
    except Exception as e:
        logger.error(f"Error analyzing post {post_id}: {e}")
        session.rollback()
        return False