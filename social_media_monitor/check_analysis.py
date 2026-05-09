#!/usr/bin/env python3
"""Check comprehensive analysis results."""

import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))

from src.database.database import get_session
from src.database.models import AnalysisResult, Post
import json

with get_session() as session:
    # Get a recent comprehensive analysis
    analysis = session.query(AnalysisResult).filter_by(
        analysis_type="ai_comprehensive"
    ).order_by(AnalysisResult.analyzed_at.desc()).first()
    
    if analysis:
        post = session.query(Post).filter_by(id=analysis.post_id).first()
        print(f"Post ID: {analysis.post_id}")
        print(f"Title: {post.title if post else 'N/A'}")
        print(f"Analysis Type: {analysis.analysis_type}")
        print(f"Confidence: {analysis.confidence_score}")
        print("\nAnalysis Results:")
        print(json.dumps(analysis.result_data, indent=2))
    else:
        print("No comprehensive analysis found")