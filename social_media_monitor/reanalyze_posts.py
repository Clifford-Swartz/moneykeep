#!/usr/bin/env python3
"""
Re-analyze posts that now have content using Ollama AI.
"""

import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))

from src.database.database import get_session
from src.database.models import Post, Comment, AnalysisResult
from src.ai.ollama_analyzer import OllamaAnalyzer
from src.utils.logger import get_logger
import json
from datetime import datetime

logger = get_logger(__name__)

def reanalyze_posts_with_content():
    """Re-analyze posts that have content but poor AI analysis."""
    
    # Initialize analyzer
    analyzer = OllamaAnalyzer()
    
    with get_session() as session:
        # Find posts that have content and check their analysis
        posts_with_content = session.query(Post).filter(
            Post.content.isnot(None),
            Post.content != ''
        ).all()
        
        logger.info(f"Found {len(posts_with_content)} posts with content")
        
        analyzed_count = 0
        improved_count = 0
        
        for post in posts_with_content:
            try:
                # Check current analysis in analysis_results table
                analysis_result = session.query(AnalysisResult).filter_by(
                    post_id=post.id,
                    analysis_type='ai_summary'
                ).first()
                
                current_analysis = None
                if analysis_result:
                    try:
                        current_analysis = json.loads(analysis_result.result_data)
                    except:
                        pass
                
                # Re-analyze if analysis is poor or missing
                needs_reanalysis = False
                if not current_analysis:
                    needs_reanalysis = True
                    logger.info(f"Post {post.id} has no analysis")
                elif current_analysis.get('analyzer_model') == 'keyword-based':
                    needs_reanalysis = True
                    logger.info(f"Post {post.id} has keyword-based analysis (not AI): {post.title[:50]}...")
                elif current_analysis.get('main_issue', '').strip() == post.title.strip():
                    needs_reanalysis = True
                    logger.info(f"Post {post.id} has title as main_issue: {post.title[:50]}...")
                
                if needs_reanalysis:
                    # Get comments for context
                    comments = session.query(Comment).filter_by(post_id=post.id).limit(10).all()
                    
                    # Prepare post data for analysis
                    post_data = {
                        'title': post.title,
                        'content': post.content[:5000],  # Limit content size
                        'comments': [
                            {
                                'author': comment.author.username if comment.author else 'Unknown',
                                'content': comment.content[:500] if comment.content else ''
                            }
                            for comment in comments
                        ]
                    }
                    
                    # Analyze with Ollama
                    logger.info(f"Re-analyzing post {post.id}: {post.title[:60]}...")
                    analysis = analyzer.analyze_post(post_data)
                    
                    if analysis and analysis.get('summary') != 'Analysis unavailable':
                        # Update or create analysis result
                        if analysis_result:
                            # Update existing
                            analysis_result.result_data = json.dumps(analysis)
                            analysis_result.analyzed_at = datetime.utcnow()
                            analysis_result.confidence_score = 0.8  # Higher confidence with AI
                        else:
                            # Create new
                            analysis_result = AnalysisResult(
                                post_id=post.id,
                                analysis_type='ai_summary',
                                result_data=json.dumps(analysis),
                                confidence_score=0.8,
                                analyzed_at=datetime.utcnow()
                            )
                            session.add(analysis_result)
                        
                        session.commit()
                        improved_count += 1
                        logger.info(f"Updated analysis for post {post.id}")
                        logger.info(f"New summary: {analysis.get('summary', '')[:100]}...")
                    else:
                        logger.warning(f"Failed to get better analysis for post {post.id}")
                    
                    analyzed_count += 1
                    
                    # Log progress every 10 posts
                    if analyzed_count % 10 == 0:
                        logger.info(f"Progress: {analyzed_count} posts analyzed, {improved_count} improved")
                    
            except Exception as e:
                logger.error(f"Error analyzing post {post.id}: {e}")
                continue
        
        logger.info(f"Re-analysis complete. Analyzed: {analyzed_count}, Improved: {improved_count}")

if __name__ == "__main__":
    reanalyze_posts_with_content()