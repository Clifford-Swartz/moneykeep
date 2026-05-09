import os
import yaml
from pathlib import Path
from typing import Dict, Any, Optional
from dotenv import load_dotenv

class ConfigManager:
    """Manages application configuration from YAML files and environment variables."""
    
    def __init__(self, config_path: Optional[str] = None):
        """
        Initialize configuration manager.
        
        Args:
            config_path: Path to configuration file. Defaults to config/config.yaml
        """
        self.root_dir = Path(__file__).parent.parent.parent
        self.config_path = config_path or self.root_dir / "config" / "config.yaml"
        
        # Load environment variables
        env_path = self.root_dir / ".env"
        load_dotenv(env_path)
        
        # Load configuration
        self.config = self._load_config()
        self._override_with_env()
    
    def _load_config(self) -> Dict[str, Any]:
        """Load configuration from YAML file."""
        if not self.config_path.exists():
            # Try to load example config if main config doesn't exist
            example_path = self.config_path.with_suffix(".yaml.example")
            if example_path.exists():
                print(f"Warning: Using example config. Copy {example_path} to {self.config_path} and update with your settings.")
                self.config_path = example_path
            else:
                raise FileNotFoundError(f"Configuration file not found: {self.config_path}")
        
        with open(self.config_path, 'r') as f:
            return yaml.safe_load(f)
    
    def _override_with_env(self):
        """Override configuration with environment variables."""
        # Reddit credentials
        if os.getenv('REDDIT_CLIENT_ID'):
            self.config['reddit']['client_id'] = os.getenv('REDDIT_CLIENT_ID')
        if os.getenv('REDDIT_CLIENT_SECRET'):
            self.config['reddit']['client_secret'] = os.getenv('REDDIT_CLIENT_SECRET')
        if os.getenv('REDDIT_USERNAME'):
            self.config['reddit']['username'] = os.getenv('REDDIT_USERNAME')
        if os.getenv('REDDIT_PASSWORD'):
            self.config['reddit']['password'] = os.getenv('REDDIT_PASSWORD')
        
        # YouTube API
        if os.getenv('YOUTUBE_API_KEY'):
            self.config['youtube']['api_key'] = os.getenv('YOUTUBE_API_KEY')
        
        # Database
        if os.getenv('DATABASE_URL'):
            self.config['database']['url'] = os.getenv('DATABASE_URL')
        
        # Email configuration
        if os.getenv('SMTP_SERVER'):
            if 'alerts' in self.config['monitoring']:
                for channel in self.config['monitoring']['alerts']['channels']:
                    if channel['type'] == 'email':
                        channel['smtp_server'] = os.getenv('SMTP_SERVER')
                        channel['smtp_port'] = int(os.getenv('SMTP_PORT', 587))
                        channel['from_email'] = os.getenv('EMAIL_FROM')
                        channel['password'] = os.getenv('EMAIL_PASSWORD')
        
        # Slack webhook
        if os.getenv('SLACK_WEBHOOK_URL'):
            if 'alerts' in self.config['monitoring']:
                for channel in self.config['monitoring']['alerts']['channels']:
                    if channel['type'] == 'webhook':
                        channel['url'] = os.getenv('SLACK_WEBHOOK_URL')
    
    def get(self, key: str, default: Any = None) -> Any:
        """
        Get configuration value by dot notation key.
        
        Args:
            key: Configuration key (e.g., 'reddit.client_id')
            default: Default value if key not found
        
        Returns:
            Configuration value
        """
        keys = key.split('.')
        value = self.config
        
        for k in keys:
            if isinstance(value, dict) and k in value:
                value = value[k]
            else:
                return default
        
        return value
    
    def get_reddit_config(self) -> Dict[str, Any]:
        """Get Reddit configuration."""
        return self.config.get('reddit', {})
    
    def get_youtube_config(self) -> Dict[str, Any]:
        """Get YouTube configuration."""
        return self.config.get('youtube', {})
    
    def get_database_config(self) -> Dict[str, Any]:
        """Get database configuration."""
        return self.config.get('database', {})
    
    def get_forums_config(self) -> list:
        """Get forums configuration."""
        return self.config.get('forums', [])
    
    def get_logging_config(self) -> Dict[str, Any]:
        """Get logging configuration."""
        return self.config.get('logging', {})
    
    def get_scraping_config(self) -> Dict[str, Any]:
        """Get scraping configuration."""
        return self.config.get('scraping', {})
    
    def get_analysis_config(self) -> Dict[str, Any]:
        """Get analysis configuration."""
        return self.config.get('analysis', {})
    
    def get_monitoring_config(self) -> Dict[str, Any]:
        """Get monitoring configuration."""
        return self.config.get('monitoring', {})
    
    def save_config(self, config_data: Dict[str, Any], path: Optional[str] = None):
        """
        Save configuration to YAML file.
        
        Args:
            config_data: Configuration dictionary
            path: Path to save configuration (defaults to current config path)
        """
        save_path = path or self.config_path
        with open(save_path, 'w') as f:
            yaml.dump(config_data, f, default_flow_style=False, sort_keys=False)
    
    def validate_config(self) -> bool:
        """
        Validate configuration for required fields.
        
        Returns:
            True if configuration is valid
        
        Raises:
            ValueError: If configuration is invalid
        """
        errors = []
        
        # Check Reddit configuration
        reddit_config = self.get_reddit_config()
        if reddit_config.get('client_id') == 'your_reddit_client_id':
            errors.append("Reddit client_id not configured")
        if reddit_config.get('client_secret') == 'your_reddit_client_secret':
            errors.append("Reddit client_secret not configured")
        
        # Check YouTube configuration
        youtube_config = self.get_youtube_config()
        if youtube_config.get('api_key') == 'your_youtube_api_key':
            errors.append("YouTube API key not configured")
        
        # Check database configuration
        db_config = self.get_database_config()
        if not db_config.get('type'):
            errors.append("Database type not configured")
        
        if errors:
            raise ValueError(f"Configuration validation failed:\n" + "\n".join(errors))
        
        return True


# Singleton instance
_config_manager = None

def get_config() -> ConfigManager:
    """Get singleton configuration manager instance."""
    global _config_manager
    if _config_manager is None:
        _config_manager = ConfigManager()
    return _config_manager