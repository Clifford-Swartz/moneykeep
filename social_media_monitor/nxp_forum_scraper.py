#!/usr/bin/env python3
"""
NXP Community forum scraper using Selenium.
Scrapes posts from community.nxp.com to monitor competitor discussions.
"""

import sys
import time
import re
from pathlib import Path
from datetime import datetime, timedelta
from typing import List, Dict, Optional
from urllib.parse import urljoin, urlparse, parse_qs

from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.common.exceptions import TimeoutException, NoSuchElementException
from webdriver_manager.chrome import ChromeDriverManager
from selenium.webdriver.chrome.service import Service

# Add src to path for database access
sys.path.insert(0, str(Path(__file__).parent))

from src.database.database import get_session
from src.database.models import Platform, Author, Post, Comment as CommentModel, ScrapingLog
from src.utils.logger import get_logger

logger = get_logger(__name__)

class NXPForumScraper:
    """Selenium-based scraper for NXP Community forum."""

    BASE_URL = "https://community.nxp.com"

    # Main forum sections - use main page to get all recent activity
    FORUM_SECTIONS = [
        "",  # Main community page with all recent posts
    ]

    def __init__(self, headless: bool = True):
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
        """Set up Chrome WebDriver with stealth settings."""
        options = Options()

        if self.headless:
            options.add_argument('--headless')

        # Stealth mode settings
        options.add_argument('--disable-blink-features=AutomationControlled')
        options.add_experimental_option("excludeSwitches", ["enable-automation"])
        options.add_experimental_option('useAutomationExtension', False)
        options.add_argument('--disable-gpu')
        options.add_argument('--no-sandbox')
        options.add_argument('--disable-dev-shm-usage')
        options.add_argument('--window-size=1920,1080')
        options.add_argument('user-agent=Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36')

        # Language preference
        options.add_argument('--lang=en-US')

        try:
            # Get ChromeDriver
            driver_path = ChromeDriverManager().install()

            # Fix path for Windows
            if '/' in driver_path and sys.platform == 'win32':
                driver_path = driver_path.replace('/', '\\')
                # Handle the chromedriver-win32 subdirectory structure
                if 'chromedriver-win32' in driver_path:
                    # The actual chromedriver.exe is in the chromedriver-win32 subdirectory
                    driver_path = driver_path.replace('\\THIRD_PARTY_NOTICES.chromedriver', '\\chromedriver.exe')

            logger.info(f"Using ChromeDriver at: {driver_path}")

            # Create service
            service = Service(driver_path)

            # Create driver
            self.driver = webdriver.Chrome(service=service, options=options)

            # Execute stealth scripts
            self.driver.execute_cdp_cmd('Page.addScriptToEvaluateOnNewDocument', {
                'source': '''
                    Object.defineProperty(navigator, 'webdriver', {
                        get: () => undefined
                    })
                '''
            })

            logger.info("Chrome WebDriver initialized successfully for NXP Forum")

        except Exception as e:
            logger.error(f"Failed to initialize WebDriver: {e}")
            raise

    def _initialize_database(self):
        """Initialize database platform."""
        with get_session() as session:
            platform = session.query(Platform).filter_by(name='NXP Community').first()
            if not platform:
                platform = Platform(
                    name='NXP Community',
                    base_url=self.BASE_URL,
                    type='forum'
                )
                session.add(platform)
                session.commit()
            self.platform_id = platform.id
            logger.info(f"Platform initialized: NXP Community (ID: {self.platform_id})")

    def navigate_to_page(self, url: str) -> bool:
        """
        Navigate to URL with retry logic.

        Args:
            url: URL to navigate to

        Returns:
            True if successful
        """
        max_retries = 3

        # Ensure English language parameter
        if '?' in url:
            url += '&profile.language=en'
        else:
            url += '?profile.language=en'

        for attempt in range(max_retries):
            try:
                logger.info(f"Navigating to: {url}")
                self.driver.get(url)

                # Wait for page to load
                WebDriverWait(self.driver, 15).until(
                    EC.presence_of_element_located((By.TAG_NAME, "body"))
                )

                # Additional wait for dynamic content
                time.sleep(3)

                # Check if we need to handle cookie consent
                try:
                    cookie_button = self.driver.find_element(By.XPATH, "//button[contains(text(), 'Accept') or contains(@class, 'cookie-accept')]")
                    cookie_button.click()
                    logger.info("Accepted cookies")
                    time.sleep(1)
                except:
                    pass

                return True

            except TimeoutException:
                logger.warning(f"Timeout on attempt {attempt + 1}")
                if attempt < max_retries - 1:
                    time.sleep(5)

            except Exception as e:
                logger.error(f"Navigation error: {e}")
                return False

        return False

    def scrape_forum_section(self, section_path: str, max_pages: int = 2) -> List[Dict]:
        """
        Scrape a forum section.

        Args:
            section_path: Path to forum section
            max_pages: Maximum pages to scrape

        Returns:
            List of topic dictionaries
        """
        topics = []

        for page in range(1, max_pages + 1):
            # Construct URL with page parameter
            if page == 1:
                url = f"{self.BASE_URL}{section_path}"
            else:
                url = f"{self.BASE_URL}{section_path}/page/{page}"

            if not self.navigate_to_page(url):
                logger.warning(f"Failed to load page {page}")
                continue

            # Wait for posts to load
            time.sleep(5)

            # Find post elements - NXP uses Khoros/Lithium platform
            post_elements = []

            try:
                # NXP uses table rows for posts
                selector = "//tr[contains(@class, 'lia-list-row')]"
                elements = self.driver.find_elements(By.XPATH, selector)
                if elements:
                    logger.info(f"Found {len(elements)} posts on page {page}")
                    post_elements = elements

                if not post_elements:
                    logger.warning(f"No posts found on page {page}")
                    continue

            except Exception as e:
                logger.error(f"Error finding posts: {e}")
                continue

            # Extract data from each post
            for element in post_elements:
                topic = self._extract_topic_data(element)
                if topic:
                    topics.append(topic)
                    logger.info(f"Found topic: {topic.get('title', '')[:60]}...")

            # Rate limiting
            time.sleep(2)

        return topics

    def _extract_topic_data(self, element) -> Optional[Dict]:
        """
        Extract topic data from a post element.

        Args:
            element: Selenium WebElement

        Returns:
            Topic dictionary or None
        """
        try:
            topic_data = {}

            # Find the title/link in the message subject cell
            try:
                link = element.find_element(By.XPATH, ".//h3[@class='message-subject']//a[@class='page-link']")
                topic_data['title'] = link.text.strip()
                topic_data['url'] = link.get_attribute('href')
            except:
                # Fallback selector
                try:
                    link = element.find_element(By.XPATH, ".//a[contains(@class, 'page-link')]")
                    topic_data['title'] = link.text.strip()
                    topic_data['url'] = link.get_attribute('href')
                except:
                    pass

            if not topic_data.get('url'):
                return None

            # Extract author from UserName span
            try:
                author_elem = element.find_element(By.XPATH, ".//span[contains(@class, 'UserName')]//a[contains(@class, 'lia-user-name-link')]")
                topic_data['author'] = author_elem.text.strip()
            except:
                try:
                    # Fallback to any user link
                    author_elem = element.find_element(By.XPATH, ".//a[contains(@class, 'lia-user-name-link')]")
                    topic_data['author'] = author_elem.text.strip()
                except:
                    pass

            if 'author' not in topic_data:
                topic_data['author'] = 'Unknown'

            # Extract statistics from dedicated columns
            # Replies (from cRepliesCountColumn)
            try:
                replies_elem = element.find_element(By.XPATH, ".//td[contains(@class, 'cRepliesCountColumn')]//span[@class='lia-message-stats-count']")
                replies_text = replies_elem.text.strip()
                match = re.search(r'(\d+)', replies_text)
                if match:
                    topic_data['replies'] = int(match.group(1))
            except:
                topic_data['replies'] = 0

            # Kudos (from cKudosCountColumn)
            try:
                kudos_elem = element.find_element(By.XPATH, ".//td[contains(@class, 'cKudosCountColumn')]//span[@class='lia-message-stats-count']")
                kudos_text = kudos_elem.text.strip()
                match = re.search(r'(\d+)', kudos_text)
                if match:
                    topic_data['kudos'] = int(match.group(1))
            except:
                topic_data['kudos'] = 0

            # Views not directly shown in table, default to 0
            topic_data['views'] = 0

            # Extract date from DateTime span with local-friendly-date class
            try:
                date_elem = element.find_element(By.XPATH, ".//span[@class='DateTime']//span[@class='local-friendly-date']")
                date_str = date_elem.get_attribute('title') or date_elem.text.strip()
                topic_data['posted_at'] = self._parse_date(date_str)
            except:
                try:
                    # Fallback to any DateTime element
                    date_elem = element.find_element(By.XPATH, ".//span[@class='DateTime']")
                    date_str = date_elem.text.strip()
                    topic_data['posted_at'] = self._parse_date(date_str)
                except:
                    pass

            if 'posted_at' not in topic_data:
                topic_data['posted_at'] = datetime.utcnow()

            # Extract section/category from "Posted in" link
            try:
                section_elem = element.find_element(By.XPATH, ".//div[@class='lia-info-area']//a[contains(@class, 'lia-link-navigation')]")
                topic_data['section'] = section_elem.text.strip()
            except:
                try:
                    # Fallback to URL parsing
                    section = urlparse(topic_data['url']).path.split('/')[2]
                    topic_data['section'] = section
                except:
                    topic_data['section'] = 'general'

            return topic_data

        except Exception as e:
            logger.error(f"Error extracting topic data: {e}")
            return None

    def _parse_date(self, date_str: str) -> datetime:
        """Parse date string to datetime."""
        if not date_str:
            return datetime.utcnow()

        try:
            # Common date formats
            formats = [
                '%m-%d-%Y %I:%M %p',  # 12-31-2023 11:59 PM
                '%Y-%m-%d %H:%M:%S',  # 2023-12-31 23:59:59
                '%b %d, %Y',          # Dec 31, 2023
                '%B %d, %Y',          # December 31, 2023
                '%m/%d/%Y',           # 12/31/2023
                '%d/%m/%Y',           # 31/12/2023
            ]

            for fmt in formats:
                try:
                    return datetime.strptime(date_str.strip(), fmt)
                except:
                    continue
        except:
            pass

        # Handle relative dates
        date_lower = date_str.lower()
        if any(word in date_lower for word in ['yesterday', 'today', 'ago']):
            if 'yesterday' in date_lower:
                return datetime.utcnow() - timedelta(days=1)
            elif 'today' in date_lower:
                return datetime.utcnow()
            elif 'ago' in date_lower:
                match = re.search(r'(\d+)\s*(minute|hour|day|week|month)', date_lower)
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

        return datetime.utcnow()

    def _extract_and_save_post_content(self, post_id: int):
        """
        Extract and save the main post content from the current page.

        Args:
            post_id: Database ID of the post
        """
        try:
            # Selectors for NXP forum content
            content_selectors = [
                "//div[@class='lia-message-body-content']",
                "//div[contains(@class, 'message-body')]",
                "//div[@itemprop='text']",
                "//div[@class='lia-quilt-column-main-content']//div[@class='lia-message-body']",
                "//article//div[contains(@class, 'content')]"
            ]

            content_text = ""

            for selector in content_selectors:
                try:
                    elements = self.driver.find_elements(By.XPATH, selector)
                    if elements:
                        # Get the first element's text (main post)
                        content_text = elements[0].text.strip()
                        if content_text:
                            logger.info(f"Found post content with selector: {selector} ({len(content_text)} chars)")
                            break
                except Exception as e:
                    continue

            if not content_text:
                logger.warning("Could not extract post content")
                return

            # Update the post with content
            with get_session() as session:
                post = session.query(Post).filter_by(id=post_id).first()
                if post and content_text:
                    post.content = content_text[:10000]  # Limit to 10000 chars
                    post.updated_at = datetime.utcnow()

                    # Set dashboard category as competitor
                    post.dashboard_category = 'competitor'

                    # Extract NXP product mentions
                    nxp_products = []
                    product_patterns = {
                        'i.MX': r'\bi\.?MX\d*\w*',
                        'Kinetis': r'\bKinetis\s*\w+|\bMK\d+\w*',
                        'LPC': r'\bLPC\d+\w*',
                        'S32': r'\bS32[KGR]\d*\w*',
                        'QorIQ': r'\bQorIQ\s*\w+|\bLS\d+\w*',
                        'MCX': r'\bMCX[NACW]\d+\w*'
                    }

                    for product_family, pattern in product_patterns.items():
                        if re.search(pattern, content_text, re.IGNORECASE):
                            nxp_products.append(product_family)

                    if nxp_products:
                        post.competitors_mentioned = 'NXP'
                        post.extra_metadata = {'nxp_products': ','.join(nxp_products)}

                    session.commit()
                    logger.info(f"Updated post {post_id} with content ({len(content_text)} chars)")

        except Exception as e:
            logger.error(f"Error extracting post content: {e}")

    def fetch_post_comments(self, post_url: str, post_id: int) -> int:
        """
        Fetch comments and content for a specific post.

        Args:
            post_url: URL of the post
            post_id: Database ID of the post

        Returns:
            Number of comments saved
        """
        try:
            logger.info(f"Fetching content and comments for: {post_url}")

            if not self.navigate_to_page(post_url):
                logger.warning(f"Failed to navigate to post: {post_url}")
                return 0

            # Wait for page to load
            time.sleep(3)

            # First, extract the post content
            self._extract_and_save_post_content(post_id)

            # Look for comment/reply elements
            comment_elements = []

            # Selectors for NXP forum comments
            selectors = [
                "//div[contains(@class, 'lia-message-view-forum-message-reply')]",
                "//div[contains(@class, 'reply-message')]",
                "//article[contains(@class, 'reply')]",
                "//div[@class='lia-panel-message' and @data-lia-message-uid]"
            ]

            for selector in selectors:
                try:
                    elements = self.driver.find_elements(By.XPATH, selector)
                    if elements:
                        logger.info(f"Found {len(elements)} comments with selector: {selector}")
                        comment_elements = elements
                        break
                except:
                    continue

            if not comment_elements:
                logger.info("No comments found")
                return 0

            comments_saved = 0

            with get_session() as session:
                for element in comment_elements[:20]:  # Limit to 20 comments
                    try:
                        comment_data = self._extract_comment_data(element)
                        if not comment_data:
                            continue

                        # Check if comment already exists
                        existing = session.query(CommentModel).filter_by(
                            post_id=post_id,
                            content=comment_data['content'][:500]  # Check first 500 chars
                        ).first()

                        if existing:
                            continue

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

                        # Create comment with unique platform_comment_id
                        comment = CommentModel(
                            post_id=post_id,
                            author_id=author.id,
                            platform_comment_id=f"nxp_{post_id}_{comments_saved}",  # Generate unique ID
                            content=comment_data['content'],
                            posted_at=comment_data.get('posted_at', datetime.utcnow()),
                            scraped_at=datetime.utcnow()
                        )

                        session.add(comment)
                        comments_saved += 1

                    except Exception as e:
                        logger.error(f"Error saving comment: {e}")
                        continue

                session.commit()
                logger.info(f"Saved {comments_saved} comments")

            return comments_saved

        except Exception as e:
            logger.error(f"Error fetching comments: {e}")
            return 0

    def _extract_comment_data(self, element) -> Optional[Dict]:
        """Extract comment data from element."""
        try:
            comment_data = {}

            # Get comment text
            content_selectors = [
                ".//div[@class='lia-message-body-content']",
                ".//div[contains(@class, 'message-body')]",
                ".//div[@itemprop='text']"
            ]

            for selector in content_selectors:
                try:
                    content_elem = element.find_element(By.XPATH, selector)
                    comment_data['content'] = content_elem.text.strip()
                    if comment_data['content']:
                        break
                except:
                    continue

            if not comment_data.get('content'):
                return None

            # Try to extract author
            author_selectors = [
                ".//a[contains(@class, 'user-name')]",
                ".//span[@class='UserName']//a",
                ".//a[contains(@class, 'lia-user-name')]"
            ]

            for selector in author_selectors:
                try:
                    author_elem = element.find_element(By.XPATH, selector)
                    comment_data['author'] = author_elem.text.strip()
                    if comment_data['author']:
                        break
                except:
                    continue

            if 'author' not in comment_data:
                comment_data['author'] = 'Unknown'

            # Try to extract date
            date_selectors = [
                ".//span[contains(@class, 'local-date')]",
                ".//span[contains(@class, 'post-date')]",
                ".//time"
            ]

            for selector in date_selectors:
                try:
                    date_elem = element.find_element(By.XPATH, selector)
                    date_str = date_elem.get_attribute('title') or date_elem.text.strip()
                    comment_data['posted_at'] = self._parse_date(date_str)
                    if comment_data['posted_at']:
                        break
                except:
                    continue

            if 'posted_at' not in comment_data:
                comment_data['posted_at'] = datetime.utcnow()

            return comment_data

        except Exception as e:
            logger.error(f"Error extracting comment: {e}")
            return None

    def save_topic_to_database(self, topic_data: Dict) -> Optional[int]:
        """
        Save topic to database.

        Args:
            topic_data: Topic dictionary

        Returns:
            Post ID if saved successfully
        """
        with get_session() as session:
            try:
                # Clean URL by removing fragments for duplicate checking
                clean_url = topic_data['url'].split('#')[0]

                # Check if already exists (by clean URL)
                existing = session.query(Post).filter_by(
                    platform_id=self.platform_id,
                    url=clean_url
                ).first()

                # Also check with fragment in case it was saved that way
                if not existing:
                    existing = session.query(Post).filter_by(
                        platform_id=self.platform_id,
                        url=topic_data['url']
                    ).first()

                if existing:
                    # Update stats
                    existing.view_count = topic_data.get('views', 0)
                    existing.comment_count = topic_data.get('replies', 0)
                    existing.like_count = topic_data.get('kudos', 0)
                    existing.updated_at = datetime.utcnow()
                    session.commit()
                    return existing.id

                # Create author
                author = session.query(Author).filter_by(
                    platform_id=self.platform_id,
                    username=topic_data.get('author', 'Unknown')
                ).first()

                if not author:
                    author = Author(
                        username=topic_data.get('author', 'Unknown'),
                        platform_id=self.platform_id
                    )
                    session.add(author)
                    session.flush()

                # Extract proper post ID from URL (remove fragments and query params)
                url_parts = topic_data['url'].split('/')
                post_id_part = url_parts[-1] if url_parts else ''
                # Remove fragment (#) and query (?) parts
                if '#' in post_id_part:
                    post_id_part = post_id_part.split('#')[0]
                if '?' in post_id_part:
                    post_id_part = post_id_part.split('?')[0]

                # If still empty or generic, try to extract from earlier URL parts
                if not post_id_part or post_id_part in ['', 'first-unread-message']:
                    # Try to get the actual post ID from the URL path
                    # NXP URLs typically have format: .../t5/topic-name/message-id/...
                    for i, part in enumerate(url_parts):
                        if part == 't5' and i + 2 < len(url_parts):
                            post_id_part = url_parts[i + 2]  # Get the part after topic name
                            break

                    # If still not found, use a combination of title hash and timestamp
                    if not post_id_part or post_id_part in ['', 'first-unread-message']:
                        import hashlib
                        title_hash = hashlib.md5(topic_data['title'].encode()).hexdigest()[:8]
                        post_id_part = f"nxp_{title_hash}_{int(topic_data.get('posted_at', datetime.utcnow()).timestamp())}"

                # Create post (store clean URL without fragments)
                post = Post(
                    platform_id=self.platform_id,
                    author_id=author.id,
                    platform_post_id=post_id_part,
                    title=topic_data['title'],
                    url=clean_url,  # Use clean URL without fragments
                    forum_section=topic_data.get('section', 'general'),
                    view_count=topic_data.get('views', 0),
                    comment_count=topic_data.get('replies', 0),
                    like_count=topic_data.get('kudos', 0),
                    posted_at=topic_data.get('posted_at', datetime.utcnow()),
                    scraped_at=datetime.utcnow(),
                    dashboard_category='competitor',  # Mark as competitor content
                    competitors_mentioned='NXP'
                )

                session.add(post)
                session.commit()

                logger.info(f"Saved topic: {topic_data['title'][:60]}...")
                return post.id

            except Exception as e:
                logger.error(f"Error saving topic: {e}")
                session.rollback()
                return None

    def run_scraper(self, max_pages: int = 2, fetch_comments: bool = True):
        """
        Main scraping method.

        Args:
            max_pages: Max pages per section
            fetch_comments: Whether to fetch comments
        """
        logger.info("Starting NXP Community scraper...")

        total_topics = 0
        saved_topics = 0
        total_comments = 0

        try:
            # Scrape each forum section
            for section_path in self.FORUM_SECTIONS:
                logger.info(f"Scraping section: {section_path}")

                topics = self.scrape_forum_section(section_path, max_pages)
                total_topics += len(topics)

                for i, topic in enumerate(topics):
                    post_id = self.save_topic_to_database(topic)
                    if post_id:
                        saved_topics += 1

                        # Fetch content/comments for all posts
                        if fetch_comments:
                            logger.info(f"Fetching content/comments for post {i+1}/{len(topics)}: {topic['title'][:50]}...")
                            comments = self.fetch_post_comments(topic['url'], post_id)
                            total_comments += comments
                            time.sleep(2)  # Rate limiting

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

    def cleanup(self):
        """Clean up resources."""
        if self.driver:
            self.driver.quit()
            logger.info("WebDriver closed")

def main():
    """Main entry point."""
    import argparse

    parser = argparse.ArgumentParser(description='NXP Community Forum Scraper')
    parser.add_argument('--headless', action='store_true', help='Run in headless mode')
    parser.add_argument('--pages', type=int, default=1, help='Max pages per section')
    parser.add_argument('--no-comments', action='store_true', help='Skip fetching comments')
    args = parser.parse_args()

    try:
        scraper = NXPForumScraper(headless=args.headless)
        scraper.run_scraper(
            max_pages=args.pages,
            fetch_comments=not args.no_comments
        )
    except Exception as e:
        logger.error(f"Fatal error: {e}")
        sys.exit(1)

if __name__ == "__main__":
    main()