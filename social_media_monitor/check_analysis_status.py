#!/usr/bin/env python3
"""Check analysis status of posts."""

import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))

from src.database.database import get_session
from src.database.models import Post, AnalysisResult
import json

with get_session() as session:
    # Count posts with content
    total_posts = session.query(Post).filter(
        Post.content.isnot(None),
        Post.content != ''
    ).count()
    
    # Count analyses
    all_analyses = session.query(AnalysisResult).filter_by(
        analysis_type='ai_summary'
    ).all()
    
    total_analyzed = len(all_analyses)
    
    # Count keyword-based analyses that need AI re-analysis
    keyword_based = 0
    for analysis in all_analyses:
        try:
            data = json.loads(analysis.result_data)
            if data.get('analyzer_model') == 'keyword-based':
                keyword_based += 1
        except:
            pass
    
    print("Analysis Status:")
    print(f"Total posts with content: {total_posts}")
    print(f"Total with analysis: {total_analyzed}")
    print(f"Keyword-based (need AI): {keyword_based}")
    print(f"Need initial analysis: {total_posts - total_analyzed}")
    print(f"Ready for AI analysis: {total_posts - total_analyzed + keyword_based}")