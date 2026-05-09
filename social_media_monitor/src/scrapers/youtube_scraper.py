import time
from datetime import datetime, timedelta
from typing import List, Dict, Optional, Set
from googleapiclient.discovery import build
from googleapiclient.errors import HttpError
import backoff
from ..database.database import get_session
from ..database.models import Platform, Author, Post, Comment as CommentModel, Keyword, ScrapingLog
from ..utils.config import get_config
from ..utils.logger import get_logger

logger = get_logger(__name__)

class YouTubeScraper:
    """YouTube scraper using YouTube Data API v3."""
    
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
    
    # Electronics YouTube channels organized by category
    ELECTRONICS_CHANNELS = {
        # Official Manufacturer Channels
        '@MicrochipTechnology': None,  # Microchip's own channel
        '@EspressifSystems': None,  # ESP32/ESP8266
        '@STMicroelectronics': None,  # STM32
        '@NordicSemi': None,  # nRF series
        '@TexasInstruments': None,  # MSP430, TM4C
        '@RaspberryPi': None,  # RP2040 Pico
        
        # Popular Maker/Tutorial Channels
        '@AndreasSpiess': None,  # The guy with the Swiss accent - ESP32/LoRa expert
        '@ElectroBOOM': None,  # Mehdi Sadaghdar - 6M+ subs
        '@Ben-Eater': None,  # Low-level digital electronics
        '@AdafruitIndustries': None,  # Limor Fried's channel
        '@sparkfun': None,  # SparkFun Electronics
        '@ControllersTech': None,  # STM32 specialist
        '@PhilsLab': None,  # Phil Salmony - PCB design & STM32
        '@ElectroNoobs': None,  # Popular Arduino/ESP projects
        '@RandomNerdTutorials': None,  # Rui Santos - ESP32/ESP8266
        
        # Original channels (keeping for continuity)
        '@TechSplicit': None,
        '@Dronebotworkshop': None,
        '@RobertFeranec': None,
        '@EEVblog': None,
        '@greatscottlab': None,
        
        # Design & Professional Channels
        '@AltiumAcademy': None,  # PCB design
        '@DigiKey': None,  # Distributor channel
        '@element14presents': None,  # The Ben Heck Show & more
        '@MicroTypeEngineering': None,  # Embedded systems deep dives
        
        # Project Channels
        '@mitxela': None,  # Tiny electronics projects
        '@MarcoReps': None,  # Repairs & projects
        '@UpirTech': None,  # Arduino display projects
        '@atomic14': None,  # ESP32 projects specialist
    }
    
    def __init__(self, config: Optional[dict] = None, keywords: Optional[Set[str]] = None):
        """
        Initialize YouTube scraper.
        
        Args:
            config: Configuration dictionary
            keywords: Set of keywords to filter by
        """
        self.config = config or get_config().get_youtube_config()
        self.keywords = keywords or self.DEFAULT_KEYWORDS
        self.youtube = None
        self.platform = None
        self.channel_ids = {}
        self._initialize_youtube()
        self._initialize_database()
        self._resolve_channel_handles()
    
    def _initialize_youtube(self):
        """Initialize YouTube API client."""
        try:
            api_key = self.config.get('api_key')
            if not api_key or api_key == 'your_youtube_api_key_here':
                raise ValueError("YouTube API key not configured. Please set YOUTUBE_API_KEY in .env file")
            
            self.youtube = build('youtube', 'v3', developerKey=api_key)
            logger.info("YouTube API client initialized successfully")
            
        except Exception as e:
            logger.error(f"Failed to initialize YouTube API: {e}")
            raise
    
    def _initialize_database(self):
        """Initialize database platform."""
        with get_session() as session:
            platform = session.query(Platform).filter_by(name='YouTube').first()
            if not platform:
                platform = Platform(
                    name='YouTube',
                    type='video',
                    base_url='https://www.youtube.com'
                )
                session.add(platform)
                session.commit()
                logger.info("Created YouTube platform in database")
            self.platform_id = platform.id
    
    def _resolve_channel_handles(self):
        """Convert channel handles (@username) to channel IDs."""
        logger.info("Resolving YouTube channel handles to IDs...")
        
        for handle in self.ELECTRONICS_CHANNELS.keys():
            try:
                # Remove @ symbol for search
                channel_name = handle[1:] if handle.startswith('@') else handle
                
                # Search for channel by handle
                request = self.youtube.search().list(
                    part='snippet',
                    q=channel_name,
                    type='channel',
                    maxResults=1
                )
                response = request.execute()
                
                if response['items']:
                    channel_id = response['items'][0]['snippet']['channelId']
                    channel_title = response['items'][0]['snippet']['title']
                    self.channel_ids[handle] = channel_id
                    logger.info(f"Resolved {handle} -> {channel_title} (ID: {channel_id})")
                else:
                    logger.warning(f"Could not find channel for handle: {handle}")
                    
            except HttpError as e:
                logger.error(f"Error resolving channel {handle}: {e}")
            except Exception as e:
                logger.error(f"Unexpected error resolving channel {handle}: {e}")
        
        # Also add any channel IDs from config
        config_channels = self.config.get('channels', [])
        for channel_id in config_channels:
            if channel_id.startswith('UC'):  # YouTube channel IDs start with UC
                self.channel_ids[f'config_{channel_id}'] = channel_id
    
    @backoff.on_exception(backoff.expo, HttpError, max_tries=3)
    def get_channel_videos(self, channel_id: str, max_results: int = 50) -> List[Dict]:
        """
        Get recent videos from a channel.
        
        Args:
            channel_id: YouTube channel ID
            max_results: Maximum number of videos to retrieve
            
        Returns:
            List of video data dictionaries
        """
        videos = []
        
        try:
            # Get channel's uploads playlist
            channels_response = self.youtube.channels().list(
                part='contentDetails,snippet',
                id=channel_id
            ).execute()
            
            if not channels_response['items']:
                logger.warning(f"Channel not found: {channel_id}")
                return videos
            
            channel_data = channels_response['items'][0]
            uploads_playlist_id = channel_data['contentDetails']['relatedPlaylists']['uploads']
            channel_title = channel_data['snippet']['title']
            
            # Get videos from uploads playlist
            next_page_token = None
            videos_retrieved = 0
            
            while videos_retrieved < max_results:
                playlist_response = self.youtube.playlistItems().list(
                    part='snippet',
                    playlistId=uploads_playlist_id,
                    maxResults=min(50, max_results - videos_retrieved),
                    pageToken=next_page_token
                ).execute()
                
                for item in playlist_response['items']:
                    video_id = item['snippet']['resourceId']['videoId']
                    
                    # Get detailed video information
                    video_response = self.youtube.videos().list(
                        part='snippet,statistics,contentDetails',
                        id=video_id
                    ).execute()
                    
                    if video_response['items']:
                        video_data = video_response['items'][0]
                        
                        # Check if video title/description contains electronics keywords
                        title = video_data['snippet']['title'].lower()
                        description = video_data['snippet'].get('description', '').lower()
                        
                        if self._contains_keywords(title + ' ' + description):
                            videos.append({
                                'video_id': video_id,
                                'title': video_data['snippet']['title'],
                                'description': video_data['snippet']['description'],
                                'channel_id': channel_id,
                                'channel_title': channel_title,
                                'published_at': video_data['snippet']['publishedAt'],
                                'view_count': int(video_data['statistics'].get('viewCount', 0)),
                                'like_count': int(video_data['statistics'].get('likeCount', 0)),
                                'comment_count': int(video_data['statistics'].get('commentCount', 0)),
                                'duration': video_data['contentDetails']['duration'],
                                'url': f"https://www.youtube.com/watch?v={video_id}"
                            })
                            videos_retrieved += 1
                
                next_page_token = playlist_response.get('nextPageToken')
                if not next_page_token:
                    break
            
            logger.info(f"Retrieved {len(videos)} electronics-related videos from {channel_title}")
            
        except HttpError as e:
            logger.error(f"YouTube API error for channel {channel_id}: {e}")
        except Exception as e:
            logger.error(f"Unexpected error retrieving videos from channel {channel_id}: {e}")
        
        return videos
    
    def _contains_keywords(self, text: str) -> bool:
        """Check if text contains any electronics keywords."""
        text_lower = text.lower()
        return any(keyword.lower() in text_lower for keyword in self.keywords)
    
    @backoff.on_exception(backoff.expo, HttpError, max_tries=3)
    def get_video_comments(self, video_id: str, max_results: int = 100) -> List[Dict]:
        """
        Get comments for a video.
        
        Args:
            video_id: YouTube video ID
            max_results: Maximum number of comments to retrieve
            
        Returns:
            List of comment data dictionaries
        """
        comments = []
        
        try:
            next_page_token = None
            comments_retrieved = 0
            
            while comments_retrieved < max_results:
                comments_response = self.youtube.commentThreads().list(
                    part='snippet',
                    videoId=video_id,
                    maxResults=min(100, max_results - comments_retrieved),
                    pageToken=next_page_token,
                    textFormat='plainText'
                ).execute()
                
                for item in comments_response['items']:
                    comment = item['snippet']['topLevelComment']['snippet']
                    comments.append({
                        'comment_id': item['id'],
                        'text': comment['textDisplay'],
                        'author': comment['authorDisplayName'],
                        'author_channel_id': comment['authorChannelId']['value'],
                        'like_count': comment['likeCount'],
                        'published_at': comment['publishedAt'],
                        'updated_at': comment.get('updatedAt', comment['publishedAt'])
                    })
                    comments_retrieved += 1
                
                next_page_token = comments_response.get('nextPageToken')
                if not next_page_token:
                    break
            
        except HttpError as e:
            if e.resp.status == 403:
                logger.warning(f"Comments disabled for video {video_id}")
            else:
                logger.error(f"Error retrieving comments for video {video_id}: {e}")
        except Exception as e:
            logger.error(f"Unexpected error retrieving comments for video {video_id}: {e}")
        
        return comments
    
    def save_video_to_database(self, video_data: Dict) -> Optional[Post]:
        """Save video data to database."""
        with get_session() as session:
            try:
                # Check if video already exists
                existing_post = session.query(Post).filter_by(
                    platform_id=self.platform_id,
                    platform_post_id=video_data['video_id']
                ).first()
                
                if existing_post:
                    # Update metrics
                    existing_post.view_count = video_data['view_count']
                    existing_post.like_count = video_data['like_count']
                    existing_post.comment_count = video_data['comment_count']
                    existing_post.updated_at = datetime.utcnow()
                    session.commit()
                    return existing_post.id
                
                # Get or create author
                author = session.query(Author).filter_by(
                    platform_id=self.platform_id,
                    platform_user_id=video_data['channel_id']
                ).first()
                
                if not author:
                    author = Author(
                        username=video_data['channel_title'],
                        platform_id=self.platform_id,
                        platform_user_id=video_data['channel_id'],
                        profile_url=f"https://www.youtube.com/channel/{video_data['channel_id']}"
                    )
                    session.add(author)
                    session.flush()
                
                # Create post
                post = Post(
                    platform_id=self.platform_id,
                    author_id=author.id,
                    platform_post_id=video_data['video_id'],
                    title=video_data['title'],
                    content=video_data['description'],
                    url=video_data['url'],
                    channel_name=video_data['channel_title'],
                    view_count=video_data['view_count'],
                    like_count=video_data['like_count'],
                    comment_count=video_data['comment_count'],
                    posted_at=datetime.fromisoformat(video_data['published_at'].replace('Z', '+00:00')),
                    scraped_at=datetime.utcnow()
                )
                
                session.add(post)
                session.commit()
                
                logger.info(f"Saved video: {video_data['title']}")
                return post.id
                
            except Exception as e:
                logger.error(f"Error saving video to database: {e}")
                session.rollback()
                return None
    
    def save_comments_to_database(self, post_id: int, comments_data: List[Dict]):
        """Save comments to database."""
        with get_session() as session:
            try:
                for comment_data in comments_data:
                    # Check if comment exists
                    existing_comment = session.query(CommentModel).filter_by(
                        post_id=post_id,
                        platform_comment_id=comment_data['comment_id']
                    ).first()
                    
                    if existing_comment:
                        continue
                    
                    # Get or create comment author
                    author = session.query(Author).filter_by(
                        platform_id=self.platform_id,
                        platform_user_id=comment_data['author_channel_id']
                    ).first()
                    
                    if not author:
                        author = Author(
                            username=comment_data['author'],
                            platform_id=self.platform_id,
                            platform_user_id=comment_data['author_channel_id']
                        )
                        session.add(author)
                        session.flush()
                    
                    # Create comment
                    comment = CommentModel(
                        post_id=post_id,
                        author_id=author.id,
                        platform_comment_id=comment_data['comment_id'],
                        content=comment_data['text'],
                        score=comment_data['like_count'],
                        posted_at=datetime.fromisoformat(comment_data['published_at'].replace('Z', '+00:00')),
                        scraped_at=datetime.utcnow()
                    )
                    
                    session.add(comment)
                
                session.commit()
                logger.info(f"Saved {len(comments_data)} comments for video ID: {post_id}")
                
            except Exception as e:
                logger.error(f"Error saving comments to database: {e}")
                session.rollback()
    
    def scrape_channels(self, max_videos_per_channel: int = 10):
        """
        Scrape all configured channels.
        
        Args:
            max_videos_per_channel: Maximum videos to retrieve per channel
        """
        logger.info("Starting YouTube channel scraping...")
        
        total_videos = 0
        
        for handle, channel_id in self.channel_ids.items():
            if not channel_id:
                logger.warning(f"No channel ID for {handle}, skipping...")
                continue
            
            logger.info(f"Scraping channel: {handle} (ID: {channel_id})")
            
            # Get videos
            videos = self.get_channel_videos(channel_id, max_videos_per_channel)
            
            for video_data in videos:
                # Save video to database
                post_id = self.save_video_to_database(video_data)
                
                if post_id:
                    # Get and save comments
                    comments = self.get_video_comments(video_data['video_id'], max_results=50)
                    if comments:
                        self.save_comments_to_database(post_id, comments)
                    
                    total_videos += 1
            
            # Rate limiting
            time.sleep(1)
        
        # Log scraping session
        with get_session() as session:
            log_entry = ScrapingLog(
                platform_id=self.platform_id,
                items_scraped=total_videos,
                items_new=total_videos,
                status='completed',
                error_message=None
            )
            session.add(log_entry)
            session.commit()
        
        logger.info(f"YouTube scraping completed. Total videos: {total_videos}")
        return total_videos
    
    def search_videos(self, query: str, max_results: int = 50) -> List[Dict]:
        """
        Search for videos by query.
        
        Args:
            query: Search query
            max_results: Maximum number of results
            
        Returns:
            List of video data dictionaries
        """
        videos = []
        
        try:
            search_response = self.youtube.search().list(
                q=query,
                part='id,snippet',
                maxResults=max_results,
                type='video',
                order=self.config.get('search', {}).get('order', 'relevance')
            ).execute()
            
            for item in search_response['items']:
                video_id = item['id']['videoId']
                
                # Get detailed video information
                video_response = self.youtube.videos().list(
                    part='snippet,statistics,contentDetails',
                    id=video_id
                ).execute()
                
                if video_response['items']:
                    video_data = video_response['items'][0]
                    
                    videos.append({
                        'video_id': video_id,
                        'title': video_data['snippet']['title'],
                        'description': video_data['snippet']['description'],
                        'channel_id': video_data['snippet']['channelId'],
                        'channel_title': video_data['snippet']['channelTitle'],
                        'published_at': video_data['snippet']['publishedAt'],
                        'view_count': int(video_data['statistics'].get('viewCount', 0)),
                        'like_count': int(video_data['statistics'].get('likeCount', 0)),
                        'comment_count': int(video_data['statistics'].get('commentCount', 0)),
                        'duration': video_data['contentDetails']['duration'],
                        'url': f"https://www.youtube.com/watch?v={video_id}"
                    })
            
            logger.info(f"Found {len(videos)} videos for query: {query}")
            
        except HttpError as e:
            logger.error(f"YouTube API error during search: {e}")
        except Exception as e:
            logger.error(f"Unexpected error during search: {e}")
        
        return videos