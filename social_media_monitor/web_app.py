"""
FastAPI web application for Social Media Monitor.

Provides REST API endpoints and web interface for viewing analyzed content.
"""

from fastapi import FastAPI, HTTPException, Query, Request, Depends, BackgroundTasks, File, UploadFile
from fastapi.templating import Jinja2Templates
from fastapi.staticfiles import StaticFiles
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field
from typing import List, Optional, Dict, Any
from datetime import datetime, timedelta
from pathlib import Path
import json
import asyncio
from contextlib import asynccontextmanager

from sqlalchemy.orm import Session
from sqlalchemy import desc, asc, and_, or_, func

from src.database.database import get_session
from src.database.models import (
    Post, Comment, Author, Platform, Keyword,
    AnalysisResult, TrendingTopic, Alert, MicrocontrollerPart
)
from src.utils.logger import get_logger

logger = get_logger(__name__)

# Background task for auto-analysis
background_analysis_task = None

async def run_background_analysis():
    """Background task to periodically analyze unanalyzed posts."""
    # Wait 30 seconds before starting to ensure server is fully up
    await asyncio.sleep(30)
    
    from src.ai.auto_analyzer import AutoAnalyzer
    
    logger.info("Starting background analysis task")
    analyzer = AutoAnalyzer()
    
    while True:
        try:
            # Run analysis in executor to avoid blocking
            loop = asyncio.get_event_loop()
            count = await loop.run_in_executor(
                None, 
                analyzer.analyze_unanalyzed_posts, 
                10  # limit
            )
            if count > 0:
                logger.info(f"Background analysis: analyzed {count} posts")
            
            # Wait 5 minutes before next run
            await asyncio.sleep(300)
            
        except Exception as e:
            logger.error(f"Error in background analysis: {e}")
            await asyncio.sleep(300)

@asynccontextmanager
async def lifespan(app: FastAPI):
    """Manage app lifecycle - startup and shutdown."""
    # Startup
    global background_analysis_task
    
    # Start background analysis task
    try:
        from src.ai.simple_analyzer import SimpleOllamaAnalyzer
        analyzer = SimpleOllamaAnalyzer()
        if analyzer.available:
            background_analysis_task = asyncio.create_task(run_background_analysis())
            logger.info("Background AI analysis task started")
        else:
            logger.info("Ollama not available, skipping background analysis")
    except Exception as e:
        logger.error(f"Could not start background analysis: {e}")
    
    yield
    
    # Shutdown
    if background_analysis_task:
        background_analysis_task.cancel()
        try:
            await background_analysis_task
        except asyncio.CancelledError:
            pass
        logger.info("Background analysis task stopped")

# Create FastAPI app
app = FastAPI(
    title="Social Media Monitor",
    description="Monitor and analyze electronics discussions across social media",
    version="1.0.0",
    lifespan=lifespan
)

# Add CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Setup templates and static files
BASE_DIR = Path(__file__).parent
templates = Jinja2Templates(directory=str(BASE_DIR / "templates"))
app.mount("/static", StaticFiles(directory=str(BASE_DIR / "static")), name="static")

# Pydantic models for API responses
class PlatformResponse(BaseModel):
    id: int
    name: str
    type: str
    post_count: Optional[int] = 0

class AuthorResponse(BaseModel):
    id: int
    username: str
    platform_id: int
    post_count: int = 0
    karma: Optional[int] = 0

class PostSummary(BaseModel):
    id: int
    title: str
    platform: str
    author: Optional[str]
    score: int
    comment_count: int
    url: str
    posted_at: Optional[datetime]
    sentiment_label: Optional[str]
    sentiment_score: Optional[float]
    engagement_score: Optional[float]
    competitors_mentioned: Optional[str]

class PostDetail(BaseModel):
    id: int
    title: str
    content: Optional[str]
    platform: str
    author: Optional[str]
    score: int
    comment_count: int
    url: str
    posted_at: Optional[datetime]
    sentiment_score: Optional[float]
    sentiment_label: Optional[str]
    keywords: List[str]
    analysis_results: Optional[Dict[str, Any]]
    comments: Optional[List[Dict[str, Any]]]

class AnalysisResponse(BaseModel):
    post_id: int
    analysis_type: str
    result_data: Dict[str, Any]
    confidence_score: float
    analyzed_at: datetime

class TrendingResponse(BaseModel):
    id: int
    topic: str
    platform: Optional[str]
    mention_count: int
    engagement_score: float
    sentiment_avg: Optional[float]
    period_start: datetime
    period_end: datetime

class StatsResponse(BaseModel):
    total_posts: int
    total_comments: int
    total_authors: int
    platforms: Dict[str, int]
    recent_activity: Dict[str, int]
    top_keywords: List[Dict[str, Any]]
    sentiment_distribution: Dict[str, int]
    avg_sentiment: Optional[float] = None

# Dependency to get database session
def get_db():
    with get_session() as session:
        yield session

# Root endpoint
@app.get("/")
async def root(request: Request):
    """Render the main timeline interface."""
    return templates.TemplateResponse("index.html", {"request": request})

# API Endpoints

@app.get("/api/stats", response_model=StatsResponse)
async def get_statistics(
    db: Session = Depends(get_db),
    days_back: int = Query(7, description="Number of days to look back")
):
    """Get overall statistics."""
    since_date = datetime.utcnow() - timedelta(days=days_back)
    
    # Basic counts
    total_posts = db.query(Post).count()
    total_comments = db.query(Comment).count()
    total_authors = db.query(Author).count()
    
    # Platform distribution
    platform_stats = db.query(
        Platform.name,
        func.count(Post.id)
    ).join(Post).group_by(Platform.name).all()
    
    platforms = {name: count for name, count in platform_stats}
    
    # Recent activity
    recent_posts = db.query(func.count(Post.id)).filter(
        Post.posted_at >= since_date
    ).scalar()
    
    recent_comments = db.query(func.count(Comment.id)).filter(
        Comment.posted_at >= since_date
    ).scalar()
    
    recent_activity = {
        "posts": recent_posts or 0,
        "comments": recent_comments or 0
    }
    
    # Top keywords - extract from recent posts and filter for technical terms
    from microchip_keywords import MICROCHIP_KEYWORDS
    from collections import Counter
    import re

    # Common words to exclude even if they're in the keyword list
    EXCLUDE_COMMON = {'same', 'can', 'pic', 'ice', 'snap', 'harmony'}

    # Priority technical keywords we definitely want to show
    PRIORITY_KEYWORDS = {
        'mplab', 'arduino', 'esp32', 'stm32', 'pic16f877a', 'pic18f4550',
        'atmega328', 'atmega328p', 'uart', 'i2c', 'spi', 'pwm', 'usb',
        'microchip', 'atmel', 'avr', 'pic32', 'samd21', 'samd51',
        'xc8', 'xc16', 'xc32', 'pickit', 'pickit3', 'pickit4',
        'mplabx', 'eeprom', 'bootloader', 'jtag', 'oscillator',
        'lcd', 'sensor', 'adc', 'dac', 'timer', 'interrupt'
    }

    # Get recent posts for keyword extraction
    recent_posts_for_keywords = db.query(Post).filter(
        Post.posted_at >= since_date
    ).limit(100).all()

    # Extract and count keywords
    keyword_counter = Counter()
    for post in recent_posts_for_keywords:
        # Combine title and content
        text = f"{post.title or ''} {post.content or ''}".lower()
        # Extract words (alphanumeric + some special chars common in tech terms)
        words = re.findall(r'\b[a-z0-9]+(?:[a-z0-9\-]*[a-z0-9]+)?\b', text)

        # Filter for Microchip-related keywords
        for word in words:
            # Prioritize technical keywords and exclude common words
            if word in PRIORITY_KEYWORDS:
                keyword_counter[word] += 2  # Boost priority keywords
            elif word in MICROCHIP_KEYWORDS and word not in EXCLUDE_COMMON and len(word) > 3:
                keyword_counter[word] += 1

    # Get top 10 keywords
    keywords_list = [
        {"keyword": kw.upper() if len(kw) <= 4 else kw.title(), "frequency": freq}
        for kw, freq in keyword_counter.most_common(10)
        if kw not in EXCLUDE_COMMON  # Final filter
    ]
    
    # Sentiment distribution
    sentiment_counts = db.query(
        Post.sentiment_label,
        func.count(Post.id)
    ).filter(Post.sentiment_label.isnot(None)).group_by(
        Post.sentiment_label
    ).all()
    
    sentiment_distribution = {
        label: count for label, count in sentiment_counts
    }
    
    # Calculate average sentiment score
    avg_sentiment_result = db.query(
        func.avg(Post.sentiment_score)
    ).filter(
        Post.sentiment_score.isnot(None),
        Post.posted_at >= since_date
    ).scalar()
    
    avg_sentiment = round(avg_sentiment_result, 1) if avg_sentiment_result else None
    
    return StatsResponse(
        total_posts=total_posts,
        total_comments=total_comments,
        total_authors=total_authors,
        platforms=platforms,
        recent_activity=recent_activity,
        top_keywords=keywords_list,
        sentiment_distribution=sentiment_distribution,
        avg_sentiment=avg_sentiment
    )

@app.get("/api/filtered-stats")
async def get_filtered_statistics(
    db: Session = Depends(get_db),
    platform: Optional[str] = Query(None, description="Filter by platform"),
    keyword: Optional[str] = Query(None, description="Filter by keyword"),
    sentiment: Optional[str] = Query(None, description="Filter by sentiment"),
    dashboard: Optional[str] = Query(None, description="Filter by dashboard"),
    days_back: Optional[int] = Query(7, description="Days to look back")
):
    """Get statistics for filtered posts."""
    query = db.query(Post)
    
    # Apply same filters as posts endpoint
    if dashboard:
        if dashboard == "microchip":
            query = query.filter(or_(Post.dashboard_category == 'microchip', Post.dashboard_category == 'both'))
        elif dashboard == "competitor":
            query = query.filter(or_(Post.dashboard_category == 'competitor', Post.dashboard_category == 'both'))
        else:
            query = query.filter(Post.dashboard_category == dashboard)
    
    if platform:
        platform_obj = db.query(Platform).filter_by(name=platform).first()
        if platform_obj:
            query = query.filter(Post.platform_id == platform_obj.id)
    
    if keyword:
        query = query.filter(
            or_(
                Post.title.ilike(f"%{keyword}%"),
                Post.content.ilike(f"%{keyword}%")
            )
        )
    
    if sentiment:
        query = query.filter(Post.sentiment_label == sentiment)
    
    if days_back and not keyword:
        since_date = datetime.utcnow() - timedelta(days=days_back)
        query = query.filter(Post.posted_at >= since_date)
    
    # Get filtered posts
    filtered_posts = query.all()
    
    # Calculate stats
    total_posts = len(filtered_posts)
    total_comments = sum(len(post.comments) for post in filtered_posts)
    
    # Get unique authors
    author_ids = set()
    for post in filtered_posts:
        if post.author_id:
            author_ids.add(post.author_id)
        for comment in post.comments:
            if comment.author_id:
                author_ids.add(comment.author_id)
    total_authors = len(author_ids)
    
    # Calculate average sentiment
    sentiment_scores = [post.sentiment_score for post in filtered_posts if post.sentiment_score is not None]
    avg_sentiment = round(sum(sentiment_scores) / len(sentiment_scores), 1) if sentiment_scores else None
    
    return {
        "total_posts": total_posts,
        "total_comments": total_comments,
        "total_authors": total_authors,
        "avg_sentiment": avg_sentiment
    }

@app.get("/api/posts", response_model=List[PostSummary])
async def get_posts(
    db: Session = Depends(get_db),
    platform: Optional[str] = Query(None, description="Filter by platform"),
    keyword: Optional[str] = Query(None, description="Filter by keyword"),
    sentiment: Optional[str] = Query(None, description="Filter by sentiment"),
    dashboard: Optional[str] = Query(None, description="Filter by dashboard (microchip/competitor/both)"),
    days_back: Optional[int] = Query(7, description="Days to look back"),
    sort_by: str = Query("posted_at", description="Sort field"),
    order: str = Query("desc", description="Sort order (asc/desc)"),
    limit: int = Query(50, le=100, description="Number of results"),
    offset: int = Query(0, description="Offset for pagination")
):
    """Get posts with filtering and pagination."""
    query = db.query(Post)
    
    # Apply dashboard filter
    if dashboard:
        if dashboard == "microchip":
            # Show posts categorized as 'microchip' or 'both'
            query = query.filter(or_(Post.dashboard_category == 'microchip', Post.dashboard_category == 'both'))
        elif dashboard == "competitor":
            # Show posts categorized as 'competitor' or 'both'
            query = query.filter(or_(Post.dashboard_category == 'competitor', Post.dashboard_category == 'both'))
        else:
            # For specific category filter
            query = query.filter(Post.dashboard_category == dashboard)
    
    # Apply filters
    if platform:
        platform_obj = db.query(Platform).filter_by(name=platform).first()
        if platform_obj:
            query = query.filter(Post.platform_id == platform_obj.id)
    
    if keyword:
        # Search in title and content, not just keywords table
        query = query.filter(
            or_(
                Post.title.ilike(f"%{keyword}%"),
                Post.content.ilike(f"%{keyword}%")
            )
        )
    
    if sentiment:
        query = query.filter(Post.sentiment_label == sentiment)
    
    # Only apply days_back filter if no keyword search is active
    # When searching, we want to search all posts regardless of date
    if days_back and not keyword:
        since_date = datetime.utcnow() - timedelta(days=days_back)
        query = query.filter(Post.posted_at >= since_date)
    
    # Apply sorting
    sort_column = getattr(Post, sort_by, Post.posted_at)
    if order == "desc":
        query = query.order_by(desc(sort_column))
    else:
        query = query.order_by(asc(sort_column))
    
    # Apply pagination
    posts = query.offset(offset).limit(limit).all()
    
    # Format response
    results = []
    for post in posts:
        # Get actual comment count from relationship
        actual_comment_count = len(post.comments)
        
        # Calculate engagement score
        engagement_score = 0
        if post.score:
            engagement_score = (post.score + actual_comment_count * 2) / 100
        
        results.append(PostSummary(
            id=post.id,
            title=post.title,
            platform=post.platform.name if post.platform else "Unknown",
            author=post.author.username if post.author else None,
            score=post.score or 0,
            comment_count=actual_comment_count,
            url=post.url,
            posted_at=post.posted_at,
            sentiment_label=post.sentiment_label,
            sentiment_score=post.sentiment_score,
            engagement_score=engagement_score,
            competitors_mentioned=post.competitors_mentioned
        ))
    
    return results

@app.get("/api/posts/{post_id}", response_model=PostDetail)
async def get_post_detail(
    post_id: int,
    db: Session = Depends(get_db),
    include_comments: bool = Query(False, description="Include comments"),
    include_analysis: bool = Query(True, description="Include analysis results")
):
    """Get detailed information about a specific post."""
    post = db.query(Post).filter(Post.id == post_id).first()
    
    if not post:
        raise HTTPException(status_code=404, detail="Post not found")
    
    # Get keywords
    keywords = [kw.keyword for kw in post.keywords]
    
    # Get analysis results if requested
    analysis_results = {}
    if include_analysis:
        analyses = db.query(AnalysisResult).filter(
            AnalysisResult.post_id == post_id
        ).all()
        
        for analysis in analyses:
            try:
                analysis_results[analysis.analysis_type] = json.loads(analysis.result_data)
            except:
                analysis_results[analysis.analysis_type] = analysis.result_data
    
    # Get comments if requested
    comments_list = []
    if include_comments:
        comments = db.query(Comment).filter(
            Comment.post_id == post_id
        ).order_by(desc(Comment.score)).limit(20).all()
        
        for comment in comments:
            comments_list.append({
                "id": comment.id,
                "author": comment.author.username if comment.author else "[deleted]",
                "content": comment.content,
                "score": comment.score or 0,
                "posted_at": comment.posted_at.isoformat() if comment.posted_at else None,
                "sentiment_score": comment.sentiment_score,
                "sentiment_label": comment.sentiment_label
            })
    
    return PostDetail(
        id=post.id,
        title=post.title,
        content=post.content,
        platform=post.platform.name if post.platform else "Unknown",
        author=post.author.username if post.author else None,
        score=post.score or 0,
        comment_count=post.comment_count or 0,
        url=post.url,
        posted_at=post.posted_at,
        sentiment_score=post.sentiment_score,
        sentiment_label=post.sentiment_label,
        keywords=keywords,
        analysis_results=analysis_results,
        comments=comments_list
    )

@app.get("/api/trending", response_model=List[TrendingResponse])
async def get_trending_topics(
    db: Session = Depends(get_db),
    platform: Optional[str] = Query(None, description="Filter by platform"),
    limit: int = Query(20, description="Number of results")
):
    """Get trending topics."""
    query = db.query(TrendingTopic)
    
    if platform:
        platform_obj = db.query(Platform).filter_by(name=platform).first()
        if platform_obj:
            query = query.filter(TrendingTopic.platform_id == platform_obj.id)
    
    # Get recent trending topics
    query = query.order_by(
        desc(TrendingTopic.detected_at),
        desc(TrendingTopic.engagement_score)
    )
    
    topics = query.limit(limit).all()
    
    results = []
    for topic in topics:
        results.append(TrendingResponse(
            id=topic.id,
            topic=topic.topic,
            platform=topic.platform.name if topic.platform else None,
            mention_count=topic.mention_count,
            engagement_score=topic.engagement_score or 0,
            sentiment_avg=topic.sentiment_avg,
            period_start=topic.period_start,
            period_end=topic.period_end
        ))
    
    return results

@app.get("/api/analysis/{post_id}", response_model=List[AnalysisResponse])
async def get_post_analysis(
    post_id: int,
    db: Session = Depends(get_db),
    analysis_type: Optional[str] = Query(None, description="Filter by analysis type")
):
    """Get analysis results for a post."""
    query = db.query(AnalysisResult).filter(AnalysisResult.post_id == post_id)
    
    if analysis_type:
        query = query.filter(AnalysisResult.analysis_type == analysis_type)
    
    analyses = query.all()
    
    if not analyses:
        raise HTTPException(status_code=404, detail="No analysis found for this post")
    
    results = []
    for analysis in analyses:
        try:
            result_data = json.loads(analysis.result_data)
        except:
            result_data = {"raw": analysis.result_data}
        
        results.append(AnalysisResponse(
            post_id=analysis.post_id,
            analysis_type=analysis.analysis_type,
            result_data=result_data,
            confidence_score=analysis.confidence_score or 0,
            analyzed_at=analysis.analyzed_at
        ))
    
    return results

@app.get("/api/platforms", response_model=List[PlatformResponse])
async def get_platforms(db: Session = Depends(get_db)):
    """Get list of platforms."""
    platforms = db.query(Platform).all()
    
    results = []
    for platform in platforms:
        post_count = db.query(func.count(Post.id)).filter(
            Post.platform_id == platform.id
        ).scalar()
        
        results.append(PlatformResponse(
            id=platform.id,
            name=platform.name,
            type=platform.type or "unknown",
            post_count=post_count or 0
        ))
    
    return results

@app.get("/api/keywords")
async def get_keywords(
    db: Session = Depends(get_db),
    limit: int = Query(20, description="Number of keywords"),
    days_back: int = Query(7, description="Number of days to look back")
):
    """Get top keywords from trending topics."""
    # Calculate time window
    end_time = datetime.utcnow()
    start_time = end_time - timedelta(days=days_back)
    
    # Get trending topics (global ones without platform_id)
    # More flexible date filtering - get topics where the period overlaps with our time window
    trending = db.query(TrendingTopic).filter(
        TrendingTopic.platform_id == None,
        TrendingTopic.period_end >= start_time  # Period ends after our start time
    ).order_by(
        desc(TrendingTopic.mention_count)
    ).limit(limit).all()
    
    # If no global trending topics, get all trending topics
    if not trending:
        trending = db.query(TrendingTopic).filter(
            TrendingTopic.period_end >= start_time  # Period ends after our start time
        ).order_by(
            desc(TrendingTopic.mention_count)
        ).limit(limit).all()
    
    return [
        {
            "keyword": topic.topic,
            "frequency": topic.mention_count,
            "engagement": topic.engagement_score,
            "sentiment": topic.sentiment_avg
        }
        for topic in trending
    ]

@app.get("/api/analysis")
async def get_timeline(
    db: Session = Depends(get_db),
    days: int = Query(7, description="Number of days"),
    platform: Optional[str] = Query(None, description="Filter by platform")
):
    """Get timeline data for visualization."""
    since_date = datetime.utcnow() - timedelta(days=days)
    
    query = db.query(
        func.date(Post.posted_at).label('date'),
        func.count(Post.id).label('post_count'),
        func.avg(Post.score).label('avg_score'),
        func.avg(Post.comment_count).label('avg_comments')
    ).filter(Post.posted_at >= since_date)
    
    if platform:
        platform_obj = db.query(Platform).filter_by(name=platform).first()
        if platform_obj:
            query = query.filter(Post.platform_id == platform_obj.id)
    
    timeline_data = query.group_by(func.date(Post.posted_at)).all()
    
    return [
        {
            "date": str(data.date),
            "post_count": data.post_count,
            "avg_score": float(data.avg_score) if data.avg_score else 0,
            "avg_comments": float(data.avg_comments) if data.avg_comments else 0
        }
        for data in timeline_data
    ]

@app.get("/api/search")
async def search_posts(
    db: Session = Depends(get_db),
    q: str = Query(..., description="Search query"),
    limit: int = Query(20, description="Number of results")
):
    """Search posts by title or content."""
    # Search in title and content
    posts = db.query(Post).filter(
        or_(
            Post.title.ilike(f"%{q}%"),
            Post.content.ilike(f"%{q}%")
        )
    ).order_by(desc(Post.score)).limit(limit).all()
    
    results = []
    for post in posts:
        results.append({
            "id": post.id,
            "title": post.title,
            "platform": post.platform.name if post.platform else "Unknown",
            "score": post.score or 0,
            "url": post.url,
            "posted_at": post.posted_at.isoformat() if post.posted_at else None
        })
    
    return results

# AI Analysis Endpoints

@app.get("/api/ai/analyze/{post_id}")
async def analyze_post_ai(
    post_id: int,
    db: Session = Depends(get_db)
):
    """Analyze a single post with AI."""
    from src.ai.simple_analyzer import SimpleOllamaAnalyzer
    
    post = db.query(Post).filter(Post.id == post_id).first()
    if not post:
        raise HTTPException(status_code=404, detail="Post not found")
    
    analyzer = SimpleOllamaAnalyzer()
    
    # Quick analysis
    category = analyzer.categorize_post(post.title)
    sentiment = analyzer.analyze_sentiment(post.title)
    products = analyzer.extract_products(post.title)
    
    return {
        "post_id": post_id,
        "title": post.title,
        "category": category,
        "sentiment": sentiment,
        "products": products,
        "ai_available": analyzer.available
    }

@app.get("/api/ai/batch-analyze")
async def batch_analyze_posts(
    db: Session = Depends(get_db),
    limit: int = Query(10, description="Number of posts to analyze")
):
    """Analyze recent posts with AI."""
    from src.ai.simple_analyzer import SimpleOllamaAnalyzer
    
    # Get recent posts without analysis
    posts = db.query(Post).order_by(desc(Post.posted_at)).limit(limit).all()
    
    analyzer = SimpleOllamaAnalyzer()
    results = []
    
    for post in posts:
        analysis = {
            "post_id": post.id,
            "title": post.title,
            "platform": post.platform.name if post.platform else "Unknown",
            "category": analyzer.categorize_post(post.title),
            "sentiment": analyzer.analyze_sentiment(post.title),
            "products": analyzer.extract_products(post.title)
        }
        results.append(analysis)
    
    return {
        "analyzed": len(results),
        "ai_available": analyzer.available,
        "results": results
    }

@app.get("/api/ai/insights")
async def get_ai_insights(
    db: Session = Depends(get_db),
    days: int = Query(7, description="Days to analyze")
):
    """Get AI-generated insights from recent posts."""
    from src.ai.simple_analyzer import SimpleOllamaAnalyzer
    from collections import Counter
    
    since_date = datetime.utcnow() - timedelta(days=days)
    posts = db.query(Post).filter(Post.posted_at >= since_date).all()
    
    analyzer = SimpleOllamaAnalyzer()
    
    # Analyze all posts
    sentiments = []
    categories = []
    all_products = []
    
    for post in posts:
        sentiment = analyzer.analyze_sentiment(post.title)
        sentiments.append(sentiment)
        
        category = analyzer.categorize_post(post.title)
        categories.append(category.get("category", "general"))
        
        products = analyzer.extract_products(post.title)
        all_products.extend(products)
    
    # Count occurrences
    sentiment_counts = Counter(sentiments)
    category_counts = Counter(categories)
    product_counts = Counter(all_products)
    
    return {
        "period_days": days,
        "total_posts": len(posts),
        "sentiment_distribution": dict(sentiment_counts),
        "category_distribution": dict(category_counts),
        "top_products": dict(product_counts.most_common(10)),
        "ai_available": analyzer.available
    }

# Chatbot Endpoint
class ChatMessage(BaseModel):
    message: str
    context: Optional[List[Dict]] = None

class ChatResponse(BaseModel):
    response: str
    search_results: Optional[List[Dict]] = None

@app.post("/api/chat", response_model=ChatResponse)
async def chat_with_bot(chat_message: ChatMessage):
    """Chat with the AI assistant about forum data and inventory."""
    from src.ai.chatbot import ForumChatbot
    
    chatbot = ForumChatbot()  # Uses llama3.2:3b model
    
    message_lower = chat_message.message.lower()
    search_results = None
    
    # Check if the message is asking for inventory/stock/competitor information
    if any(word in message_lower for word in ['inventory', 'stock', 'stm32', 'atmega', 'pic', 'esp32', 'nrf', 'competitor', 'price', 'availability']):
        # Extract search terms for inventory
        search_terms = message_lower
        for word in ['what is the', 'how much', 'how many', 'show me', 'find', 'search for', 'tell me about', 'inventory for', 'stock for', 'price of']:
            search_terms = search_terms.replace(word, '').strip()
        
        if len(search_terms) > 2:
            inventory_results = chatbot.search_inventory(search_terms)
            if inventory_results:
                # Format inventory results for display
                search_results = []
                for item in inventory_results:
                    search_results.append({
                        "title": f"{item['part_number']} - {item['manufacturer']}",
                        "platform": "Inventory",
                        "url": f"/inventory?part={item['part_number']}",
                        "sentiment": f"{item['total_stock']:,} units @ ${item['avg_price']:.2f}",
                        "content": item['description'][:200] if item['description'] else ""
                    })
    
    # Check if the message is asking for a forum search
    elif any(word in message_lower for word in ['search', 'find', 'show me', 'posts about', 'discussion', 'forum', 'thread']):
        # Extract search terms (simple approach)
        search_terms = message_lower.replace('search for', '').replace('find', '').replace('show me', '').replace('posts about', '').strip()
        search_results = chatbot.search_posts(search_terms) if len(search_terms) > 2 else []
    
    # Get chatbot response
    response = chatbot.chat(chat_message.message, chat_message.context)
    
    return ChatResponse(response=response, search_results=search_results)

# HTML Pages

@app.get("/analysis", response_class=HTMLResponse)
async def analysis_page(request: Request):
    """Render analysis dashboard page."""
    return templates.TemplateResponse("timeline.html", {"request": request})

@app.get("/competitor", response_class=HTMLResponse)
async def competitor_page(request: Request):
    """Render competitor analysis page."""
    return templates.TemplateResponse("competitor.html", {"request": request})

@app.get("/inventory", response_class=HTMLResponse)
async def inventory_page(request: Request):
    """Render competitor inventory tracking page."""
    return templates.TemplateResponse("inventory.html", {"request": request})

@app.get("/api/inventory")
async def get_inventory_data():
    """Get competitor inventory tracking data."""
    try:
        # Load inventory data from JSON file
        inventory_file = Path("data/stock_snapshots.json")
        if inventory_file.exists():
            with open(inventory_file, 'r') as f:
                data = json.load(f)
                return JSONResponse(content=data)
        else:
            return JSONResponse(content={"snapshots": [], "metadata": {}})
    except Exception as e:
        logger.error(f"Error loading inventory data: {e}")
        return JSONResponse(content={"error": str(e)}, status_code=500)

@app.get("/api/competitive/mentions")
async def get_competitor_mentions(
    db: Session = Depends(get_db),
    days: int = Query(7, description="Days to look back")
):
    """Get competitor mention counts and sentiment."""
    since_date = datetime.utcnow() - timedelta(days=days)

    competitors = {
        'stm': ['stm32', 'stm8', 'stmicroelectronics'],
        'esp': ['esp32', 'esp8266', 'espressif', 'esp-idf'],
        'nordic': ['nrf52', 'nrf53', 'nrf91', 'nordic'],
        'rpi': ['rp2040', 'raspberry pi pico', 'pico w']
    }

    results = {}
    for comp_name, keywords in competitors.items():
        keyword_filter = or_(*[
            or_(Post.title.ilike(f"%{kw}%"), Post.content.ilike(f"%{kw}%"))
            for kw in keywords
        ])

        posts = db.query(Post).filter(
            keyword_filter,
            Post.posted_at >= since_date
        ).all()

        sentiment_scores = [p.sentiment_score for p in posts if p.sentiment_score is not None]

        results[comp_name] = {
            'count': len(posts),
            'sentiment_avg': sum(sentiment_scores) / len(sentiment_scores) if sentiment_scores else 0
        }

    return results

@app.get("/api/competitive/trends")
async def get_competitor_trends(
    db: Session = Depends(get_db),
    days: int = Query(30, description="Days to look back")
):
    """Get competitor mention trends over time."""
    # Simplified version - would need more complex aggregation in production
    return {
        'dates': [],
        'microchip': [],
        'stm': [],
        'esp': [],
        'nordic': []
    }

@app.get("/api/competitive/sentiment")
async def get_competitor_sentiment(db: Session = Depends(get_db)):
    """Get sentiment breakdown by competitor."""
    # Simplified version
    return {
        'positive': [30, 45, 50, 35, 25, 20],
        'neutral': [40, 30, 30, 40, 45, 50],
        'negative': [30, 25, 20, 25, 30, 30]
    }

@app.get("/api/competitive/products")
async def get_hot_competitor_products(db: Session = Depends(get_db)):
    """Get trending competitor products."""
    # Simplified version - would analyze post content for specific part numbers
    return [
        {'name': 'STM32F103C8T6', 'vendor': 'STMicroelectronics', 'mentions': 42},
        {'name': 'ESP32-WROOM-32', 'vendor': 'Espressif', 'mentions': 38},
        {'name': 'NRF52840', 'vendor': 'Nordic Semi', 'mentions': 25},
        {'name': 'RP2040', 'vendor': 'Raspberry Pi', 'mentions': 22},
        {'name': 'STM32H743', 'vendor': 'STMicroelectronics', 'mentions': 18}
    ]

@app.get("/api/competitive/topics")
async def get_trending_topics(db: Session = Depends(get_db)):
    """Get trending discussion topics."""
    topics = db.query(TrendingTopic).order_by(desc(TrendingTopic.score)).limit(10).all()
    return [
        {'name': topic.topic, 'count': topic.post_count}
        for topic in topics
    ] if topics else []

@app.get("/api/competitive/threats")
async def get_competitive_threats(db: Session = Depends(get_db)):
    """Get competitive threats analysis."""
    # Simplified version - would use AI analysis in production
    return [
        {
            'title': 'ESP32 Price Advantage',
            'description': 'ESP32 modules selling at 40% lower price point',
            'severity': 'high'
        },
        {
            'title': 'STM32 IDE Improvements',
            'description': 'STM32CubeIDE gaining positive developer feedback',
            'severity': 'medium'
        },
        {
            'title': 'Nordic BLE Performance',
            'description': 'NRF52 showing superior BLE range in tests',
            'severity': 'medium'
        }
    ]

@app.get("/api/competitive/pin-memory")
async def get_pin_memory_data():
    """Get pin count vs memory data for microcontrollers from database."""
    try:
        with get_session() as session:
            # Fetch all parts from database
            parts = session.query(MicrocontrollerPart).all()

            # Group by manufacturer - do this while session is active
            manufacturers = {}
            for part in parts:
                # Normalize manufacturer name for grouping
                mfg_name = part.manufacturer
                if 'STM' in mfg_name.upper():
                    mfg_name = 'STM'
                elif 'ESP' in mfg_name.upper():
                    mfg_name = 'ESP'
                elif 'NORDIC' in mfg_name.upper():
                    mfg_name = 'Nordic'
                elif 'TI' in mfg_name.upper() or 'TEXAS' in mfg_name.upper():
                    mfg_name = 'TI'

                if mfg_name not in manufacturers:
                    manufacturers[mfg_name] = []

                manufacturers[mfg_name].append({
                    "x": part.pin_count,
                    "y": part.memory_kb,
                    "model": part.part_number
                })

        # If no parts in database, return sample data
        if not manufacturers:
            return {
                "manufacturers": {
                    "Microchip": [
                        {"x": 8, "y": 2, "model": "ATtiny85"},
                        {"x": 28, "y": 32, "model": "ATmega328P"},
                        {"x": 100, "y": 256, "model": "ATmega2560"}
                    ],
                    "STM": [
                        {"x": 48, "y": 256, "model": "STM32F103C8"},
                        {"x": 100, "y": 1024, "model": "STM32F407VG"}
                    ],
                    "ESP": [
                        {"x": 38, "y": 520, "model": "ESP32"}
                    ]
                }
            }

        return {"manufacturers": manufacturers}

    except Exception as e:
        logger.error(f"Error fetching pin-memory data: {e}")
        return {"manufacturers": {}}

@app.get("/competitive-landscape", response_class=HTMLResponse)
async def competitive_landscape_page(request: Request):
    """Render competitive landscape page."""
    return templates.TemplateResponse(
        "competitive_landscape.html",
        {"request": request}
    )

# Parts Management APIs
@app.get("/parts-manager", response_class=HTMLResponse)
async def parts_manager_page(request: Request):
    """Render parts manager page."""
    return templates.TemplateResponse(
        "parts_manager.html",
        {"request": request}
    )

@app.get("/api/parts")
async def get_parts():
    """Get all microcontroller parts."""
    try:
        with get_session() as session:
            parts = session.query(MicrocontrollerPart).order_by(
                MicrocontrollerPart.manufacturer,
                MicrocontrollerPart.part_number
            ).all()

            return [
                {
                    "id": part.id,
                    "manufacturer": part.manufacturer,
                    "part_number": part.part_number,
                    "family": part.family,
                    "pin_count": part.pin_count,
                    "memory_kb": part.memory_kb,
                    "flash_kb": part.flash_kb,
                    "ram_kb": part.ram_kb,
                    "cpu_speed_mhz": part.cpu_speed_mhz,
                    "core_type": part.core_type,
                    "has_wifi": part.has_wifi,
                    "has_bluetooth": part.has_bluetooth,
                    "has_usb": part.has_usb,
                    "package_type": part.package_type
                }
                for part in parts
            ]
    except Exception as e:
        logger.error(f"Error fetching parts: {e}")
        raise HTTPException(status_code=500, detail="Error fetching parts")

@app.post("/api/parts")
async def create_or_update_part(
    part_data: Dict[str, Any],
    session: Session = Depends(get_session)
):
    """Create or update a microcontroller part."""
    try:
        # Check if part exists
        existing_part = session.query(MicrocontrollerPart).filter_by(
            part_number=part_data.get('part_number')
        ).first()

        if existing_part:
            # Update existing part
            for key, value in part_data.items():
                if hasattr(existing_part, key):
                    setattr(existing_part, key, value)
            existing_part.updated_at = datetime.utcnow()
        else:
            # Create new part
            new_part = MicrocontrollerPart(**part_data)
            session.add(new_part)

        session.commit()
        return {"status": "success"}

    except Exception as e:
        logger.error(f"Error saving part: {e}")
        session.rollback()
        raise HTTPException(status_code=500, detail=str(e))

@app.delete("/api/parts/{part_number}")
async def delete_part(part_number: str, session: Session = Depends(get_session)):
    """Delete a microcontroller part."""
    try:
        part = session.query(MicrocontrollerPart).filter_by(
            part_number=part_number
        ).first()

        if not part:
            raise HTTPException(status_code=404, detail="Part not found")

        session.delete(part)
        session.commit()
        return {"status": "success"}

    except Exception as e:
        logger.error(f"Error deleting part: {e}")
        session.rollback()
        raise HTTPException(status_code=500, detail=str(e))

@app.get("/api/parts/stats")
async def get_parts_stats(session: Session = Depends(get_session)):
    """Get statistics about parts in database."""
    try:
        total_parts = session.query(MicrocontrollerPart).count()

        # Count by manufacturer
        mfg_counts = session.query(
            MicrocontrollerPart.manufacturer,
            func.count(MicrocontrollerPart.id)
        ).group_by(MicrocontrollerPart.manufacturer).all()

        by_manufacturer = {mfg: count for mfg, count in mfg_counts}

        return {
            "total_parts": total_parts,
            "manufacturers": len(by_manufacturer),
            "by_manufacturer": by_manufacturer
        }

    except Exception as e:
        logger.error(f"Error fetching stats: {e}")
        raise HTTPException(status_code=500, detail="Error fetching stats")

@app.post("/api/parts/import")
async def import_parts(
    file: UploadFile = File(...),
    session: Session = Depends(get_session)
):
    """Import parts from CSV or JSON file."""
    try:
        import csv
        import json
        from io import StringIO

        content = await file.read()
        content_str = content.decode('utf-8')

        imported = 0
        updated = 0

        if file.filename.endswith('.csv'):
            # Parse CSV
            reader = csv.DictReader(StringIO(content_str))

            for row in reader:
                # Check if part exists
                existing = session.query(MicrocontrollerPart).filter_by(
                    part_number=row.get('part_number')
                ).first()

                if existing:
                    # Update
                    for key, value in row.items():
                        if hasattr(existing, key) and value:
                            # Convert types
                            if key.startswith('has_'):
                                value = value.lower() in ('true', '1', 'yes')
                            elif key in ['pin_count', 'bit_width', 'adc_channels', 'dac_channels',
                                       'uart_count', 'spi_count', 'i2c_count', 'timers']:
                                value = int(value) if value else None
                            elif key in ['memory_kb', 'flash_kb', 'ram_kb', 'eeprom_kb',
                                       'cpu_speed_mhz', 'unit_price_usd']:
                                value = float(value) if value else None

                            setattr(existing, key, value)
                    updated += 1
                else:
                    # Create new
                    part_data = {}
                    for key, value in row.items():
                        if value:
                            if key.startswith('has_'):
                                part_data[key] = value.lower() in ('true', '1', 'yes')
                            elif key in ['pin_count', 'bit_width', 'adc_channels', 'dac_channels',
                                       'uart_count', 'spi_count', 'i2c_count', 'timers']:
                                part_data[key] = int(value)
                            elif key in ['memory_kb', 'flash_kb', 'ram_kb', 'eeprom_kb',
                                       'cpu_speed_mhz', 'unit_price_usd']:
                                part_data[key] = float(value)
                            else:
                                part_data[key] = value

                    new_part = MicrocontrollerPart(**part_data)
                    session.add(new_part)
                    imported += 1

        elif file.filename.endswith('.json'):
            # Parse JSON
            data = json.loads(content_str)
            parts = data if isinstance(data, list) else data.get('parts', [])

            for part_data in parts:
                existing = session.query(MicrocontrollerPart).filter_by(
                    part_number=part_data.get('part_number')
                ).first()

                if existing:
                    for key, value in part_data.items():
                        if hasattr(existing, key) and value is not None:
                            setattr(existing, key, value)
                    updated += 1
                else:
                    new_part = MicrocontrollerPart(**part_data)
                    session.add(new_part)
                    imported += 1

        session.commit()
        return {"imported": imported, "updated": updated}

    except Exception as e:
        logger.error(f"Import error: {e}")
        session.rollback()
        raise HTTPException(status_code=500, detail=str(e))

@app.get("/post/{post_id}", response_class=HTMLResponse)
async def post_detail_page(request: Request, post_id: int):
    """Render post detail page."""
    return templates.TemplateResponse(
        "post_detail.html",
        {"request": request, "post_id": post_id}
    )

@app.get("/debug", response_class=HTMLResponse)
async def debug_page(request: Request):
    """Render debug page for layout testing."""
    from fastapi.responses import FileResponse
    from pathlib import Path
    debug_file = Path(__file__).parent / "debug_layout.html"
    if debug_file.exists():
        return FileResponse(str(debug_file))
    else:
        return HTMLResponse("Debug file not found", status_code=404)

# Error handlers
@app.exception_handler(404)
async def not_found(request: Request, exc: HTTPException):
    """Handle 404 errors."""
    if request.url.path.startswith("/api"):
        return JSONResponse(
            status_code=404,
            content={"detail": "Resource not found"}
        )
    return templates.TemplateResponse(
        "404.html", 
        {"request": request}, 
        status_code=404
    )

@app.exception_handler(500)
async def server_error(request: Request, exc: HTTPException):
    """Handle 500 errors."""
    logger.error(f"Server error: {exc}")
    if request.url.path.startswith("/api"):
        return JSONResponse(
            status_code=500,
            content={"detail": "Internal server error"}
        )
    return templates.TemplateResponse(
        "500.html", 
        {"request": request}, 
        status_code=500
    )

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)