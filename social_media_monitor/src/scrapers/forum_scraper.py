import time
import requests
from bs4 import BeautifulSoup
from datetime import datetime, timedelta
from typing import List, Dict, Optional, Set
from urllib.parse import urljoin, urlparse
import re
from fake_useragent import UserAgent
import cloudscraper
import urllib3
import ssl
from ..database.database import get_session
from ..database.models import Platform, Author, Post, Comment as CommentModel, Keyword, ScrapingLog
from ..utils.config import get_config
from ..utils.logger import get_logger

# Disable SSL warnings for sites with certificate issues
urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

logger = get_logger(__name__)

class ForumScraper:
    """Generic forum scraper for electronics forums like AVR Freaks."""
    
    # Electronics keywords to filter content
    DEFAULT_KEYWORDS = {
        # AVR specific
        'avr', 'atmega', 'attiny', 'atmel', 'avr-gcc', 'avrdude', 'atmel studio',
        'atmega328', 'atmega2560', 'atmega32u4', 'attiny85', 'attiny84',
        
        # Microcontrollers
        'arduino', 'esp32', 'esp8266', 'stm32', 'pic', 'arm', 'cortex',
        'raspberry pi', 'teensy', 'nodemcu',
        
        # Electronics
        'circuit', 'pcb', 'schematic', 'breadboard', 'soldering',
        'oscilloscope', 'multimeter', 'power supply', 'voltage', 'current',
        'resistor', 'capacitor', 'transistor', 'mosfet', 'led', 'sensor',
        
        # Programming
        'c programming', 'assembly', 'embedded', 'firmware', 'bootloader',
        'interrupt', 'timer', 'uart', 'spi', 'i2c', 'adc', 'pwm'
    }
    
    def __init__(self, forum_config: Dict, keywords: Optional[Set[str]] = None):
        """
        Initialize forum scraper.
        
        Args:
            forum_config: Configuration for specific forum
            keywords: Set of keywords to filter by
        """
        self.config = forum_config
        self.keywords = keywords or self.DEFAULT_KEYWORDS
        self.base_url = forum_config.get('base_url', 'https://www.avrfreaks.net')
        self.forum_name = forum_config.get('name', 'AVR Freaks')
        self.platform_id = None
        
        # Create session with SSL verification disabled for problematic sites
        self.session = requests.Session()
        
        # Create adapter with SSL disabled
        from requests.adapters import HTTPAdapter
        class SSLAdapter(HTTPAdapter):
            def init_poolmanager(self, *args, **kwargs):
                ctx = ssl.create_default_context()
                ctx.check_hostname = False
                ctx.verify_mode = ssl.CERT_NONE
                kwargs['ssl_context'] = ctx
                return super().init_poolmanager(*args, **kwargs)
        
        adapter = SSLAdapter()
        self.session.mount('https://', adapter)
        self.session.mount('http://', adapter)
        
        # Use cloudscraper for cloudflare protection
        self.scraper = cloudscraper.create_scraper()
        
        self.ua = UserAgent()
        self.headers = {
            'User-Agent': self.ua.random,
            'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,image/webp,*/*;q=0.8',
            'Accept-Language': 'en-US,en;q=0.5',
            'Accept-Encoding': 'gzip, deflate, br',
            'Connection': 'keep-alive',
            'Upgrade-Insecure-Requests': '1'
        }
        
        self._initialize_database()
    
    def _initialize_database(self):
        """Initialize database platform."""
        with get_session() as session:
            platform = session.query(Platform).filter_by(name=self.forum_name).first()
            if not platform:
                platform = Platform(
                    name=self.forum_name,
                    type='forum',
                    base_url=self.base_url
                )
                session.add(platform)
                session.commit()
                logger.info(f"Created {self.forum_name} platform in database")
            self.platform_id = platform.id
    
    def get_page(self, url: str) -> Optional[BeautifulSoup]:
        """
        Fetch and parse a page.
        
        Args:
            url: URL to fetch
            
        Returns:
            BeautifulSoup object or None if failed
        """
        try:
            # Try with regular session first (with SSL disabled via adapter)
            response = self.session.get(url, headers=self.headers, timeout=30)
            response.raise_for_status()
            return BeautifulSoup(response.content, 'lxml')
        except Exception as e:
            logger.warning(f"Regular session failed for {url}: {e}")
            # Fallback to cloudscraper (handles Cloudflare and other protections)
            try:
                response = self.scraper.get(url, headers=self.headers, timeout=30)
                response.raise_for_status()
                return BeautifulSoup(response.content, 'lxml')
            except Exception as e2:
                logger.error(f"Error fetching {url}: {e2}")
                return None
    
    def scrape_avrfreaks_topics(self, max_pages: int = 5) -> List[Dict]:
        """
        Scrape topics from AVR Freaks forum.
        
        Args:
            max_pages: Maximum number of pages to scrape
            
        Returns:
            List of topic dictionaries
        """
        topics = []
        
        # Common forum sections to check
        sections = [
            '/forum/avr-microcontrollers',
            '/forum/megaavr-and-tinyavr',
            '/forum/avr-programming',
            '/forum/avr-c-programming',
            '/forum/avr-assembly',
            '/forum/avr-studio-software',
            '/forum/general-electronics'
        ]
        
        for section in sections:
            logger.info(f"Scraping section: {section}")
            
            for page in range(1, max_pages + 1):
                # Build URL with pagination
                if '?' in section:
                    url = f"{self.base_url}{section}&page={page}"
                else:
                    url = f"{self.base_url}{section}?page={page}"
                
                soup = self.get_page(url)
                if not soup:
                    continue
                
                # Try different selectors for topics
                topic_selectors = [
                    'div.topic-item',
                    'tr.topic-row',
                    'div.forum-topic',
                    'article.topic',
                    'li.topic-list-item'
                ]
                
                found_topics = False
                for selector in topic_selectors:
                    topic_elements = soup.select(selector)
                    if topic_elements:
                        found_topics = True
                        for element in topic_elements:
                            topic = self._parse_topic(element, section)
                            if topic and self._contains_keywords(topic.get('title', '') + ' ' + topic.get('content', '')):
                                topics.append(topic)
                        break
                
                if not found_topics:
                    logger.warning(f"No topics found with known selectors for {url}")
                
                # Rate limiting
                time.sleep(2)
        
        logger.info(f"Scraped {len(topics)} electronics-related topics")
        return topics
    
    def _parse_topic(self, element, section: str) -> Optional[Dict]:
        """
        Parse a topic element.
        
        Args:
            element: BeautifulSoup element
            section: Forum section
            
        Returns:
            Topic dictionary or None
        """
        try:
            # Try different selectors for title
            title_selectors = ['a.topic-title', 'h3 a', 'a.title', '.topic-link']
            title = None
            url = None
            
            for selector in title_selectors:
                title_elem = element.select_one(selector)
                if title_elem:
                    title = title_elem.get_text(strip=True)
                    url = title_elem.get('href')
                    if url and not url.startswith('http'):
                        url = urljoin(self.base_url, url)
                    break
            
            if not title:
                return None
            
            # Try to get author
            author_selectors = ['span.author', 'a.username', '.topic-author']
            author = None
            for selector in author_selectors:
                author_elem = element.select_one(selector)
                if author_elem:
                    author = author_elem.get_text(strip=True)
                    break
            
            # Try to get stats
            replies = self._extract_number(element, ['span.replies', '.reply-count', '.posts'])
            views = self._extract_number(element, ['span.views', '.view-count'])
            
            # Try to get date
            date_selectors = ['time', 'span.date', '.topic-date']
            posted_at = None
            for selector in date_selectors:
                date_elem = element.select_one(selector)
                if date_elem:
                    date_str = date_elem.get('datetime') or date_elem.get_text(strip=True)
                    posted_at = self._parse_date(date_str)
                    if posted_at:
                        break
            
            return {
                'title': title,
                'url': url,
                'author': author or 'Unknown',
                'section': section,
                'replies': replies,
                'views': views,
                'posted_at': posted_at or datetime.utcnow(),
                'content': ''  # Will be filled when fetching full topic
            }
            
        except Exception as e:
            logger.error(f"Error parsing topic: {e}")
            return None
    
    def _extract_number(self, element, selectors: List[str]) -> int:
        """Extract number from element using multiple selectors."""
        for selector in selectors:
            elem = element.select_one(selector)
            if elem:
                text = elem.get_text(strip=True)
                # Extract number from text like "5 replies" or "1.2K views"
                match = re.search(r'([\d.]+)([kK])?', text)
                if match:
                    num = float(match.group(1))
                    if match.group(2):  # K suffix
                        num *= 1000
                    return int(num)
        return 0
    
    def _parse_date(self, date_str: str) -> Optional[datetime]:
        """Parse various date formats."""
        if not date_str:
            return None
        
        # Common date patterns
        patterns = [
            '%Y-%m-%d %H:%M:%S',
            '%Y-%m-%dT%H:%M:%S',
            '%d %b %Y',
            '%B %d, %Y',
            '%m/%d/%Y'
        ]
        
        for pattern in patterns:
            try:
                return datetime.strptime(date_str, pattern)
            except:
                continue
        
        # Handle relative dates like "2 hours ago"
        if 'ago' in date_str.lower():
            return self._parse_relative_date(date_str)
        
        return None
    
    def _parse_relative_date(self, date_str: str) -> Optional[datetime]:
        """Parse relative dates like '2 hours ago'."""
        now = datetime.utcnow()
        
        # Extract number and unit
        match = re.search(r'(\d+)\s*(minute|hour|day|week|month|year)', date_str.lower())
        if match:
            num = int(match.group(1))
            unit = match.group(2)
            
            if unit == 'minute':
                return now - timedelta(minutes=num)
            elif unit == 'hour':
                return now - timedelta(hours=num)
            elif unit == 'day':
                return now - timedelta(days=num)
            elif unit == 'week':
                return now - timedelta(weeks=num)
            elif unit == 'month':
                return now - timedelta(days=num * 30)
            elif unit == 'year':
                return now - timedelta(days=num * 365)
        
        return None
    
    def fetch_topic_content(self, topic_url: str) -> Optional[Dict]:
        """
        Fetch full content of a topic.
        
        Args:
            topic_url: URL of the topic
            
        Returns:
            Dictionary with content and comments
        """
        soup = self.get_page(topic_url)
        if not soup:
            return None
        
        content = {'posts': []}
        
        # Try different selectors for posts
        post_selectors = [
            'div.post',
            'article.message',
            'div.forum-post',
            'li.post-item'
        ]
        
        for selector in post_selectors:
            posts = soup.select(selector)
            if posts:
                for post in posts:
                    post_data = self._parse_post(post)
                    if post_data:
                        content['posts'].append(post_data)
                break
        
        return content
    
    def _parse_post(self, element) -> Optional[Dict]:
        """Parse a post/comment element."""
        try:
            # Get author
            author_elem = element.select_one('.username, .author, .post-author')
            author = author_elem.get_text(strip=True) if author_elem else 'Unknown'
            
            # Get content
            content_elem = element.select_one('.post-content, .message-content, .post-body')
            content = content_elem.get_text(strip=True) if content_elem else ''
            
            # Get date
            date_elem = element.select_one('time, .post-date')
            posted_at = None
            if date_elem:
                date_str = date_elem.get('datetime') or date_elem.get_text(strip=True)
                posted_at = self._parse_date(date_str)
            
            return {
                'author': author,
                'content': content,
                'posted_at': posted_at or datetime.utcnow()
            }
            
        except Exception as e:
            logger.error(f"Error parsing post: {e}")
            return None
    
    def _contains_keywords(self, text: str) -> bool:
        """Check if text contains any electronics keywords."""
        text_lower = text.lower()
        return any(keyword.lower() in text_lower for keyword in self.keywords)
    
    def save_topic_to_database(self, topic_data: Dict) -> Optional[int]:
        """Save topic to database."""
        with get_session() as session:
            try:
                # Check if topic exists
                existing_post = session.query(Post).filter_by(
                    platform_id=self.platform_id,
                    url=topic_data['url']
                ).first()
                
                if existing_post:
                    # Update metrics
                    existing_post.view_count = topic_data.get('views', 0)
                    existing_post.comment_count = topic_data.get('replies', 0)
                    existing_post.updated_at = datetime.utcnow()
                    session.commit()
                    return existing_post.id
                
                # Get or create author
                author = session.query(Author).filter_by(
                    platform_id=self.platform_id,
                    username=topic_data['author']
                ).first()
                
                if not author:
                    author = Author(
                        username=topic_data['author'],
                        platform_id=self.platform_id
                    )
                    session.add(author)
                    session.flush()
                
                # Create post
                post = Post(
                    platform_id=self.platform_id,
                    author_id=author.id,
                    platform_post_id=topic_data['url'].split('/')[-1],  # Use last part of URL as ID
                    title=topic_data['title'],
                    content=topic_data.get('content', ''),
                    url=topic_data['url'],
                    forum_section=topic_data.get('section', ''),
                    view_count=topic_data.get('views', 0),
                    comment_count=topic_data.get('replies', 0),
                    posted_at=topic_data['posted_at'],
                    scraped_at=datetime.utcnow()
                )
                
                session.add(post)
                session.commit()
                
                logger.info(f"Saved topic: {topic_data['title']}")
                return post.id
                
            except Exception as e:
                logger.error(f"Error saving topic to database: {e}")
                session.rollback()
                return None
    
    def scrape_forum(self, max_pages: int = 5, fetch_full_content: bool = False):
        """
        Main method to scrape forum.
        
        Args:
            max_pages: Maximum pages per section
            fetch_full_content: Whether to fetch full topic content
        """
        logger.info(f"Starting {self.forum_name} forum scraping...")
        
        topics = self.scrape_avrfreaks_topics(max_pages)
        saved_count = 0
        
        for topic in topics:
            # Optionally fetch full content
            if fetch_full_content and topic['url']:
                content = self.fetch_topic_content(topic['url'])
                if content:
                    topic['content'] = '\n'.join([p['content'] for p in content.get('posts', [])])
                time.sleep(2)  # Rate limiting
            
            # Save to database
            if self.save_topic_to_database(topic):
                saved_count += 1
        
        # Log scraping session
        with get_session() as session:
            log_entry = ScrapingLog(
                platform_id=self.platform_id,
                items_scraped=len(topics),
                items_new=saved_count,
                status='completed'
            )
            session.add(log_entry)
            session.commit()
        
        logger.info(f"Forum scraping completed. Saved {saved_count} topics")
        return saved_count