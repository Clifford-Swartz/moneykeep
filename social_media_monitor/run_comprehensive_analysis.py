#!/usr/bin/env python3
"""
Run comprehensive analysis on recent Microchip Forum posts.
Simplified version that works correctly.
"""

import sys
sys.path.insert(0, '.')

from src.database.database import get_session
from src.database.models import Post, Platform
from src.ai.comprehensive_analyzer import ComprehensiveOllamaAnalyzer
from datetime import datetime, timedelta
import json

def main():
    """Run comprehensive analysis on recent posts."""
    print("\n" + "="*80)
    print("Comprehensive Analysis for Recent Posts")
    print("="*80 + "\n")

    # Initialize analyzer with smaller model for better performance
    analyzer = ComprehensiveOllamaAnalyzer(model_name="llama3.2:3b")

    if not analyzer.available:
        print("[ERROR] Ollama is not available. Please ensure Ollama is running.")
        return

    print("[OK] Ollama is available and ready for analysis")
    print(f"   Using model: {analyzer.model_name} for comprehensive analysis")
    print()

    print("Opening database session...")
    with get_session() as db:
        # Get recent posts without sentiment analysis
        recent_time = datetime.now() - timedelta(hours=24)

        print(f"Building query for posts after {recent_time}...")
        query = db.query(Post).filter(
            Post.scraped_at >= recent_time,
            Post.sentiment_label.is_(None)
        ).limit(20)

        print("Executing query...")
        posts = query.all()  # Limit to 20 posts for testing
        print(f"Query completed. Found {len(posts)} posts")

        if not posts:
            print("No unanalyzed posts found from the last 24 hours")
            return

        print(f"Found {len(posts)} posts to analyze\n")
        print("-" * 80)

        # Analyze each post
        analyzed_count = 0
        failed_count = 0

        for i, post in enumerate(posts, 1):
            print(f"\n[{i}/{len(posts)}] Post ID {post.id}: {post.title[:60]}...")

            try:
                # Perform comprehensive analysis
                analysis = analyzer.analyze_full_post(
                    title=post.title,
                    content=post.content
                )

                if analysis:
                    # Update post with analysis results
                    post.sentiment_label = analysis.get('sentiment', 'neutral')

                    # Store sentiment score as 0-100 (frontend expects this)
                    sentiment_score = analysis.get('sentiment_score', 50)
                    post.sentiment_score = sentiment_score

                    # Set dashboard category
                    post.dashboard_category = 'microchip'

                    # Store other metadata if columns exist
                    if hasattr(post, 'relevance_score'):
                        post.relevance_score = 0.8  # High relevance for Microchip Forum posts

                    if hasattr(post, 'main_issue') and 'main_issue' in analysis:
                        post.main_issue = analysis['main_issue']

                    if hasattr(post, 'microchip_products') and 'products' in analysis:
                        # Filter for Microchip products
                        microchip_products = [p for p in analysis['products']
                                             if any(x in p.upper() for x in
                                                   ['PIC', 'MPLAB', 'ATMEL', 'AVR', 'SAM', 'DSPIC'])]
                        if microchip_products:
                            post.microchip_products = ', '.join(microchip_products)

                    # Commit after each post
                    db.commit()
                    analyzed_count += 1

                    # Print analysis summary
                    print(f"  [SUCCESS] Analysis complete:")
                    print(f"     Sentiment: {analysis['sentiment']} ({analysis.get('sentiment_score', 'N/A')})")
                    print(f"     Category: {analysis.get('category', 'unknown')}")
                    print(f"     Problem Type: {analysis.get('problem_type', 'unknown')}")
                    print(f"     Main Issue: {analysis.get('main_issue', 'N/A')[:80]}...")
                    if analysis.get('products'):
                        print(f"     Products: {', '.join(analysis['products'][:5])}")
                    if analysis.get('technical_areas'):
                        print(f"     Tech Areas: {', '.join(analysis['technical_areas'])}")
                else:
                    print("  [WARNING] Analysis returned no data")
                    failed_count += 1

            except Exception as e:
                print(f"  [ERROR] {str(e)[:100]}")
                failed_count += 1
                continue

        # Print final summary
        print("\n" + "="*80)
        print("Analysis Complete!")
        print("="*80)
        print(f"[SUCCESS] Analyzed: {analyzed_count} posts")
        if failed_count > 0:
            print(f"[FAILED] Failed: {failed_count} posts")
        print(f"[TOTAL] Processed: {len(posts)} posts")
        print("\nPosts have been updated with comprehensive analysis data.")
        print("Check your dashboard at http://localhost:8000 to see the results!")

if __name__ == "__main__":
    main()