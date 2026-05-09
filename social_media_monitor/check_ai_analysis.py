#!/usr/bin/env python3
"""Check AI analysis results in the database."""

from src.database.database import get_session
from src.database.models import AnalysisResult, Post
import json

with get_session() as session:
    # Count total analyses
    total_analyses = session.query(AnalysisResult).count()
    print(f"Total AI analyses in database: {total_analyses}")
    
    # Get unique analysis types
    analysis_types = session.query(AnalysisResult.analysis_type).distinct().all()
    print(f"\nAnalysis types found: {[t[0] for t in analysis_types]}")
    
    # Get some sample analyses
    print("\n" + "=" * 60)
    print("SAMPLE AI ANALYSES")
    print("=" * 60)
    
    samples = session.query(AnalysisResult).limit(5).all()
    
    for analysis in samples:
        post = session.query(Post).filter_by(id=analysis.post_id).first()
        print(f"\nPost: {post.title[:60] if post else 'Unknown'}...")
        print(f"  Analysis Type: {analysis.analysis_type}")
        print(f"  Confidence Score: {analysis.confidence_score}")
        print(f"  Analyzed At: {analysis.analyzed_at}")
        
        # Parse result data
        if analysis.result_data:
            try:
                # result_data might already be a dict or a JSON string
                if isinstance(analysis.result_data, str):
                    data = json.loads(analysis.result_data)
                else:
                    data = analysis.result_data
                
                if analysis.analysis_type == 'ai_summary':
                    print(f"  Main Issue: {data.get('main_issue', 'N/A')}")
                    print(f"  Summary: {data.get('summary', 'N/A')[:100]}...")
                    print(f"  Products: {', '.join(data.get('products_mentioned', []))}")
                    print(f"  Keywords: {', '.join(data.get('keywords', []))}")
                    print(f"  Sentiment: {data.get('sentiment', 'N/A')}")
                    print(f"  Solution Status: {data.get('solution_status', 'N/A')}")
                elif analysis.analysis_type == 'keyword':
                    print(f"  Matched Keywords: {', '.join(data.get('matched_keywords', []))}")
                else:
                    print(f"  Data: {str(data)[:200]}...")
            except Exception as e:
                print(f"  Error parsing data: {e}")
    
    # Count posts with and without AI analysis
    posts_with_analysis = session.query(AnalysisResult.post_id).distinct().count()
    total_posts = session.query(Post).count()
    print("\n" + "=" * 60)
    print(f"Posts with AI analysis: {posts_with_analysis}/{total_posts}")