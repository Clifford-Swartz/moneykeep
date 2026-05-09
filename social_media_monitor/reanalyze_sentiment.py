#!/usr/bin/env python3
"""Re-analyze sentiment for all posts in the database."""

import sys
from pathlib import Path
sys.path.append(str(Path(__file__).parent))

from src.database.database import get_session
from src.database.models import Post
from src.analyzers.content_processor import ContentProcessor
from sqlalchemy import func
from datetime import datetime

def reanalyze_all_posts():
    """Re-analyze sentiment for all posts."""
    processor = ContentProcessor()
    
    with get_session() as session:
        try:
            # Count total posts
            total_posts = session.query(func.count(Post.id)).scalar()
            print(f"\n{'='*80}")
            print(f"Starting sentiment re-analysis for {total_posts} posts")
            print(f"{'='*80}\n")
            
            # Get all posts
            posts = session.query(Post).all()
            
            # Track statistics
            stats = {
                'positive': 0,
                'neutral': 0,
                'negative': 0,
                'no_content': 0,
                'total_score': 0,
                'analyzed': 0
            }
            
            print("Processing posts...")
            for i, post in enumerate(posts, 1):
                # Show progress every 10 posts
                if i % 10 == 0 or i == 1:
                    print(f"  Processing post {i}/{total_posts} ({i*100//total_posts}%)")
                
                # Skip posts without content
                if not post.content and not post.title:
                    stats['no_content'] += 1
                    continue
                
                # Analyze sentiment
                text_to_analyze = f"{post.title}\n{post.content}" if post.content else post.title
                sentiment_result = processor.analyze_sentiment(text_to_analyze)
                
                # Update post
                post.sentiment_score = sentiment_result['score']
                post.sentiment_label = sentiment_result['label']
                
                # Update statistics
                stats[sentiment_result['label']] += 1
                stats['total_score'] += sentiment_result['score']
                stats['analyzed'] += 1
                
                # Commit every 50 posts to avoid memory issues
                if i % 50 == 0:
                    session.commit()
            
            # Final commit
            session.commit()
            
            # Calculate average score
            avg_score = stats['total_score'] / stats['analyzed'] if stats['analyzed'] > 0 else 0
            
            # Display results
            print(f"\n{'='*80}")
            print(f"Sentiment Analysis Complete!")
            print(f"{'='*80}\n")
            
            print("Results Summary:")
            print(f"  Total posts processed: {total_posts}")
            print(f"  Posts analyzed: {stats['analyzed']}")
            print(f"  Posts without content: {stats['no_content']}")
            print()
            
            print("Sentiment Distribution:")
            if stats['analyzed'] > 0:
                print(f"  Positive: {stats['positive']} ({stats['positive']*100//stats['analyzed']}%)")
                print(f"  Neutral:  {stats['neutral']} ({stats['neutral']*100//stats['analyzed']}%)")
                print(f"  Negative: {stats['negative']} ({stats['negative']*100//stats['analyzed']}%)")
                print()
                print(f"  Average sentiment score: {avg_score:.1f}/100")
                
                # Interpret average
                if avg_score >= 60:
                    avg_interpretation = "Positive overall"
                elif avg_score >= 40:
                    avg_interpretation = "Neutral overall"
                else:
                    avg_interpretation = "Negative overall"
                print(f"  Overall sentiment: {avg_interpretation}")
            
            print(f"\n{'='*80}")
            print("All posts have been updated with sentiment scores!")
            print("You can now view the sentiment scores in the web UI.")
            print(f"{'='*80}\n")
            
        except Exception as e:
            print(f"\nError during analysis: {str(e)}")
            import traceback
            traceback.print_exc()
            session.rollback()
            return False
    
    return True

if __name__ == "__main__":
    success = reanalyze_all_posts()
    sys.exit(0 if success else 1)