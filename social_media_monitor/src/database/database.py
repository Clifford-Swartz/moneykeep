from pathlib import Path
from typing import Optional, Generator
from contextlib import contextmanager
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker, Session
from sqlalchemy.pool import NullPool
from .models import Base
from ..utils.config import get_config
from ..utils.logger import get_logger

logger = get_logger(__name__)

class DatabaseManager:
    """Manages database connections and sessions."""
    
    def __init__(self, config: Optional[dict] = None):
        """
        Initialize database manager.
        
        Args:
            config: Database configuration dictionary
        """
        self.config = config or get_config().get_database_config()
        self.engine = None
        self.SessionLocal = None
        self._initialize_database()
    
    def _get_database_url(self) -> str:
        """Construct database URL from configuration."""
        db_type = self.config.get('type', 'sqlite')
        
        if db_type == 'sqlite':
            db_path = Path(self.config.get('path', 'data/social_media_monitor.db'))
            db_path.parent.mkdir(parents=True, exist_ok=True)
            return f'sqlite:///{db_path}'
        
        elif db_type in ['postgresql', 'mysql']:
            user = self.config.get('user')
            password = self.config.get('password')
            host = self.config.get('host', 'localhost')
            port = self.config.get('port', 5432 if db_type == 'postgresql' else 3306)
            database = self.config.get('name')
            
            if db_type == 'postgresql':
                return f'postgresql://{user}:{password}@{host}:{port}/{database}'
            else:
                return f'mysql+pymysql://{user}:{password}@{host}:{port}/{database}'
        
        else:
            raise ValueError(f"Unsupported database type: {db_type}")
    
    def _initialize_database(self):
        """Initialize database engine and session factory."""
        try:
            database_url = self._get_database_url()
            
            # Create engine with appropriate settings
            if 'sqlite' in database_url:
                self.engine = create_engine(
                    database_url,
                    connect_args={'check_same_thread': False},
                    echo=False
                )
                # Enable foreign key constraints for SQLite
                @event.listens_for(self.engine, "connect")
                def set_sqlite_pragma(dbapi_conn, connection_record):
                    cursor = dbapi_conn.cursor()
                    cursor.execute("PRAGMA foreign_keys=ON")
                    cursor.close()
            else:
                self.engine = create_engine(
                    database_url,
                    poolclass=NullPool,
                    echo=False
                )
            
            # Create session factory
            self.SessionLocal = sessionmaker(
                autocommit=False,
                autoflush=False,
                bind=self.engine
            )
            
            # Create tables if they don't exist
            Base.metadata.create_all(bind=self.engine)
            
            logger.info(f"Database initialized successfully: {database_url.split('@')[-1] if '@' in database_url else database_url}")
            
        except Exception as e:
            logger.error(f"Failed to initialize database: {str(e)}")
            raise
    
    @contextmanager
    def get_session(self) -> Generator[Session, None, None]:
        """
        Get database session context manager.
        
        Yields:
            Database session
        """
        session = self.SessionLocal()
        try:
            yield session
            session.commit()
        except Exception as e:
            session.rollback()
            logger.error(f"Database session error: {str(e)}")
            raise
        finally:
            session.close()
    
    def create_tables(self):
        """Create all database tables."""
        try:
            Base.metadata.create_all(bind=self.engine)
            logger.info("Database tables created successfully")
        except Exception as e:
            logger.error(f"Failed to create tables: {str(e)}")
            raise
    
    def drop_tables(self):
        """Drop all database tables."""
        try:
            Base.metadata.drop_all(bind=self.engine)
            logger.info("Database tables dropped successfully")
        except Exception as e:
            logger.error(f"Failed to drop tables: {str(e)}")
            raise
    
    def reset_database(self):
        """Reset database by dropping and recreating all tables."""
        self.drop_tables()
        self.create_tables()
        logger.info("Database reset successfully")
    
    def backup_database(self, backup_path: Optional[str] = None):
        """
        Backup database (SQLite only).
        
        Args:
            backup_path: Path for backup file
        """
        if 'sqlite' not in self._get_database_url():
            logger.warning("Database backup is only supported for SQLite")
            return
        
        import shutil
        from datetime import datetime
        
        db_path = Path(self.config.get('path', 'data/social_media_monitor.db'))
        backup_dir = Path('backups')
        backup_dir.mkdir(exist_ok=True)
        
        if not backup_path:
            timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
            backup_path = backup_dir / f'backup_{timestamp}.db'
        
        try:
            shutil.copy2(db_path, backup_path)
            logger.info(f"Database backed up to: {backup_path}")
        except Exception as e:
            logger.error(f"Failed to backup database: {str(e)}")
            raise
    
    def get_database_stats(self) -> dict:
        """
        Get database statistics.
        
        Returns:
            Dictionary with table counts
        """
        from .models import Platform, Author, Post, Comment, Keyword, Alert, TrendingTopic
        
        stats = {}
        with self.get_session() as session:
            stats['platforms'] = session.query(Platform).count()
            stats['authors'] = session.query(Author).count()
            stats['posts'] = session.query(Post).count()
            stats['comments'] = session.query(Comment).count()
            stats['keywords'] = session.query(Keyword).count()
            stats['alerts'] = session.query(Alert).count()
            stats['trending_topics'] = session.query(TrendingTopic).count()
        
        return stats


# Singleton instance
_db_manager = None

def get_database() -> DatabaseManager:
    """Get singleton database manager instance."""
    global _db_manager
    if _db_manager is None:
        _db_manager = DatabaseManager()
    return _db_manager

def get_session() -> Generator[Session, None, None]:
    """Get database session."""
    return get_database().get_session()