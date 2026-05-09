#!/usr/bin/env python3
"""
Dedicated Selenium-based scraper for AVR Freaks forum.
This runs as a separate process and feeds data into the main database.
"""

import sys
import time
import re
import random
from pathlib import Path
from datetime import datetime, timedelta
from typing import List, Dict, Optional
from urllib.parse import urljoin

# Selenium imports
from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.common.exceptions import TimeoutException, NoSuchElementException
from selenium.webdriver.chrome.service import Service
from selenium.webdriver.chrome.options import Options
from webdriver_manager.chrome import ChromeDriverManager

# Add src to path for database access
sys.path.insert(0, str(Path(__file__).parent))

from src.database.database import get_session
from src.database.models import Platform, Author, Post, Comment as CommentModel, ScrapingLog
from src.utils.logger import get_logger
from microchip_keywords import MICROCHIP_KEYWORDS

logger = get_logger(__name__)

class AVRFreaksSeleniumScraper:
    """Selenium-based scraper for AVR Freaks forum."""
    
    BASE_URL = "https://www.avrfreaks.net"
    
    # Updated URL structure - using the public search interface
    # The old /forum/ URLs require login, but /s/ is public
    SEARCH_URL = "https://www.avrfreaks.net/s/"
    
    # Just use the main latest posts feed - no need for separate sections
    FORUM_SECTIONS = [
        "?selectedlist=section1",  # Latest posts from all sections
    ]
    
    # Use Microchip Technology specific keywords
    KEYWORDS = MICROCHIP_KEYWORDS
    
    def __init__(self, headless: bool = False):
        """
        Initialize Selenium scraper.
        
        Args:
            headless: Run browser in headless mode
        """
        self.driver = None
        self.headless = headless
        self.platform_id = None
        self._setup_driver()
        self._initialize_database()
    
    def _setup_driver(self):
        """Set up Chrome WebDriver with options."""
        try:
            options = Options()
            
            # STEALTH MODE - Avoid bot detection
            options.add_argument('--disable-blink-features=AutomationControlled')
            options.add_experimental_option("excludeSwitches", ["enable-automation"])
            options.add_experimental_option('useAutomationExtension', False)
            
            # Remove webdriver property
            options.add_argument("--disable-dev-shm-usage")
            options.add_argument("--no-sandbox")
            options.add_argument("--disable-web-security")
            options.add_argument("--disable-features=VizDisplayCompositor")
            
            # Start maximized like a real user
            options.add_argument("--start-maximized")
            
            # Handle SSL certificate issues
            options.add_argument('--ignore-certificate-errors')
            options.add_argument('--ignore-ssl-errors')
            options.add_argument('--allow-insecure-localhost')
            
            # More realistic user agent
            options.add_argument('user-agent=Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36')
            
            # Headless mode
            if self.headless:
                options.add_argument('--headless')
                options.add_argument('--window-size=1920,1080')
            
            # Initialize driver with automatic driver management
            driver_path = ChromeDriverManager().install()
            # Fix path issue on Windows
            if '/' in driver_path and sys.platform == 'win32':
                driver_path = driver_path.replace('/', '\\')
                # Extract the actual exe path
                if 'chromedriver-win32' in driver_path:
                    driver_path = driver_path.replace('\\THIRD_PARTY_NOTICES.chromedriver', '\\chromedriver.exe')
            
            logger.info(f"Using ChromeDriver at: {driver_path}")
            service = Service(driver_path)
            self.driver = webdriver.Chrome(service=service, options=options)
            
            # Set page load timeout
            self.driver.set_page_load_timeout(30)
            
            # Remove webdriver property to avoid detection
            self.driver.execute_script("Object.defineProperty(navigator, 'webdriver', {get: () => undefined})")
            
            # Add human-like viewport
            self.driver.execute_script("window.scrollTo(0, 0);")
            
            logger.info("Chrome WebDriver initialized successfully with stealth mode")
            
        except Exception as e:
            logger.error(f"Failed to initialize WebDriver: {e}")
            raise
    
    def _initialize_database(self):
        """Initialize database platform for AVR Freaks."""
        with get_session() as session:
            platform = session.query(Platform).filter_by(name='AVR Freaks').first()
            if not platform:
                platform = Platform(
                    name='AVR Freaks',
                    type='forum',
                    base_url=self.BASE_URL
                )
                session.add(platform)
                session.commit()
                logger.info("Created AVR Freaks platform in database")
            self.platform_id = platform.id
    
    def navigate_to_page(self, url: str) -> bool:
        """
        Navigate to a URL and wait for page load.
        
        Args:
            url: URL to navigate to
            
        Returns:
            True if successful, False otherwise
        """
        try:
            logger.info(f"Navigating to: {url}")
            self.driver.get(url)
            
            # Add random delay to seem more human
            time.sleep(random.uniform(1, 3))
            
            # Wait for page to load (adjust selector as needed)
            WebDriverWait(self.driver, 10).until(
                EC.presence_of_element_located((By.TAG_NAME, "body"))
            )
            
            # Scroll a bit like a human would
            self.driver.execute_script("window.scrollTo(0, 300);")
            time.sleep(random.uniform(0.5, 1.5))
            self.driver.execute_script("window.scrollTo(0, 0);")
            
            # Check if we got redirected or blocked
            current_url = self.driver.current_url
            if "login" in current_url.lower() or "signin" in current_url.lower():
                logger.warning(f"Redirected to login page: {current_url}")
                # Try to check if there's a "browse as guest" option
                return False
            
            return True
            
        except TimeoutException:
            logger.error(f"Timeout loading page: {url}")
            return False
        except Exception as e:
            logger.error(f"Error navigating to {url}: {e}")
            return False
    
    def scrape_forum_section(self, section_filter: str, max_pages: int = 3) -> List[Dict]:
        """
        Scrape topics from a forum section.
        
        Args:
            section_filter: Query parameters for filtering
            max_pages: Maximum pages to scrape
            
        Returns:
            List of topic dictionaries
        """
        topics = []
        
        for page in range(1, max_pages + 1):
            # Build URL with pagination - offset increases by 20 per page
            offset = (page - 1) * 20
            page_url = f"{self.SEARCH_URL}{section_filter}&page={page}&offset={offset}"
            
            # Make sure we have the right format
            if "?" not in page_url:
                page_url = page_url.replace("&", "?", 1)
            
            if not self.navigate_to_page(page_url):
                continue
            
            # Wait for Lightning Web Components to load
            try:
                # Wait for any Lightning component to be present
                WebDriverWait(self.driver, 10).until(
                    EC.presence_of_element_located((By.TAG_NAME, "lightning-layout"))
                )
                logger.info("Lightning Web Components detected, waiting for full load...")
                time.sleep(3)  # Additional wait for dynamic content
            except TimeoutException:
                logger.warning("No Lightning Web Components found, trying standard selectors")
                time.sleep(2)
            
            # Try different selectors for topic lists
            # Based on debug output, we know there are div.post-title elements
            # We need to find the parent containers that hold complete post info
            topic_selectors = [
                # Try to find parent containers of post-title divs
                "div.post-title",  # We know these exist from debug
            ]
            
            topic_elements = []
            # Use XPATH with exact class match since CSS selector doesn't work
            try:
                # Use exact class match XPATH since that's what works
                title_elements = self.driver.find_elements(By.XPATH, "//div[@class='post-title']")
                
                if title_elements:
                    logger.info(f"Found {len(title_elements)} post title divs")
                    # Use the title elements directly since their parents are slot elements
                    # which don't work well with CSS selectors
                    for i, title_elem in enumerate(title_elements):
                        try:
                            # Check if the title has a link
                            link = title_elem.find_element(By.TAG_NAME, "a")
                            if link and link.text.strip():
                                # Use the title element itself as the container
                                # We'll extract other data by navigating from here
                                topic_elements.append(title_elem)
                                logger.debug(f"Added title element {i}: {link.text[:50]}...")
                        except Exception as e:
                            logger.debug(f"Error processing title element {i}: {e}")
                    
                    if topic_elements:
                        logger.info(f"Extracted {len(topic_elements)} post containers")
                else:
                    logger.warning("No post title divs found")
            except Exception as e:
                logger.error(f"Error finding post elements: {e}")
            
            if not topic_elements:
                logger.warning(f"No topics found on page {page} of {section_filter}")
                # Try to identify what's on the page
                self._debug_page_structure()
                continue
            
            for element in topic_elements:
                topic = self._extract_topic_data(element)
                if topic:
                    # Log what we extracted
                    logger.debug(f"Extracted topic: {topic.get('title', 'NO TITLE')[:60]}...")
                    # AVR Freaks is entirely focused on Microchip AVR products
                    # No need to filter - all posts are relevant
                    topic['section'] = section_filter
                    topics.append(topic)
                    logger.info(f"Added topic: {topic.get('title', '')[:60]}...")
                else:
                    logger.debug("Failed to extract topic data from element")
            
            # Rate limiting
            time.sleep(2)
        
        return topics
    
    def _extract_topic_data(self, element) -> Optional[Dict]:
        """
        Extract topic data from a Lightning Web Component element.
        
        Args:
            element: Selenium WebElement
            
        Returns:
            Topic dictionary or None
        """
        try:
            topic_data = {}
            
            # Log element details for debugging
            element_tag = element.tag_name
            element_class = element.get_attribute('class') or ''
            logger.debug(f"Processing element: <{element_tag} class='{element_class[:50]}...'>")
            
            # We're now passing post-title divs directly
            if 'post-title' in element_class:
                # Element is the post-title div itself
                title_selectors = ["a"]  # Look for direct link child
                logger.debug("Element is post-title div, looking for direct link")
            else:
                # Shouldn't happen with our current approach, but keep as fallback
                title_selectors = [
                    "div.post-title a",
                    ".post-title a",
                    "a"
                ]
                logger.debug("Element is not post-title, searching for links")
            
            for selector in title_selectors:
                try:
                    title_elem = element.find_element(By.CSS_SELECTOR, selector)
                    topic_data['title'] = title_elem.text.strip()
                    topic_data['url'] = title_elem.get_attribute('href')
                    logger.debug(f"Found title with selector '{selector}': {topic_data['title'][:40]}...")
                    break
                except Exception as e:
                    logger.debug(f"Selector '{selector}' failed: {str(e)[:50]}")
                    continue
            
            if not topic_data.get('title'):
                logger.debug("No title found, returning None")
                return None
            
            # Author is in a link with data-type="userprofile"
            author_selectors = [
                "a[data-type='userprofile']",  # Primary selector based on HTML
                "div.post-author a",
                ".author-name a",
                ".username",
                "span.author"
            ]
            
            for selector in author_selectors:
                try:
                    author_elem = element.find_element(By.CSS_SELECTOR, selector)
                    topic_data['author'] = author_elem.text.strip()
                    break
                except:
                    continue
            
            if not topic_data.get('author'):
                topic_data['author'] = 'Unknown'
            
            # Statistics are in div.post-statistics span elements
            # Format: "Views: 123" or "Replies: 45"
            stats_selectors = [
                "div.post-statistics span",
                ".post-stats span",
                ".statistics span"
            ]
            
            try:
                stats_elements = element.find_elements(By.CSS_SELECTOR, "div.post-statistics span")
                for stat_elem in stats_elements:
                    text = stat_elem.text.strip()
                    if 'Views' in text:
                        match = re.search(r'(\d+)', text)
                        if match:
                            topic_data['views'] = int(match.group(1))
                    elif 'Replies' in text or 'Reply' in text:
                        match = re.search(r'(\d+)', text)
                        if match:
                            topic_data['replies'] = int(match.group(1))
            except:
                pass
            
            # Default values if not found
            if 'replies' not in topic_data:
                topic_data['replies'] = 0
            if 'views' not in topic_data:
                topic_data['views'] = 0
            
            # Date is in lightning-formatted-date-time element
            date_selectors = [
                "lightning-formatted-date-time",  # Primary selector based on HTML
                "time",
                ".post-date",
                "span.date"
            ]
            
            for selector in date_selectors:
                try:
                    date_elem = element.find_element(By.CSS_SELECTOR, selector)
                    # Try to get datetime attribute first, then title, then text
                    date_text = (date_elem.get_attribute('datetime') or 
                               date_elem.get_attribute('title') or 
                               date_elem.text)
                    topic_data['posted_at'] = self._parse_date(date_text)
                    break
                except:
                    continue
            
            if not topic_data.get('posted_at'):
                topic_data['posted_at'] = datetime.utcnow()
            
            return topic_data
            
        except Exception as e:
            logger.error(f"Error extracting topic data: {e}")
            return None
    
    def _extract_number(self, element, selectors: List[str]) -> int:
        """Extract number from element using multiple selectors."""
        for selector in selectors:
            try:
                elem = element.find_element(By.CSS_SELECTOR, selector)
                text = elem.text.strip()
                # Extract number from text
                match = re.search(r'(\d+)', text)
                if match:
                    return int(match.group(1))
            except:
                continue
        return 0
    
    def _parse_date(self, date_str: str) -> datetime:
        """Parse date string to datetime."""
        if not date_str:
            return datetime.utcnow()
        
        # Handle relative dates
        if 'ago' in date_str.lower():
            # Extract number and unit
            match = re.search(r'(\d+)\s*(minute|hour|day|week|month|year)', date_str.lower())
            if match:
                num = int(match.group(1))
                unit = match.group(2)
                
                if unit == 'minute':
                    return datetime.utcnow() - timedelta(minutes=num)
                elif unit == 'hour':
                    return datetime.utcnow() - timedelta(hours=num)
                elif unit == 'day':
                    return datetime.utcnow() - timedelta(days=num)
                elif unit == 'week':
                    return datetime.utcnow() - timedelta(weeks=num)
                elif unit == 'month':
                    return datetime.utcnow() - timedelta(days=num*30)
                elif unit == 'year':
                    return datetime.utcnow() - timedelta(days=num*365)
        
        # Try standard formats
        formats = [
            '%Y-%m-%d %H:%M:%S',
            '%Y-%m-%dT%H:%M:%S',
            '%d %b %Y',
            '%B %d, %Y',
            '%m/%d/%Y'
        ]
        
        for fmt in formats:
            try:
                return datetime.strptime(date_str, fmt)
            except:
                continue
        
        return datetime.utcnow()
    
    def _contains_keywords(self, text: str) -> bool:
        """Check if text contains electronics keywords."""
        text_lower = text.lower()
        return any(keyword in text_lower for keyword in self.KEYWORDS)
    
    def _debug_page_structure(self):
        """Debug helper to understand page structure."""
        try:
            # Log page title
            title = self.driver.title
            logger.info(f"Page title: {title}")
            
            # Check for Lightning Web Components
            lwc_checks = [
                ("Lightning layouts", "lightning-layout"),
                ("Lightning cards", "lightning-card"),
                ("Lightning elements with AVR attribute", "[c-cnx_avr_postshometable2_cnx_avr_postshometable2]"),
                ("Any element with cnx_avr", "[*|*='cnx_avr']"),
            ]
            
            for name, selector in lwc_checks:
                try:
                    elements = self.driver.find_elements(By.CSS_SELECTOR, selector)
                    if elements:
                        logger.info(f"Found {len(elements)} {name}")
                        # Log first element's HTML snippet
                        if elements[0]:
                            html_snippet = elements[0].get_attribute('outerHTML')[:200]
                            logger.info(f"  Sample: {html_snippet}...")
                except Exception as e:
                    logger.debug(f"Error checking {name}: {e}")
            
            # Check for common elements
            elements_to_check = [
                ("Links with '/s/question'", "a[href*='/s/question']"),
                ("Divs with 'post-title'", "div.post-title"),
                ("Divs with 'post'", "div[class*='post']"),
                ("Links with 'forum'", "a[href*='forum']"),
                ("Articles", "article"),
                ("Main content", "main, #main, .main-content"),
                ("Any links", "a"),
            ]
            
            for name, selector in elements_to_check:
                try:
                    count = len(self.driver.find_elements(By.CSS_SELECTOR, selector))
                    if count > 0:
                        logger.info(f"Found {count} {name}")
                except:
                    pass
            
            # Try to find ANY element that might be a post/topic
            # Look for common patterns
            possible_post_containers = self.driver.find_elements(By.XPATH, "//*[contains(@class, 'post') or contains(@class, 'topic') or contains(@class, 'question')]")
            if possible_post_containers:
                logger.info(f"Found {len(possible_post_containers)} possible post containers")
                for i, container in enumerate(possible_post_containers[:3]):  # Check first 3
                    classes = container.get_attribute('class')
                    tag = container.tag_name
                    logger.info(f"  Container {i}: <{tag} class='{classes}'>")
                    
        except Exception as e:
            logger.error(f"Error in debug: {e}")
    
    def fetch_post_comments(self, post_url: str, post_id: int) -> int:
        """
        Fetch comments for a specific post.
        
        Args:
            post_url: URL of the post
            post_id: Database ID of the post
            
        Returns:
            Number of comments saved
        """
        try:
            logger.info(f"Fetching comments for: {post_url}")
            
            if not self.navigate_to_page(post_url):
                logger.warning(f"Failed to navigate to post: {post_url}")
                return 0
            
            # Wait for comments to load
            time.sleep(3)
            
            # Try different selectors for comments
            comment_selectors = [
                "div.comment",
                "div.reply",
                "div.post-reply",
                "div.message",
                "article.message",
                "div[class*='comment']",
                "div[class*='reply']",
                "lightning-layout[class*='reply']",
                "lightning-layout[class*='comment']"
            ]
            
            comment_elements = []
            for selector in comment_selectors:
                try:
                    elements = self.driver.find_elements(By.CSS_SELECTOR, selector)
                    if elements:
                        logger.info(f"Found {len(elements)} potential comments with selector: {selector}")
                        comment_elements = elements
                        break
                except:
                    continue
            
            if not comment_elements:
                # Try XPATH for Lightning Web Components
                try:
                    # Look for any div that might be a comment/reply
                    elements = self.driver.find_elements(By.XPATH, "//div[contains(@class, 'reply') or contains(@class, 'comment') or contains(@class, 'response')]")
                    if elements:
                        logger.info(f"Found {len(elements)} potential comments with XPATH")
                        comment_elements = elements
                except:
                    pass
            
            if not comment_elements:
                logger.info(f"No comments found for post: {post_url}")
                return 0
            
            saved_comments = 0
            with get_session() as session:
                for i, element in enumerate(comment_elements[:20]):  # Limit to first 20 comments
                    try:
                        comment_data = self._extract_comment_data(element)
                        if comment_data:
                            # Check if comment already exists
                            existing = session.query(CommentModel).filter_by(
                                post_id=post_id,
                                platform_comment_id=comment_data['comment_id']
                            ).first()
                            
                            if not existing:
                                # Get or create author
                                author = session.query(Author).filter_by(
                                    platform_id=self.platform_id,
                                    username=comment_data['author']
                                ).first()
                                
                                if not author:
                                    author = Author(
                                        username=comment_data['author'],
                                        platform_id=self.platform_id
                                    )
                                    session.add(author)
                                    session.flush()
                                
                                # Create comment
                                comment = CommentModel(
                                    post_id=post_id,
                                    author_id=author.id,
                                    platform_comment_id=comment_data['comment_id'],
                                    content=comment_data['content'],
                                    posted_at=comment_data.get('posted_at', datetime.utcnow()),
                                    scraped_at=datetime.utcnow()
                                )
                                
                                session.add(comment)
                                saved_comments += 1
                                logger.debug(f"Saved comment {i+1} by {comment_data['author']}")
                    except Exception as e:
                        logger.error(f"Error saving comment {i}: {e}")
                
                # Update post comment count
                post = session.query(Post).filter_by(id=post_id).first()
                if post:
                    post.comment_count = session.query(CommentModel).filter_by(post_id=post_id).count()
                
                session.commit()
            
            logger.info(f"Saved {saved_comments} comments for post")
            return saved_comments
            
        except Exception as e:
            logger.error(f"Error fetching comments: {e}")
            return 0
    
    def _extract_comment_data(self, element) -> Optional[Dict]:
        """
        Extract data from a comment element.
        
        Args:
            element: Selenium WebElement
            
        Returns:
            Comment data dictionary or None
        """
        try:
            comment_data = {}
            
            # Generate a unique ID for the comment (using element position)
            try:
                comment_data['comment_id'] = element.get_attribute('id') or f"comment_{hash(element.text[:50])}"
            except:
                comment_data['comment_id'] = f"comment_{random.randint(1000000, 9999999)}"
            
            # Extract comment text
            content_selectors = [
                ".comment-content",
                ".reply-content",
                ".message-content",
                ".post-content",
                ".text-content",
                "div.content",
                "p"
            ]
            
            for selector in content_selectors:
                try:
                    content_elem = element.find_element(By.CSS_SELECTOR, selector)
                    comment_data['content'] = content_elem.text.strip()
                    if comment_data['content']:
                        break
                except:
                    continue
            
            # If no specific content element, try the whole element
            if not comment_data.get('content'):
                comment_data['content'] = element.text.strip()
            
            if not comment_data['content']:
                return None
            
            # Extract author
            author_selectors = [
                "a[data-type='userprofile']",
                ".author",
                ".username",
                ".comment-author",
                "a.author-link"
            ]
            
            for selector in author_selectors:
                try:
                    author_elem = element.find_element(By.CSS_SELECTOR, selector)
                    comment_data['author'] = author_elem.text.strip()
                    if comment_data['author']:
                        break
                except:
                    continue
            
            if not comment_data.get('author'):
                comment_data['author'] = 'Unknown'
            
            # Extract date
            date_selectors = [
                "lightning-formatted-date-time",
                "time",
                ".comment-date",
                ".date",
                "span.date"
            ]
            
            for selector in date_selectors:
                try:
                    date_elem = element.find_element(By.CSS_SELECTOR, selector)
                    date_text = (date_elem.get_attribute('datetime') or 
                               date_elem.get_attribute('title') or 
                               date_elem.text)
                    comment_data['posted_at'] = self._parse_date(date_text)
                    break
                except:
                    continue
            
            return comment_data
            
        except Exception as e:
            logger.error(f"Error extracting comment data: {e}")
            return None
    
    def save_topic_to_database(self, topic_data: Dict) -> Optional[int]:
        """
        Save topic to database.
        
        Args:
            topic_data: Topic dictionary
            
        Returns:
            Post ID if saved successfully, None otherwise
        """
        with get_session() as session:
            try:
                # Check if already exists
                existing = session.query(Post).filter_by(
                    platform_id=self.platform_id,
                    url=topic_data['url']
                ).first()
                
                if existing:
                    # Update stats and add content if missing
                    existing.view_count = topic_data.get('views', 0)
                    existing.comment_count = topic_data.get('replies', 0)
                    existing.updated_at = datetime.utcnow()
                    
                    # Extract content if missing
                    if not existing.content:
                        content = self._extract_and_save_post_content(existing.id)
                        if content:
                            existing.content = content
                    
                    session.commit()
                    return existing.id  # Return existing post ID
                
                # Create author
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
                    platform_post_id=topic_data['url'].split('/')[-1],
                    title=topic_data['title'],
                    url=topic_data['url'],
                    forum_section=topic_data.get('section', ''),
                    view_count=topic_data.get('views', 0),
                    comment_count=topic_data.get('replies', 0),
                    posted_at=topic_data['posted_at'],
                    scraped_at=datetime.utcnow()
                )
                
                session.add(post)
                session.flush()  # Get the post ID
                
                # Extract and save post content
                content = self._extract_and_save_post_content(post.id)
                if content:
                    post.content = content
                
                session.commit()
                
                logger.info(f"Saved topic: {topic_data['title']}")
                
                # Skip auto-analysis during scraping for speed
                # Sentiment analysis will be run separately after scraping
                # try:
                #     from src.ai.analysis_helper import analyze_post_if_available
                #     analyze_post_if_available(post.id, session)
                # except Exception as e:
                #     logger.debug(f"Auto-analysis not performed: {e}")
                
                return post.id  # Return the new post ID
                
            except Exception as e:
                logger.error(f"Error saving topic: {e}")
                session.rollback()
                return None
    
    def run_scraper(self, max_pages_per_section: int = 2, fetch_comments: bool = True):
        """
        Main scraping method.
        
        Args:
            max_pages_per_section: Max pages to scrape per forum section
            fetch_comments: Whether to fetch comments for each post
        """
        logger.info("Starting AVR Freaks Selenium scraper...")
        
        total_topics = 0
        saved_topics = 0
        total_comments = 0
        
        try:
            # First navigate to the public search page
            test_url = f"{self.SEARCH_URL}?selectedlist=section1"
            if self.navigate_to_page(test_url):
                logger.info("Successfully connected to AVR Freaks public interface")
            else:
                logger.warning("Could not access AVR Freaks - trying direct sections")
            
            # Scrape each forum section/filter
            for section_filter in self.FORUM_SECTIONS:
                logger.info(f"Scraping with filter: {section_filter}")
                
                topics = self.scrape_forum_section(section_filter, max_pages_per_section)
                total_topics += len(topics)
                
                for i, topic in enumerate(topics):
                    post_id = self.save_topic_to_database(topic)
                    if post_id:
                        saved_topics += 1
                        
                        # Fetch comments for all posts
                        if fetch_comments and topic.get('url'):
                            logger.info(f"Fetching content/comments for post {i+1}/{len(topics)}: {topic['title'][:50]}...")
                            comments_saved = self.fetch_post_comments(topic['url'], post_id)
                            total_comments += comments_saved
                            time.sleep(2)  # Rate limiting between posts
                
                # Rate limiting between sections
                time.sleep(3)
            
            # Log scraping session
            with get_session() as session:
                log_entry = ScrapingLog(
                    platform_id=self.platform_id,
                    items_scraped=total_topics,
                    items_new=saved_topics,
                    status='completed'
                )
                session.add(log_entry)
                session.commit()
            
            logger.info(f"Scraping completed. Topics: {saved_topics}/{total_topics}, Comments: {total_comments}")
            
        except Exception as e:
            logger.error(f"Scraping failed: {e}")
            
        finally:
            self.cleanup()
    
    def _extract_and_save_post_content(self, post_id: int) -> Optional[str]:
        """
        Extract and save the main post content from the current page.
        
        Args:
            post_id: Database ID of the post
            
        Returns:
            Extracted content string or None
        """
        try:
            # Get the post URL from database
            with get_session() as session:
                post = session.query(Post).filter_by(id=post_id).first()
                if not post:
                    return None
                
                post_url = post.url
            
            # Navigate to the post if we're not already there
            current_url = self.driver.current_url
            if current_url != post_url:
                if not self.navigate_to_page(post_url):
                    logger.warning(f"Failed to navigate to post: {post_url}")
                    return None
            
            # Wait for page to load
            time.sleep(2)
            
            # Try different selectors for post content on AVR Freaks
            content_selectors = [
                # Lightning Web Components used by AVR Freaks
                "div.slds-rich-text-editor__output",
                "div.cuf-body",
                "div.post-content",
                "div.message-content",
                "div.question-content",
                "article.message",
                "div[class*='content']",
                "div[class*='body']",
                "main div",
                "article div"
            ]
            
            content_text = None
            for selector in content_selectors:
                try:
                    elements = self.driver.find_elements(By.CSS_SELECTOR, selector)
                    for element in elements:
                        text = element.text.strip()
                        if len(text) > 50:  # Only consider substantial content
                            content_text = text[:10000]  # Limit to 10000 chars
                            logger.debug(f"Found content with selector '{selector}': {len(text)} chars")
                            break
                    if content_text:
                        break
                except Exception as e:
                    logger.debug(f"Selector '{selector}' failed: {e}")
                    continue
            
            # Fallback: try to get content from main element
            if not content_text:
                try:
                    main_elem = self.driver.find_element(By.TAG_NAME, "main")
                    main_text = main_elem.text.strip()
                    if len(main_text) > 100:
                        content_text = main_text[:5000]  # Smaller limit for main fallback
                        logger.debug(f"Using main fallback content: {len(main_text)} chars")
                except:
                    pass
            
            if content_text:
                logger.info(f"Extracted {len(content_text)} chars of content for post {post_id}")
                return content_text
            else:
                logger.warning(f"No content found for post {post_id}")
                return None
                
        except Exception as e:
            logger.error(f"Error extracting post content: {e}")
            return None
    
    def cleanup(self):
        """Clean up resources."""
        if self.driver:
            self.driver.quit()
            logger.info("WebDriver closed")

def main():
    """Main entry point for standalone scraper."""
    import argparse
    
    parser = argparse.ArgumentParser(description='AVR Freaks Selenium Scraper')
    parser.add_argument('--headless', action='store_true', help='Run in headless mode')
    parser.add_argument('--pages', type=int, default=2, help='Max pages per section')
    parser.add_argument('--no-comments', action='store_true', help='Skip fetching comments')
    args = parser.parse_args()
    
    try:
        scraper = AVRFreaksSeleniumScraper(headless=args.headless)
        scraper.run_scraper(
            max_pages_per_section=args.pages,
            fetch_comments=not args.no_comments
        )
    except Exception as e:
        logger.error(f"Fatal error: {e}")
        sys.exit(1)

if __name__ == "__main__":
    main()