#!/usr/bin/env python3
"""Save comprehensive analysis results to the AnalysisResult table - simplified version."""

import sys
sys.path.insert(0, '.')

from src.database.database import get_session
from src.database.models import Post, Platform, AnalysisResult
from src.ai.comprehensive_analyzer import ComprehensiveOllamaAnalyzer
from datetime import datetime, timezone

def save_analysis_result(db, post, analysis_data):
    """Save or update analysis result for a post."""
    # Check if we already have a comprehensive analysis for this post
    existing = db.query(AnalysisResult).filter(
        AnalysisResult.post_id == post.id,
        AnalysisResult.analysis_type == 'ai_comprehensive'
    ).first()

    if existing:
        # Update existing analysis
        existing.result_data = analysis_data
        existing.confidence_score = analysis_data.get('sentiment_score', 50) / 100
        existing.analyzed_at = datetime.now(timezone.utc)
        print(f"    -> Updated existing analysis")
    else:
        # Create new analysis result
        analysis_result = AnalysisResult(
            post_id=post.id,
            analysis_type='ai_comprehensive',
            result_data=analysis_data,
            confidence_score=analysis_data.get('sentiment_score', 50) / 100,
            analyzed_at=datetime.now(timezone.utc)
        )
        db.add(analysis_result)
        print(f"    -> Created new analysis")

    # Also update sentiment fields on Post for backward compatibility
    post.sentiment_score = analysis_data.get('sentiment_score', 50)
    post.sentiment_label = analysis_data.get('sentiment', 'neutral')

def main():
    """Run comprehensive analysis and save to AnalysisResult table."""
    print("Starting comprehensive analysis script...")

    with get_session() as db:
        print("Database session opened")

        # Get NXP platform posts
        nxp_platform = db.query(Platform).filter(Platform.name == 'NXP Community').first()
        if not nxp_platform:
            print("NXP platform not found")
            return

        print(f"NXP platform found: ID={nxp_platform.id}")

        # Get posts that need analysis
        posts = db.query(Post).filter(Post.platform_id == nxp_platform.id).all()
        print(f"Found {len(posts)} NXP posts to analyze")

        analyzer = ComprehensiveOllamaAnalyzer('gpt-oss:20b')
        print(f"Ollama available: {analyzer.available}")

        if not analyzer.available:
            print("Ollama not available")
            return

        for i, post in enumerate(posts, 1):
            try:
                title = post.title[:60] if post.title else "No title"
                print(f"\n[{i}/{len(posts)}] Analyzing: {title}...")

                # Get comments for this post - using simpler structure
                comments_data = []
                if post.comments:
                    for comment in post.comments[:5]:
                        try:
                            comments_data.append({
                                'author': comment.author.username if comment.author else 'Unknown',
                                'content': comment.content[:500] if comment.content else ''
                            })
                        except:
                            pass

                # Run comprehensive analysis
                result = analyzer.analyze_full_post(
                    title=post.title,
                    content=post.content,
                    comments=comments_data if comments_data else None
                )

                # Save to AnalysisResult table
                save_analysis_result(db, post, result)

                # Commit after each post
                db.commit()

                # Display results
                print(f"  -> Saved analysis:")
                print(f"    Sentiment: {result.get('sentiment')} ({result.get('sentiment_score')}/100)")
                print(f"    Category: {result.get('category')}")
                print(f"    Status: {result.get('status')}")

            except Exception as e:
                print(f"  -> Error: {e}")
                continue

        print(f"\n=== Analysis complete for {len(posts)} posts ===")

if __name__ == "__main__":
    main()