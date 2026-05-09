#!/usr/bin/env python3
"""
Analyze recently scraped Microchip Forum posts with comprehensive analysis.
"""

import sys
import io
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')
sys.path.insert(0, '.')

from src.database.database import get_session
from src.database.models import Post, Platform, AnalysisResult
from src.ai.comprehensive_analyzer import ComprehensiveOllamaAnalyzer
from datetime import datetime, timezone, timedelta
import json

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
        existing.confidence_score = analysis_data.get('confidence', 0.7)
        existing.analyzed_at = datetime.now(timezone.utc)
        print(f"  Updated existing analysis for post {post.id}")
    else:
        # Create new analysis result
        analysis_result = AnalysisResult(
            post_id=post.id,
            analysis_type='ai_comprehensive',
            result_data=analysis_data,
            confidence_score=analysis_data.get('confidence', 0.7),
            analyzed_at=datetime.now(timezone.utc)
        )
        db.add(analysis_result)
        print(f"  Created new analysis for post {post.id}")

    # Update Post fields for backward compatibility
    if 'sentiment' in analysis_data:
        sentiment = analysis_data['sentiment'].lower()
        if sentiment == 'positive':
            post.sentiment_score = 0.7
            post.sentiment_label = 'positive'
        elif sentiment == 'negative':
            post.sentiment_score = -0.7
            post.sentiment_label = 'negative'
        else:
            post.sentiment_score = 0
            post.sentiment_label = 'neutral'

    # Update dashboard category
    post.dashboard_category = 'microchip'

    # Update competitors mentioned
    if 'competitors' in analysis_data and analysis_data['competitors']:
        post.competitors_mentioned = ', '.join(analysis_data['competitors'])

    # Update Microchip products
    if 'microchip_products' in analysis_data and analysis_data['microchip_products']:
        post.microchip_products = ', '.join(analysis_data['microchip_products'])

    # Update relevance score
    if 'relevance_score' in analysis_data:
        post.relevance_score = analysis_data['relevance_score']

    # Update main issue
    if hasattr(post, 'main_issue') and 'main_issue' in analysis_data:
        post.main_issue = analysis_data['main_issue']

def main():
    """Run comprehensive analysis on recent Microchip Forum posts."""
    print("\n" + "="*80)
    print("Starting Comprehensive Analysis for Microchip Forum Posts")
    print("="*80 + "\n")

    # Initialize analyzer
    analyzer = ComprehensiveOllamaAnalyzer()

    if not analyzer.available:
        print("❌ Ollama is not available. Please ensure Ollama is running.")
        return

    print(f"✅ Ollama is available and ready for analysis")
    print()

    with get_session() as db:
        # Get Microchip Forum platform
        platform = db.query(Platform).filter(Platform.name == 'Microchip Forum').first()
        if not platform:
            print("❌ Microchip Forum platform not found in database")
            return

        # Get recent posts (last 24 hours) that haven't been analyzed
        recent_time = datetime.now(timezone.utc) - timedelta(hours=24)

        # Query for posts without comprehensive analysis
        posts_query = db.query(Post).filter(
            Post.platform_id == platform.id,
            Post.scraped_at >= recent_time
        ).outerjoin(
            AnalysisResult,
            (AnalysisResult.post_id == Post.id) &
            (AnalysisResult.analysis_type == 'ai_comprehensive')
        ).filter(
            AnalysisResult.id == None  # Posts without comprehensive analysis
        )

        posts = posts_query.all()

        if not posts:
            print(f"No unanalyzed posts found from the last 24 hours")
            # Check if there are any posts at all
            total_recent = db.query(Post).filter(
                Post.platform_id == platform.id,
                Post.scraped_at >= recent_time
            ).count()
            print(f"Total posts from last 24 hours: {total_recent}")
            return

        print(f"Found {len(posts)} posts to analyze\n")

        # Analyze each post
        analyzed = 0
        failed = 0

        for i, post in enumerate(posts, 1):
            print(f"\n[{i}/{len(posts)}] Analyzing post: {post.title[:60]}...")

            # Prepare content for analysis
            content = f"Title: {post.title}\n\n"
            if post.content:
                content += f"Content: {post.content[:2000]}"  # Limit content length

            try:
                # Perform analysis
                analysis = analyzer.analyze_full_post(
                    title=post.title,
                    content=post.content,
                    comments=None  # Could add comment analysis later
                )

                if analysis:
                    # Save analysis result
                    save_analysis_result(db, post, analysis)
                    analyzed += 1

                    # Print summary
                    print(f"  ✅ Sentiment: {analysis.get('sentiment', 'unknown')}")
                    if analysis.get('competitors'):
                        print(f"  🏢 Competitors: {', '.join(analysis['competitors'])}")
                    if analysis.get('microchip_products'):
                        print(f"  🔧 Products: {', '.join(analysis['microchip_products'][:3])}")
                    if analysis.get('main_issue'):
                        print(f"  ❗ Issue: {analysis['main_issue'][:100]}")
                else:
                    print("  ⚠️  Analysis returned no data")
                    failed += 1

            except Exception as e:
                print(f"  ❌ Error analyzing post: {e}")
                failed += 1
                continue

            # Commit after each post to save progress
            if i % 5 == 0:
                db.commit()
                print(f"\n  💾 Saved progress ({i}/{len(posts)} posts)")

        # Final commit
        db.commit()

        # Print summary
        print("\n" + "="*80)
        print("Analysis Complete!")
        print("="*80)
        print(f"✅ Successfully analyzed: {analyzed} posts")
        if failed > 0:
            print(f"❌ Failed to analyze: {failed} posts")
        print(f"📊 Total processed: {len(posts)} posts")

if __name__ == "__main__":
    main()