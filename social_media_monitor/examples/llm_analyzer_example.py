#!/usr/bin/env python3
"""
Example usage of the LLM Analyzer with Ollama.

This script demonstrates how to:
1. Connect to Ollama for local LLM inference
2. Analyze posts with specialized prompts
3. Extract structured insights from discussions
4. Generate comprehensive reports
5. Store results in the database

Prerequisites:
1. Install Ollama: https://ollama.ai
2. Pull a model: ollama pull llama2 (or mistral, codellama, etc.)
3. Start Ollama: ollama serve
"""

import sys
import json
from pathlib import Path
from datetime import datetime

# Add parent directory to path for imports
sys.path.append(str(Path(__file__).parent.parent))

from src.analyzers.llm_analyzer import LLMAnalyzer, AnalysisType
from src.database.database import get_session
from src.database.models import Post, Platform
from src.utils.logger import get_logger

logger = get_logger(__name__)

def check_ollama_status():
    """Check if Ollama is running and available."""
    import requests
    
    logger.info("\n=== Checking Ollama Status ===")
    
    try:
        response = requests.get("http://localhost:11434/api/tags")
        if response.status_code == 200:
            models = response.json().get('models', [])
            logger.info(f"Ollama is running with {len(models)} models available:")
            for model in models:
                logger.info(f"  - {model['name']} ({model['size'] / 1e9:.1f}GB)")
            return True
        else:
            logger.error(f"Ollama API returned status {response.status_code}")
            return False
    except Exception as e:
        logger.error(f"Cannot connect to Ollama: {str(e)}")
        logger.info("Please ensure Ollama is installed and running:")
        logger.info("  1. Install: curl -fsSL https://ollama.ai/install.sh | sh")
        logger.info("  2. Start: ollama serve")
        logger.info("  3. Pull model: ollama pull llama2")
        return False

def demonstrate_single_post_analysis():
    """Demonstrate analyzing a single post."""
    logger.info("\n=== Single Post Analysis ===")
    
    # Initialize analyzer with a model
    analyzer = LLMAnalyzer(model="llama2")  # or "mistral", "codellama"
    
    with get_session() as session:
        # Get a recent post with good engagement
        post = session.query(Post)\
            .filter(Post.comment_count > 5)\
            .order_by(Post.score.desc())\
            .first()
        
        if not post:
            logger.warning("No posts with comments found. Run the Reddit scraper first.")
            return
        
        logger.info(f"\nAnalyzing post: {post.title[:80]}...")
        logger.info(f"Score: {post.score}, Comments: {post.comment_count}")
        
        # Perform multiple types of analysis
        analysis_types = [
            AnalysisType.SUMMARY,
            AnalysisType.SENTIMENT,
            AnalysisType.TECHNICAL
        ]
        
        results = analyzer.analyze_post(
            post,
            analysis_types=analysis_types,
            include_comments=True
        )
        
        # Display results
        for analysis_type, response in results.items():
            logger.info(f"\n--- {analysis_type.value.upper()} Analysis ---")
            logger.info(f"Confidence: {response.confidence:.2f}")
            logger.info(f"Processing Time: {response.processing_time:.2f}s")
            
            # Show structured data
            if response.structured_data:
                for key, value in response.structured_data.items():
                    if isinstance(value, list):
                        logger.info(f"{key}: {', '.join(str(v) for v in value[:3])}")
                    elif isinstance(value, dict):
                        logger.info(f"{key}: {json.dumps(value, indent=2)[:200]}")
                    else:
                        logger.info(f"{key}: {value}")

def demonstrate_problem_solution_analysis():
    """Demonstrate problem-solution extraction."""
    logger.info("\n=== Problem-Solution Analysis ===")
    
    analyzer = LLMAnalyzer(model="llama2")
    
    with get_session() as session:
        # Find posts that likely contain problems (questions, issues, help requests)
        problem_keywords = ['help', 'issue', 'problem', 'error', 'fail', 'why', 'how']
        
        posts = []
        for keyword in problem_keywords:
            post = session.query(Post)\
                .filter(Post.title.ilike(f'%{keyword}%'))\
                .filter(Post.comment_count > 3)\
                .first()
            if post:
                posts.append(post)
                if len(posts) >= 3:
                    break
        
        for post in posts:
            logger.info(f"\nAnalyzing: {post.title[:80]}...")
            
            results = analyzer.analyze_post(
                post,
                analysis_types=[AnalysisType.PROBLEM_SOLUTION],
                include_comments=True
            )
            
            if AnalysisType.PROBLEM_SOLUTION in results:
                data = results[AnalysisType.PROBLEM_SOLUTION].structured_data
                
                logger.info(f"Problem: {data.get('problem_statement', 'N/A')}")
                logger.info(f"Category: {data.get('problem_category', 'N/A')}")
                logger.info(f"Resolved: {data.get('resolved', 'Unknown')}")
                
                solutions = data.get('solutions', [])
                if solutions:
                    logger.info("Solutions found:")
                    for sol in solutions[:3]:
                        if isinstance(sol, dict):
                            logger.info(f"  - {sol.get('solution', 'N/A')}")
                            logger.info(f"    Success: {sol.get('success', 'Unknown')}")
                            logger.info(f"    Difficulty: {sol.get('difficulty', 'Unknown')}")
                        else:
                            logger.info(f"  - {sol}")

def demonstrate_business_insights():
    """Demonstrate business insights extraction."""
    logger.info("\n=== Business Insights Analysis ===")
    
    analyzer = LLMAnalyzer(model="llama2")
    
    with get_session() as session:
        # Get recent popular posts
        posts = session.query(Post)\
            .order_by(Post.posted_at.desc())\
            .limit(5)\
            .all()
        
        all_insights = []
        
        for post in posts:
            logger.info(f"\nAnalyzing: {post.title[:60]}...")
            
            results = analyzer.analyze_post(
                post,
                analysis_types=[AnalysisType.BUSINESS_INSIGHTS],
                include_comments=False
            )
            
            if AnalysisType.BUSINESS_INSIGHTS in results:
                data = results[AnalysisType.BUSINESS_INSIGHTS].structured_data
                all_insights.append(data)
                
                # Display insights
                trends = data.get('market_trends', [])
                if trends:
                    logger.info(f"Market Trends: {', '.join(trends[:3])}")
                
                opportunities = data.get('opportunities', [])
                if opportunities:
                    logger.info(f"Opportunities: {', '.join(opportunities[:2])}")
                
                pain_points = data.get('pain_points', [])
                if pain_points:
                    logger.info(f"Pain Points: {', '.join(pain_points[:2])}")
        
        # Aggregate insights
        if all_insights:
            logger.info("\n--- Aggregated Business Insights ---")
            all_opportunities = []
            all_pain_points = []
            all_trends = []
            
            for insight in all_insights:
                all_opportunities.extend(insight.get('opportunities', []))
                all_pain_points.extend(insight.get('pain_points', []))
                all_trends.extend(insight.get('market_trends', []))
            
            # Deduplicate and display
            unique_opportunities = list(set(all_opportunities))[:5]
            unique_pain_points = list(set(all_pain_points))[:5]
            unique_trends = list(set(all_trends))[:5]
            
            if unique_opportunities:
                logger.info("\nTop Business Opportunities:")
                for opp in unique_opportunities:
                    logger.info(f"  • {opp}")
            
            if unique_pain_points:
                logger.info("\nCommon Pain Points:")
                for pain in unique_pain_points:
                    logger.info(f"  • {pain}")
            
            if unique_trends:
                logger.info("\nMarket Trends:")
                for trend in unique_trends:
                    logger.info(f"  • {trend}")

def demonstrate_batch_analysis():
    """Demonstrate batch analysis of multiple posts."""
    logger.info("\n=== Batch Analysis ===")
    
    analyzer = LLMAnalyzer(model="llama2")
    
    # Analyze recent Reddit posts
    results = analyzer.batch_analyze(
        platform_name='Reddit',
        limit=5,
        analysis_types=[
            AnalysisType.SUMMARY,
            AnalysisType.SENTIMENT,
            AnalysisType.TECHNICAL
        ]
    )
    
    logger.info(f"\nBatch Analysis Results:")
    logger.info(f"Posts Analyzed: {results['analyzed']}")
    logger.info(f"Failed: {results['failed']}")
    
    # Display aggregate insights
    insights = results['aggregate_insights']
    
    if insights.get('common_topics'):
        logger.info("\nCommon Topics:")
        for topic in insights['common_topics']:
            logger.info(f"  - {topic['topic']} ({topic['count']} posts)")
    
    if insights.get('overall_sentiment'):
        sentiment = insights['overall_sentiment']
        logger.info(f"\nOverall Sentiment:")
        logger.info(f"  Average Score: {sentiment.get('average', 0):.2f}")
        logger.info(f"  Positive Ratio: {sentiment.get('positive_ratio', 0)*100:.1f}%")
    
    if insights.get('technical_trends'):
        logger.info("\nTechnical Trends:")
        for tech in insights['technical_trends'][:5]:
            logger.info(f"  - {tech['technology']}: {tech['mentions']} mentions")

def demonstrate_trend_analysis():
    """Demonstrate trend analysis."""
    logger.info("\n=== Trend Analysis ===")
    
    analyzer = LLMAnalyzer(model="llama2")
    
    with get_session() as session:
        # Get recent posts
        posts = session.query(Post)\
            .order_by(Post.posted_at.desc())\
            .limit(10)\
            .all()
        
        emerging_tech = []
        hot_topics = []
        
        for post in posts[:5]:  # Limit for demo
            logger.info(f"\nAnalyzing trends in: {post.title[:60]}...")
            
            results = analyzer.analyze_post(
                post,
                analysis_types=[AnalysisType.TREND_ANALYSIS],
                include_comments=False
            )
            
            if AnalysisType.TREND_ANALYSIS in results:
                data = results[AnalysisType.TREND_ANALYSIS].structured_data
                
                emerging_tech.extend(data.get('emerging_tech', []))
                hot_topics.extend(data.get('hot_topics', []))
                
                trend_strength = data.get('trend_strength', 0)
                logger.info(f"Trend Strength: {trend_strength}/10")
        
        # Aggregate trends
        if emerging_tech or hot_topics:
            logger.info("\n--- Aggregated Trends ---")
            
            from collections import Counter
            
            if emerging_tech:
                tech_counts = Counter(emerging_tech)
                logger.info("\nEmerging Technologies:")
                for tech, count in tech_counts.most_common(5):
                    logger.info(f"  • {tech} ({count} mentions)")
            
            if hot_topics:
                topic_counts = Counter(hot_topics)
                logger.info("\nHot Topics:")
                for topic, count in topic_counts.most_common(5):
                    logger.info(f"  • {topic} ({count} mentions)")

def generate_markdown_report():
    """Generate a comprehensive markdown report."""
    logger.info("\n=== Generating Markdown Report ===")
    
    analyzer = LLMAnalyzer(model="llama2")
    
    # Generate report for recent posts
    with get_session() as session:
        recent_posts = session.query(Post)\
            .order_by(Post.posted_at.desc())\
            .limit(10)\
            .all()
        
        post_ids = [p.id for p in recent_posts]
    
    report = analyzer.generate_report(
        post_ids=post_ids,
        output_format='markdown'
    )
    
    # Save report
    report_file = Path("examples/analysis_report.md")
    report_file.parent.mkdir(exist_ok=True)
    
    with open(report_file, 'w', encoding='utf-8') as f:
        f.write(report)
    
    logger.info(f"Report saved to: {report_file}")
    
    # Display preview
    logger.info("\n--- Report Preview ---")
    lines = report.split('\n')[:30]
    for line in lines:
        logger.info(line)
    logger.info("... (truncated)")

def main():
    """Run all demonstrations."""
    
    # Check if Ollama is available
    if not check_ollama_status():
        logger.error("Ollama is not available. Please install and start Ollama first.")
        return
    
    demonstrations = [
        ("Single Post Analysis", demonstrate_single_post_analysis),
        ("Problem-Solution Analysis", demonstrate_problem_solution_analysis),
        ("Business Insights", demonstrate_business_insights),
        ("Trend Analysis", demonstrate_trend_analysis),
        ("Batch Analysis", demonstrate_batch_analysis),
        ("Report Generation", generate_markdown_report)
    ]
    
    for name, demo_func in demonstrations:
        try:
            demo_func()
        except Exception as e:
            logger.error(f"Failed to run {name}: {str(e)}")
            import traceback
            logger.debug(traceback.format_exc())
    
    logger.info("\n=== All demonstrations completed! ===")

if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        logger.info("\nScript interrupted by user")
    except Exception as e:
        logger.error(f"Script failed: {str(e)}")
        import traceback
        logger.debug(traceback.format_exc())
        sys.exit(1)