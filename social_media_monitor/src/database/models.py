from datetime import datetime
from sqlalchemy import create_engine, Column, Integer, String, Text, Float, DateTime, Boolean, ForeignKey, Table, JSON
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.orm import relationship, sessionmaker
from sqlalchemy.sql import func

Base = declarative_base()

# Association table for many-to-many relationship between posts and keywords
post_keywords = Table('post_keywords', Base.metadata,
    Column('post_id', Integer, ForeignKey('posts.id')),
    Column('keyword_id', Integer, ForeignKey('keywords.id'))
)

# Association table for many-to-many relationship between comments and keywords
comment_keywords = Table('comment_keywords', Base.metadata,
    Column('comment_id', Integer, ForeignKey('comments.id')),
    Column('keyword_id', Integer, ForeignKey('keywords.id'))
)

class Platform(Base):
    """Platform model for different social media sources."""
    __tablename__ = 'platforms'
    
    id = Column(Integer, primary_key=True)
    name = Column(String(50), unique=True, nullable=False)
    type = Column(String(50))  # reddit, youtube, forum
    base_url = Column(String(255))
    created_at = Column(DateTime, default=datetime.utcnow)
    
    # Relationships
    posts = relationship('Post', back_populates='platform', cascade='all, delete-orphan')
    
    def __repr__(self):
        return f"<Platform(name='{self.name}', type='{self.type}')>"

class Author(Base):
    """Author/User model."""
    __tablename__ = 'authors'
    
    id = Column(Integer, primary_key=True)
    username = Column(String(100), nullable=False)
    platform_id = Column(Integer, ForeignKey('platforms.id'))
    platform_user_id = Column(String(100))  # Platform-specific user ID
    profile_url = Column(String(500))
    karma = Column(Integer, default=0)  # For Reddit
    subscriber_count = Column(Integer, default=0)  # For YouTube
    post_count = Column(Integer, default=0)
    created_at = Column(DateTime, default=datetime.utcnow)
    last_seen = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    # Relationships
    platform = relationship('Platform')
    posts = relationship('Post', back_populates='author', cascade='all, delete-orphan')
    comments = relationship('Comment', back_populates='author', cascade='all, delete-orphan')
    
    def __repr__(self):
        return f"<Author(username='{self.username}', platform_id={self.platform_id})>"

class Post(Base):
    """Post/Thread/Video model."""
    __tablename__ = 'posts'
    
    id = Column(Integer, primary_key=True)
    platform_id = Column(Integer, ForeignKey('platforms.id'), nullable=False)
    author_id = Column(Integer, ForeignKey('authors.id'))
    platform_post_id = Column(String(100), nullable=False)  # Platform-specific post ID
    title = Column(String(500), nullable=False)
    content = Column(Text)
    url = Column(String(500), nullable=False)
    subreddit = Column(String(100))  # For Reddit
    forum_section = Column(String(100))  # For forums
    channel_name = Column(String(100))  # For YouTube
    
    # Metrics
    score = Column(Integer, default=0)  # Upvotes/likes
    view_count = Column(Integer, default=0)
    comment_count = Column(Integer, default=0)
    like_count = Column(Integer, default=0)
    dislike_count = Column(Integer, default=0)
    
    # Timestamps
    posted_at = Column(DateTime)
    scraped_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    # Analysis results
    sentiment_score = Column(Float)  # 0 to 100 (0=very negative, 50=neutral, 100=very positive)
    sentiment_label = Column(String(20))  # positive, negative, neutral
    main_issue = Column(Text)  # AI-generated summary of the main issue/topic
    is_trending = Column(Boolean, default=False)
    
    # Dashboard categorization
    dashboard_category = Column(String(50))  # 'microchip', 'competitor', 'both', 'none'
    relevance_score = Column(Float)  # 0-100 relevance to our monitoring needs
    competitors_mentioned = Column(String(255))  # Comma-separated list: 'STM,Nordic,ESP'
    microchip_products = Column(String(255))  # Comma-separated list: 'PIC18,MPLAB,AVR'

    # Solution tracking
    has_solution = Column(Boolean, default=False)  # Whether the post has an accepted solution
    solution_comment_id = Column(Integer, ForeignKey('comments.id'))  # ID of the accepted solution comment

    # Additional metadata
    extra_metadata = Column(JSON)  # Store platform-specific data
    
    # Relationships
    platform = relationship('Platform', back_populates='posts')
    author = relationship('Author', back_populates='posts')
    comments = relationship('Comment', foreign_keys='Comment.post_id', back_populates='post', cascade='all, delete-orphan')
    solution_comment = relationship('Comment', foreign_keys=[solution_comment_id], post_update=True)
    keywords = relationship('Keyword', secondary=post_keywords, back_populates='posts')
    analysis_results = relationship('AnalysisResult', back_populates='post', cascade='all, delete-orphan')
    
    def __repr__(self):
        return f"<Post(title='{self.title[:50]}...', platform_id={self.platform_id})>"

class Comment(Base):
    """Comment/Reply model."""
    __tablename__ = 'comments'
    
    id = Column(Integer, primary_key=True)
    post_id = Column(Integer, ForeignKey('posts.id'), nullable=False)
    author_id = Column(Integer, ForeignKey('authors.id'))
    parent_comment_id = Column(Integer, ForeignKey('comments.id'))  # For nested comments
    platform_comment_id = Column(String(100), nullable=False)  # Platform-specific comment ID
    content = Column(Text, nullable=False)
    
    # Metrics
    score = Column(Integer, default=0)
    like_count = Column(Integer, default=0)
    reply_count = Column(Integer, default=0)
    
    # Timestamps
    posted_at = Column(DateTime)
    scraped_at = Column(DateTime, default=datetime.utcnow)
    
    # Analysis
    sentiment_score = Column(Float)
    sentiment_label = Column(String(20))

    # Solution tracking
    is_solution = Column(Boolean, default=False)  # Whether this comment is marked as the solution

    # Relationships
    post = relationship('Post', foreign_keys=[post_id], back_populates='comments')
    author = relationship('Author', back_populates='comments')
    parent_comment = relationship('Comment', remote_side=[id], overlaps="replies")
    replies = relationship('Comment', overlaps="parent_comment")
    keywords = relationship('Keyword', secondary=comment_keywords, back_populates='comments')
    
    def __repr__(self):
        return f"<Comment(content='{self.content[:50]}...', post_id={self.post_id})>"

class Keyword(Base):
    """Keyword/Tag model."""
    __tablename__ = 'keywords'
    
    id = Column(Integer, primary_key=True)
    keyword = Column(String(100), unique=True, nullable=False)
    category = Column(String(50))  # electronics, programming, etc.
    frequency = Column(Integer, default=1)
    first_seen = Column(DateTime, default=datetime.utcnow)
    last_seen = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    # Relationships
    posts = relationship('Post', secondary=post_keywords, back_populates='keywords')
    comments = relationship('Comment', secondary=comment_keywords, back_populates='keywords')
    
    def __repr__(self):
        return f"<Keyword(keyword='{self.keyword}', frequency={self.frequency})>"

class AnalysisResult(Base):
    """Analysis results for posts."""
    __tablename__ = 'analysis_results'
    
    id = Column(Integer, primary_key=True)
    post_id = Column(Integer, ForeignKey('posts.id'), nullable=False)
    analysis_type = Column(String(50), nullable=False)  # sentiment, entity, topic, etc.
    
    # Results
    result_data = Column(JSON)  # Flexible storage for various analysis types
    confidence_score = Column(Float)
    
    # Timestamps
    analyzed_at = Column(DateTime, default=datetime.utcnow)
    
    # Relationships
    post = relationship('Post', back_populates='analysis_results')
    
    def __repr__(self):
        return f"<AnalysisResult(post_id={self.post_id}, type='{self.analysis_type}')>"

class TrendingTopic(Base):
    """Trending topics model."""
    __tablename__ = 'trending_topics'
    
    id = Column(Integer, primary_key=True)
    topic = Column(String(200), nullable=False)
    platform_id = Column(Integer, ForeignKey('platforms.id'))
    
    # Metrics
    mention_count = Column(Integer, default=0)
    engagement_score = Column(Float, default=0.0)  # Calculated from likes, comments, etc.
    sentiment_avg = Column(Float)
    
    # Time window
    period_start = Column(DateTime, nullable=False)
    period_end = Column(DateTime, nullable=False)
    
    # Timestamps
    detected_at = Column(DateTime, default=datetime.utcnow)
    
    # Relationships
    platform = relationship('Platform')
    
    def __repr__(self):
        return f"<TrendingTopic(topic='{self.topic}', mentions={self.mention_count})>"

class Alert(Base):
    """Alerts model for notifications."""
    __tablename__ = 'alerts'
    
    id = Column(Integer, primary_key=True)
    alert_type = Column(String(50), nullable=False)  # keyword_mention, sentiment_threshold, volume_spike
    trigger_value = Column(String(200))  # The value that triggered the alert
    post_id = Column(Integer, ForeignKey('posts.id'))
    
    # Alert details
    message = Column(Text, nullable=False)
    severity = Column(String(20), default='info')  # info, warning, critical
    is_sent = Column(Boolean, default=False)
    sent_at = Column(DateTime)
    
    # Timestamps
    created_at = Column(DateTime, default=datetime.utcnow)
    
    # Relationships
    post = relationship('Post')
    
    def __repr__(self):
        return f"<Alert(type='{self.alert_type}', severity='{self.severity}')>"

class ScrapingLog(Base):
    """Logging model for scraping activities."""
    __tablename__ = 'scraping_logs'
    
    id = Column(Integer, primary_key=True)
    platform_id = Column(Integer, ForeignKey('platforms.id'))
    scraping_type = Column(String(50))  # posts, comments, etc.
    
    # Statistics
    items_scraped = Column(Integer, default=0)
    items_new = Column(Integer, default=0)
    items_updated = Column(Integer, default=0)
    errors_count = Column(Integer, default=0)
    
    # Timing
    started_at = Column(DateTime, default=datetime.utcnow)
    completed_at = Column(DateTime)
    duration_seconds = Column(Integer)
    
    # Status
    status = Column(String(20), default='running')  # running, completed, failed
    error_message = Column(Text)
    
    # Relationships
    platform = relationship('Platform')
    
    def __repr__(self):
        return f"<ScrapingLog(platform_id={self.platform_id}, status='{self.status}')>"

class MicrocontrollerPart(Base):
    """Microcontroller parts specifications for competitive analysis."""
    __tablename__ = 'microcontroller_parts'

    id = Column(Integer, primary_key=True)
    manufacturer = Column(String(100), nullable=False)
    part_number = Column(String(100), nullable=False, unique=True)
    family = Column(String(100))  # e.g., "STM32F4", "PIC18", "AVR", "ESP32"

    # Core specifications
    pin_count = Column(Integer, nullable=False)
    memory_kb = Column(Float, nullable=False)  # Total memory in KB (Flash + RAM)
    flash_kb = Column(Float)  # Flash memory in KB
    ram_kb = Column(Float)  # RAM in KB
    eeprom_kb = Column(Float)  # EEPROM in KB (if applicable)

    # Performance specs
    cpu_speed_mhz = Column(Float)  # Max CPU speed in MHz
    core_type = Column(String(50))  # e.g., "ARM Cortex-M4", "AVR", "Xtensa"
    bit_width = Column(Integer)  # 8, 16, 32, etc.

    # Features
    has_wifi = Column(Boolean, default=False)
    has_bluetooth = Column(Boolean, default=False)
    has_usb = Column(Boolean, default=False)
    adc_channels = Column(Integer)
    dac_channels = Column(Integer)
    uart_count = Column(Integer)
    spi_count = Column(Integer)
    i2c_count = Column(Integer)
    timers = Column(Integer)

    # Package and pricing
    package_type = Column(String(50))  # e.g., "QFP-48", "TQFP-100", "DIP-28"
    unit_price_usd = Column(Float)  # Approximate price at 1k quantity

    # Metadata
    datasheet_url = Column(String(500))
    product_url = Column(String(500))
    release_date = Column(DateTime)
    status = Column(String(20), default='active')  # active, discontinued, announced

    # Timestamps
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    # Additional data
    notes = Column(Text)  # Any additional notes or features
    extra_specs = Column(JSON)  # Flexible storage for additional specifications

    def __repr__(self):
        return f"<MicrocontrollerPart(part_number='{self.part_number}', manufacturer='{self.manufacturer}', pins={self.pin_count}, memory={self.memory_kb}KB)>"