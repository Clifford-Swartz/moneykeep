#!/usr/bin/env python3
"""
Fix sentiment scores using Ollama for better context-aware analysis.
"""

import sys
from pathlib import Path
from datetime import datetime
import json
sys.path.insert(0, str(Path(__file__).parent))

from src.database.database import get_session
from src.database.models import Post
from src.ai.ollama_analyzer import OllamaAnalyzer
from src.utils.logger import get_logger

logger = get_logger(__name__)

def fix_sentiment_with_ollama(update_existing=False):
    """
    Analyze sentiment using Ollama for more accurate results.
    
    Args:
        update_existing: If True, update all posts. If False, only update NULL sentiments.
    """
    
    analyzer = OllamaAnalyzer()
    
    with get_session() as session:
        # Find posts to analyze
        if update_existing:
            posts_to_analyze = session.query(Post).all()
            print(f"Analyzing ALL {len(posts_to_analyze)} posts with Ollama...")
        else:
            posts_to_analyze = session.query(Post).filter(
                Post.sentiment_score.is_(None)
            ).all()
            print(f"Found {len(posts_to_analyze)} posts with missing sentiment scores")
        
        if not posts_to_analyze:
            print("No posts need sentiment analysis")
            return
        
        # Analyze each post
        fixed_count = 0
        failed_count = 0
        
        for i, post in enumerate(posts_to_analyze, 1):
            try:
                # Combine title and content for analysis
                text_to_analyze = ""
                if post.title:
                    text_to_analyze = f"Title: {post.title}\n"
                if post.content:
                    # Clean up content - remove metadata lines if present
                    content_lines = post.content.split('\n')
                    cleaned_content = []
                    for line in content_lines:
                        # Skip metadata lines from forum posts
                        if not any(marker in line for marker in ['Posted By:', 'Last Comment Date:', 'Views:', 'Comments:', 'Ranking:', 'Go To ...']):
                            cleaned_content.append(line)
                    # Use first 2000 chars of cleaned content for better context
                    text_to_analyze += "Content: " + " ".join(cleaned_content)[:2000]
                
                if not text_to_analyze.strip():
                    print(f"  [{i}/{len(posts_to_analyze)}] Post {post.id}: No text to analyze")
                    failed_count += 1
                    continue
                
                print(f"  [{i}/{len(posts_to_analyze)}] Analyzing post {post.id}: {post.title[:50] if post.title else 'No title'}...")
                
                # Perform sentiment analysis using Ollama
                prompt = f"""Analyze the sentiment of this forum post.
                Provide a sentiment score from 0 to 100 where:
                - 0-20 = very negative
                - 21-40 = negative
                - 41-60 = neutral
                - 61-80 = positive
                - 81-100 = very positive

                Consider the context - this is from a technical forum about microcontrollers and electronics.

                {text_to_analyze}

                Respond with ONLY a JSON object in this exact format:
                {{"score": 50, "label": "neutral", "reasoning": "brief explanation"}}

                Where:
                - score is an integer from 0 to 100
                - label is one of: positive, negative, neutral"""
                
                result = analyzer._query_ollama(prompt)
                
                if result:
                    try:
                        # Parse the JSON response
                        response_text = result
                        # Find JSON in the response (in case there's extra text)
                        import re
                        json_match = re.search(r'\{.*\}', response_text, re.DOTALL)
                        if json_match:
                            sentiment_data = json.loads(json_match.group())
                            
                            if 'score' in sentiment_data:
                                # Update post with sentiment score
                                post.sentiment_score = float(sentiment_data['score'])
                                post.sentiment_label = sentiment_data.get('label', 'neutral')
                                
                                fixed_count += 1
                                print(f"    [OK] Sentiment: {post.sentiment_score:.3f} ({post.sentiment_label}) - {sentiment_data.get('reasoning', '')[:100]}")
                                logger.info(f"Updated post {post.id} with Ollama sentiment score {post.sentiment_score:.3f}")
                            else:
                                print(f"    [X] No score in response")
                                failed_count += 1
                        else:
                            print(f"    [X] Could not parse JSON from response: {response_text[:100]}")
                            failed_count += 1
                    except (json.JSONDecodeError, ValueError) as e:
                        print(f"    [X] JSON parsing error: {e}")
                        failed_count += 1
                else:
                    print(f"    [X] No response from Ollama")
                    failed_count += 1
                    
                # Commit every 5 posts to avoid losing progress
                if fixed_count > 0 and fixed_count % 5 == 0:
                    session.commit()
                    print(f"    (Saved progress: {fixed_count} posts updated)")
                    
            except Exception as e:
                print(f"    [X] Error: {str(e)}")
                logger.error(f"Error analyzing post {post.id}: {e}")
                failed_count += 1
                continue
        
        # Final commit
        if fixed_count > 0:
            session.commit()
            print(f"\n[SUCCESS] Successfully updated {fixed_count} posts with Ollama sentiment scores")
            logger.info(f"Successfully updated {fixed_count} posts with Ollama sentiment scores")
        
        if failed_count > 0:
            print(f"[WARNING] Failed to analyze {failed_count} posts")
            logger.warning(f"Failed to analyze {failed_count} posts")

if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description='Fix sentiment scores using Ollama')
    parser.add_argument('--update-all', action='store_true', 
                        help='Update all posts, not just those with NULL sentiment')
    parser.add_argument('--limit', type=int, 
                        help='Limit number of posts to process')
    args = parser.parse_args()
    
    print("Using Ollama for intelligent sentiment analysis...")
    print("=" * 60)
    
    # Check if Ollama is running
    try:
        analyzer = OllamaAnalyzer()
        # Test with a simple prompt
        test_result = analyzer._query_ollama("Say 'hello'")
        if not test_result:
            print("[ERROR] Ollama is not responding! Please start it with: ollama serve")
            sys.exit(1)
        print("[OK] Ollama is running\n")
    except Exception as e:
        print(f"[ERROR] Could not connect to Ollama: {e}")
        print("Please start Ollama with: ollama serve")
        sys.exit(1)
    
    fix_sentiment_with_ollama(update_existing=args.update_all)
    print("\n[DONE] Sentiment analysis complete!")