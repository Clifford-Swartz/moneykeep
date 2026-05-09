import time
import praw
from praw.models import Submission, Comment, Redditor
from prawcore.exceptions import (
    ResponseException, 
    RequestException, 
    ServerError,
    TooManyRequests
)
from datetime import datetime, timedelta
from typing import List, Dict, Optional, Generator, Set
from ratelimit import limits, sleep_and_retry
import backoff
from ..database.database import get_session
from ..database.models import Platform, Author, Post, Comment as CommentModel, Keyword, ScrapingLog
from ..utils.config import get_config
from ..utils.logger import get_logger

logger = get_logger(__name__)

class RedditScraper:
    """Reddit scraper using PRAW API."""
    
    # Electronics and microcontroller related keywords
    DEFAULT_KEYWORDS = {
        # Microcontrollers
        'arduino', 'esp32', 'esp8266', 'stm32', 'pic', 'avr', 'atmega',
        'raspberry pi', 'rpi', 'pico', 'teensy', 'nodemcu', 'wemos',
        
        # Electronics components
        'mosfet', 'transistor', 'capacitor', 'resistor', 'inductor', 
        'diode', 'led', 'oled', 'lcd', 'sensor', 'actuator', 'relay',
        'optocoupler', 'transformer', 'voltage regulator', 'ldo', 'buck',
        'boost', 'inverter', 'h-bridge', 'motor driver',
        
        # Protocols & Communication
        'i2c', 'spi', 'uart', 'serial', 'can bus', 'modbus', 'mqtt',
        'wifi', 'bluetooth', 'ble', 'lora', 'zigbee', 'nrf24',
        
        # Tools & Software
        'oscilloscope', 'multimeter', 'logic analyzer', 'function generator',
        'soldering', 'kicad', 'eagle', 'altium', 'easyeda', 'fritzing',
        'platformio', 'arduino ide', 'stm32cube', 'mplab',
        
        # Topics
        'pcb', 'circuit', 'schematic', 'breadboard', 'prototype',
        'power supply', 'battery', 'charging', 'pwm', 'adc', 'dac',
        'embedded', 'firmware', 'bootloader', 'iot', 'home automation'
    }
    
    def __init__(self, config: Optional[dict] = None, keywords: Optional[Set[str]] = None):
        """
        Initialize Reddit scraper.
        
        Args:
            config: Configuration dictionary
            keywords: Set of keywords to filter by
        """
        self.config = config or get_config().get_reddit_config()
        self.keywords = keywords or self.DEFAULT_KEYWORDS
        self.reddit = None
        self.platform = None
        self._initialize_reddit()
        self._initialize_database()
    
    def _initialize_reddit(self):
        """Initialize PRAW Reddit instance."""
        try:
            self.reddit = praw.Reddit(
                client_id=self.config['client_id'],
                client_secret=self.config['client_secret'],
                user_agent=self.config['user_agent'],
                username=self.config.get('username'),
                password=self.config.get('password'),
                check_for_async=False
            )
            
            # Test authentication
            if self.config.get('username'):
                user = self.reddit.user.me()
                logger.info(f"Authenticated as Reddit user: {user.name}")
            else:
                logger.info("Connected to Reddit API (read-only mode)")
                
        except Exception as e:
            logger.error(f"Failed to initialize Reddit API: {str(e)}")
            raise
    
    def _initialize_database(self):
        """Initialize database platform entry."""
        with get_session() as session:
            self.platform = session.query(Platform).filter_by(name='Reddit').first()
            if not self.platform:
                self.platform = Platform(
                    name='Reddit',
                    type='reddit',
                    base_url='https://www.reddit.com'
                )
                session.add(self.platform)
                session.commit()
                logger.info("Created Reddit platform in database")
    
    @sleep_and_retry
    @limits(calls=60, period=60)  # Reddit API limit: 60 requests per minute
    def _rate_limited_request(self, func, *args, **kwargs):
        """Execute a rate-limited request."""
        return func(*args, **kwargs)
    
    @backoff.on_exception(
        backoff.expo,
        (ResponseException, RequestException, ServerError, TooManyRequests),
        max_tries=3,
        max_time=60
    )
    def _safe_request(self, func, *args, **kwargs):
        """Execute a request with retry logic."""
        try:
            return self._rate_limited_request(func, *args, **kwargs)
        except TooManyRequests:
            logger.warning("Rate limit reached, backing off...")
            raise
        except Exception as e:
            logger.error(f"Request failed: {str(e)}")
            raise
    
    def _contains_keywords(self, text: str) -> bool:
        """Check if text contains any of the keywords."""
        if not text:
            return False
        text_lower = text.lower()
        return any(keyword.lower() in text_lower for keyword in self.keywords)
    
    def _extract_keywords(self, text: str) -> List[str]:
        """Extract matching keywords from text."""
        if not text:
            return []
        text_lower = text.lower()
        return [kw for kw in self.keywords if kw.lower() in text_lower]
    
    def scrape_subreddit_posts(
        self, 
        subreddit_name: str, 
        sort: str = 'hot',
        time_filter: str = 'day',
        limit: int = 100,
        filter_keywords: bool = True
    ) -> Generator[Dict, None, None]:
        """
        Scrape posts from a subreddit.
        
        Args:
            subreddit_name: Name of the subreddit
            sort: Sort method (hot, new, top, rising)
            time_filter: Time filter for top posts (hour, day, week, month, year, all)
            limit: Maximum number of posts to fetch
            filter_keywords: Whether to filter by keywords
            
        Yields:
            Dictionary containing post data
        """
        try:
            logger.info(f"Scraping r/{subreddit_name} - sort: {sort}, limit: {limit}")
            subreddit = self._safe_request(self.reddit.subreddit, subreddit_name)
            
            # Get posts based on sort method
            if sort == 'hot':
                posts = subreddit.hot(limit=limit)
            elif sort == 'new':
                posts = subreddit.new(limit=limit)
            elif sort == 'top':
                posts = subreddit.top(time_filter=time_filter, limit=limit)
            elif sort == 'rising':
                posts = subreddit.rising(limit=limit)
            else:
                posts = subreddit.hot(limit=limit)
            
            scraped_count = 0
            for submission in posts:
                try:
                    # Check if post contains keywords
                    if filter_keywords:
                        text_to_check = f"{submission.title} {submission.selftext}"
                        if not self._contains_keywords(text_to_check):
                            continue
                    
                    post_data = self._extract_post_data(submission)
                    post_data['subreddit'] = subreddit_name
                    
                    scraped_count += 1
                    yield post_data
                    
                except Exception as e:
                    logger.error(f"Error processing post {submission.id}: {str(e)}")
                    continue
            
            logger.info(f"Scraped {scraped_count} posts from r/{subreddit_name}")
            
        except Exception as e:
            logger.error(f"Failed to scrape subreddit {subreddit_name}: {str(e)}")
            raise
    
    def _extract_post_data(self, submission: Submission) -> Dict:
        """Extract data from a Reddit submission."""
        return {
            'platform_post_id': submission.id,
            'title': submission.title,
            'content': submission.selftext,
            'url': f"https://www.reddit.com{submission.permalink}",
            'author_name': str(submission.author) if submission.author else '[deleted]',
            'author_id': submission.author.id if submission.author else None,
            'score': submission.score,
            'upvote_ratio': submission.upvote_ratio,
            'num_comments': submission.num_comments,
            'created_utc': datetime.fromtimestamp(submission.created_utc),
            'is_video': submission.is_video,
            'is_original_content': submission.is_original_content,
            'link_flair_text': submission.link_flair_text,
            'keywords': self._extract_keywords(f"{submission.title} {submission.selftext}")
        }
    
    def scrape_post_comments(
        self, 
        post_id: str,
        limit: int = None,
        filter_keywords: bool = False
    ) -> Generator[Dict, None, None]:
        """
        Scrape comments from a post.
        
        Args:
            post_id: Reddit post ID
            limit: Maximum number of comments to fetch
            filter_keywords: Whether to filter by keywords
            
        Yields:
            Dictionary containing comment data
        """
        try:
            submission = self._safe_request(self.reddit.submission, id=post_id)
            
            # Expand comment forest
            submission.comments.replace_more(limit=limit)
            
            for comment in submission.comments.list():
                try:
                    if isinstance(comment, Comment):
                        # Check if comment contains keywords
                        if filter_keywords and not self._contains_keywords(comment.body):
                            continue
                        
                        comment_data = self._extract_comment_data(comment, post_id)
                        yield comment_data
                        
                except Exception as e:
                    logger.error(f"Error processing comment {comment.id}: {str(e)}")
                    continue
                    
        except Exception as e:
            logger.error(f"Failed to scrape comments for post {post_id}: {str(e)}")
            raise
    
    def _extract_comment_data(self, comment: Comment, post_id: str) -> Dict:
        """Extract data from a Reddit comment."""
        return {
            'platform_comment_id': comment.id,
            'post_id': post_id,
            'parent_id': comment.parent_id,
            'content': comment.body,
            'author_name': str(comment.author) if comment.author else '[deleted]',
            'author_id': comment.author.id if comment.author else None,
            'score': comment.score,
            'created_utc': datetime.fromtimestamp(comment.created_utc),
            'is_submitter': comment.is_submitter,
            'keywords': self._extract_keywords(comment.body)
        }
    
    def scrape_user_posts(
        self, 
        username: str,
        limit: int = 100,
        filter_keywords: bool = True
    ) -> Generator[Dict, None, None]:
        """
        Scrape posts from a specific user.
        
        Args:
            username: Reddit username
            limit: Maximum number of posts to fetch
            filter_keywords: Whether to filter by keywords
            
        Yields:
            Dictionary containing post data
        """
        try:
            user = self._safe_request(self.reddit.redditor, username)
            
            for submission in user.submissions.new(limit=limit):
                try:
                    # Check if post contains keywords
                    if filter_keywords:
                        text_to_check = f"{submission.title} {submission.selftext}"
                        if not self._contains_keywords(text_to_check):
                            continue
                    
                    post_data = self._extract_post_data(submission)
                    yield post_data
                    
                except Exception as e:
                    logger.error(f"Error processing user post {submission.id}: {str(e)}")
                    continue
                    
        except Exception as e:
            logger.error(f"Failed to scrape user {username}: {str(e)}")
            raise
    
    def search_posts(
        self,
        query: str,
        subreddit: Optional[str] = None,
        sort: str = 'relevance',
        time_filter: str = 'all',
        limit: int = 100
    ) -> Generator[Dict, None, None]:
        """
        Search Reddit posts.
        
        Args:
            query: Search query
            subreddit: Limit search to specific subreddit
            sort: Sort method (relevance, hot, top, new, comments)
            time_filter: Time filter (hour, day, week, month, year, all)
            limit: Maximum number of results
            
        Yields:
            Dictionary containing post data
        """
        try:
            if subreddit:
                search_target = self._safe_request(self.reddit.subreddit, subreddit)
            else:
                search_target = self.reddit.subreddit('all')
            
            results = search_target.search(
                query,
                sort=sort,
                time_filter=time_filter,
                limit=limit
            )
            
            for submission in results:
                try:
                    post_data = self._extract_post_data(submission)
                    yield post_data
                except Exception as e:
                    logger.error(f"Error processing search result {submission.id}: {str(e)}")
                    continue
                    
        except Exception as e:
            logger.error(f"Search failed for query '{query}': {str(e)}")
            raise
    
    def save_post_to_database(self, post_data: Dict) -> Optional[int]:
        """
        Save post to database.
        
        Args:
            post_data: Dictionary containing post data
            
        Returns:
            Post ID if saved successfully
        """
        with get_session() as session:
            try:
                # Check if post already exists
                existing_post = session.query(Post).filter_by(
                    platform_id=self.platform.id,
                    platform_post_id=post_data['platform_post_id']
                ).first()
                
                if existing_post:
                    # Update existing post
                    existing_post.score = post_data['score']
                    existing_post.comment_count = post_data['num_comments']
                    existing_post.updated_at = datetime.utcnow()
                    session.commit()
                    return existing_post.id
                
                # Get or create author
                author = None
                if post_data.get('author_id'):
                    author = session.query(Author).filter_by(
                        platform_id=self.platform.id,
                        platform_user_id=post_data['author_id']
                    ).first()
                    
                    if not author:
                        author = Author(
                            username=post_data['author_name'],
                            platform_id=self.platform.id,
                            platform_user_id=post_data['author_id']
                        )
                        session.add(author)
                        session.flush()
                
                # Create new post
                new_post = Post(
                    platform_id=self.platform.id,
                    author_id=author.id if author else None,
                    platform_post_id=post_data['platform_post_id'],
                    title=post_data['title'],
                    content=post_data['content'],
                    url=post_data['url'],
                    subreddit=post_data.get('subreddit'),
                    score=post_data['score'],
                    comment_count=post_data['num_comments'],
                    posted_at=post_data['created_utc'],
                    extra_metadata={
                        'upvote_ratio': post_data.get('upvote_ratio'),
                        'is_video': post_data.get('is_video'),
                        'is_original_content': post_data.get('is_original_content'),
                        'link_flair_text': post_data.get('link_flair_text')
                    }
                )
                session.add(new_post)
                session.flush()
                
                # Add keywords
                for keyword_text in post_data.get('keywords', []):
                    keyword = session.query(Keyword).filter_by(keyword=keyword_text).first()
                    if not keyword:
                        keyword = Keyword(keyword=keyword_text, category='electronics')
                        session.add(keyword)
                        session.flush()
                    new_post.keywords.append(keyword)
                
                session.commit()
                logger.debug(f"Saved post {post_data['platform_post_id']} to database")
                return new_post.id
                
            except Exception as e:
                session.rollback()
                logger.error(f"Failed to save post to database: {str(e)}")
                return None
    
    def save_comment_to_database(self, comment_data: Dict, post_id: int) -> Optional[int]:
        """
        Save comment to database.
        
        Args:
            comment_data: Dictionary containing comment data
            post_id: Database ID of the parent post
            
        Returns:
            Comment ID if saved successfully
        """
        with get_session() as session:
            try:
                # Check if comment already exists
                existing_comment = session.query(CommentModel).filter_by(
                    post_id=post_id,
                    platform_comment_id=comment_data['platform_comment_id']
                ).first()
                
                if existing_comment:
                    # Update existing comment
                    existing_comment.score = comment_data['score']
                    session.commit()
                    return existing_comment.id
                
                # Get or create author
                author = None
                if comment_data.get('author_id'):
                    author = session.query(Author).filter_by(
                        platform_id=self.platform.id,
                        platform_user_id=comment_data['author_id']
                    ).first()
                    
                    if not author:
                        author = Author(
                            username=comment_data['author_name'],
                            platform_id=self.platform.id,
                            platform_user_id=comment_data['author_id']
                        )
                        session.add(author)
                        session.flush()
                
                # Create new comment
                new_comment = CommentModel(
                    post_id=post_id,
                    author_id=author.id if author else None,
                    platform_comment_id=comment_data['platform_comment_id'],
                    content=comment_data['content'],
                    score=comment_data['score'],
                    posted_at=comment_data['created_utc']
                )
                session.add(new_comment)
                session.flush()
                
                # Add keywords
                for keyword_text in comment_data.get('keywords', []):
                    keyword = session.query(Keyword).filter_by(keyword=keyword_text).first()
                    if not keyword:
                        keyword = Keyword(keyword=keyword_text, category='electronics')
                        session.add(keyword)
                        session.flush()
                    new_comment.keywords.append(keyword)
                
                session.commit()
                logger.debug(f"Saved comment {comment_data['platform_comment_id']} to database")
                return new_comment.id
                
            except Exception as e:
                session.rollback()
                logger.error(f"Failed to save comment to database: {str(e)}")
                return None
    
    def scrape_and_save_subreddit(
        self,
        subreddit_name: str,
        sort: str = 'hot',
        time_filter: str = 'day',
        limit: int = 100,
        include_comments: bool = True,
        max_comments_per_post: int = 50
    ) -> Dict[str, int]:
        """
        Scrape a subreddit and save to database.
        
        Args:
            subreddit_name: Name of the subreddit
            sort: Sort method for posts
            time_filter: Time filter for posts
            limit: Maximum number of posts
            include_comments: Whether to scrape comments
            max_comments_per_post: Maximum comments per post
            
        Returns:
            Dictionary with scraping statistics
        """
        stats = {
            'posts_scraped': 0,
            'posts_saved': 0,
            'comments_scraped': 0,
            'comments_saved': 0,
            'errors': 0
        }
        
        # Create scraping log
        with get_session() as session:
            log = ScrapingLog(
                platform_id=self.platform.id,
                scraping_type='subreddit',
                started_at=datetime.utcnow()
            )
            session.add(log)
            session.commit()
            log_id = log.id
        
        try:
            # Scrape posts
            for post_data in self.scrape_subreddit_posts(
                subreddit_name, sort, time_filter, limit
            ):
                stats['posts_scraped'] += 1
                
                # Save post
                post_id = self.save_post_to_database(post_data)
                if post_id:
                    stats['posts_saved'] += 1
                    
                    # Scrape comments if requested
                    if include_comments and post_data['num_comments'] > 0:
                        try:
                            comment_count = 0
                            for comment_data in self.scrape_post_comments(
                                post_data['platform_post_id'],
                                limit=max_comments_per_post
                            ):
                                stats['comments_scraped'] += 1
                                comment_id = self.save_comment_to_database(comment_data, post_id)
                                if comment_id:
                                    stats['comments_saved'] += 1
                                
                                comment_count += 1
                                if comment_count >= max_comments_per_post:
                                    break
                                    
                        except Exception as e:
                            logger.error(f"Failed to scrape comments for post {post_data['platform_post_id']}: {str(e)}")
                            stats['errors'] += 1
                else:
                    stats['errors'] += 1
            
            # Update scraping log
            with get_session() as session:
                log = session.query(ScrapingLog).get(log_id)
                log.completed_at = datetime.utcnow()
                log.duration_seconds = (log.completed_at - log.started_at).total_seconds()
                log.items_scraped = stats['posts_scraped'] + stats['comments_scraped']
                log.items_new = stats['posts_saved'] + stats['comments_saved']
                log.errors_count = stats['errors']
                log.status = 'completed'
                session.commit()
            
            logger.info(f"Scraping completed for r/{subreddit_name}: {stats}")
            return stats
            
        except Exception as e:
            # Update scraping log with error
            with get_session() as session:
                log = session.query(ScrapingLog).get(log_id)
                log.completed_at = datetime.utcnow()
                log.status = 'failed'
                log.error_message = str(e)
                session.commit()
            
            logger.error(f"Scraping failed for r/{subreddit_name}: {str(e)}")
            raise
    
    def scrape_multiple_subreddits(
        self,
        subreddits: Optional[List[str]] = None,
        **kwargs
    ) -> Dict[str, Dict[str, int]]:
        """
        Scrape multiple subreddits.
        
        Args:
            subreddits: List of subreddit names
            **kwargs: Arguments to pass to scrape_and_save_subreddit
            
        Returns:
            Dictionary with statistics for each subreddit
        """
        if not subreddits:
            subreddits = self.config.get('subreddits', [])
        
        results = {}
        for subreddit in subreddits:
            try:
                logger.info(f"Starting scrape for r/{subreddit}")
                stats = self.scrape_and_save_subreddit(subreddit, **kwargs)
                results[subreddit] = stats
                
                # Add delay between subreddits
                time.sleep(2)
                
            except Exception as e:
                logger.error(f"Failed to scrape r/{subreddit}: {str(e)}")
                results[subreddit] = {'error': str(e)}
        
        return results