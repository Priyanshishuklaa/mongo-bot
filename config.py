"""
Configuration Module
====================

This module handles all application configuration settings.

Features:
- Loads settings from environment variables
- Provides sensible defaults
- Validates required configuration
- Groups related settings into dataclasses

Usage:
    from config import config
    
    # Access configuration
    print(config.mongodb.database_name)
    print(config.whatsapp.token)
    
    # Validate configuration
    errors = config.validate()
    if errors:
        print("Missing:", errors)
"""

import os
from dataclasses import dataclass, field
from typing import List
from dotenv import load_dotenv

# Load environment variables from .env file
load_dotenv()


# =============================================================================
# CONFIGURATION DATACLASSES
# =============================================================================

@dataclass
class MongoDBConfig:
    """
    MongoDB connection configuration.
    
    Attributes:
        uri: MongoDB connection string (from MONGODB_URI env var)
        database_name: Name of the database (from DATABASE_NAME env var)
        timeout_ms: Connection timeout in milliseconds
    """
    uri: str = field(default_factory=lambda: os.getenv("MONGODB_URI", ""))
    database_name: str = field(default_factory=lambda: os.getenv("DATABASE_NAME", "test_database"))
    timeout_ms: int = field(default_factory=lambda: int(os.getenv("MONGODB_TIMEOUT_MS", "5000")))


@dataclass
class AzureOpenAIConfig:
    """
    Azure OpenAI API configuration.
    
    Attributes:
        api_key: Azure OpenAI API key
        endpoint: Azure OpenAI endpoint URL
        deployment: Model deployment name (e.g., gpt-4o)
        api_version: API version to use
        temperature: Model temperature (0.0-1.0, lower = more deterministic)
        max_tokens: Maximum tokens in response
    """
    api_key: str = field(default_factory=lambda: os.getenv("AZURE_OPENAI_API_KEY", ""))
    endpoint: str = field(default_factory=lambda: os.getenv("AZURE_OPENAI_ENDPOINT", ""))
    deployment: str = field(default_factory=lambda: os.getenv("AZURE_OPENAI_DEPLOYMENT", "gpt-4o"))
    api_version: str = field(default_factory=lambda: os.getenv("AZURE_OPENAI_API_VERSION", "2024-12-01-preview"))
    temperature: float = field(default_factory=lambda: float(os.getenv("LLM_TEMPERATURE", "0.1")))
    max_tokens: int = field(default_factory=lambda: int(os.getenv("LLM_MAX_TOKENS", "4096")))


@dataclass
class WhatsAppConfig:
    """
    WhatsApp Business API configuration.
    
    Attributes:
        token: WhatsApp API access token
        phone_number_id: WhatsApp Business phone number ID
        verify_token: Webhook verification token (you create this)
        api_version: Facebook Graph API version
    """
    token: str = field(default_factory=lambda: os.getenv("WHATSAPP_TOKEN", ""))
    phone_number_id: str = field(default_factory=lambda: os.getenv("WHATSAPP_PHONE_NUMBER_ID", ""))
    verify_token: str = field(default_factory=lambda: os.getenv("VERIFY_TOKEN", "your_verify_token"))
    api_version: str = field(default_factory=lambda: os.getenv("WHATSAPP_API_VERSION", "v22.0"))


@dataclass
class AgentConfig:
    """
    ReAct Agent configuration.
    
    Attributes:
        max_attempts: Maximum query retry attempts before giving up
        sample_docs_count: Number of documents to sample for schema discovery
    """
    max_attempts: int = field(default_factory=lambda: int(os.getenv("MAX_ATTEMPTS", "5")))
    sample_docs_count: int = field(default_factory=lambda: int(os.getenv("SAMPLE_DOCS_COUNT", "3")))


@dataclass
class ServerConfig:
    """
    Flask server configuration.
    
    Attributes:
        port: Server port number
        host: Server host address (0.0.0.0 for external access)
        debug: Enable Flask debug mode
        secret_key: Flask secret key for session management
    """
    port: int = field(default_factory=lambda: int(os.getenv("PORT", "5000")))
    host: str = field(default_factory=lambda: os.getenv("HOST", "0.0.0.0"))
    debug: bool = field(default_factory=lambda: os.getenv("DEBUG", "false").lower() == "true")
    secret_key: str = field(default_factory=lambda: os.getenv("FLASK_SECRET_KEY", "change-this-secret-key"))


# =============================================================================
# MAIN CONFIGURATION CLASS
# =============================================================================

@dataclass
class AppConfig:
    """
    Main application configuration combining all sub-configurations.
    
    This is the primary configuration object used throughout the application.
    It aggregates all configuration categories and provides validation.
    
    Attributes:
        mongodb: MongoDB connection settings
        azure_openai: Azure OpenAI API settings
        whatsapp: WhatsApp Business API settings
        agent: ReAct agent settings
        server: Flask server settings
    
    Example:
        >>> from config import config
        >>> print(config.mongodb.database_name)
        'my_database'
        >>> print(config.agent.max_attempts)
        5
    """
    mongodb: MongoDBConfig = field(default_factory=MongoDBConfig)
    azure_openai: AzureOpenAIConfig = field(default_factory=AzureOpenAIConfig)
    whatsapp: WhatsAppConfig = field(default_factory=WhatsAppConfig)
    agent: AgentConfig = field(default_factory=AgentConfig)
    server: ServerConfig = field(default_factory=ServerConfig)
    
    def validate(self) -> List[str]:
        """
        Validate all required configuration is present.
        
        Returns:
            List[str]: List of error messages for missing config (empty if valid)
        
        Example:
            >>> errors = config.validate()
            >>> if errors:
            ...     print("Fix these:", errors)
        """
        errors = []
        
        # MongoDB is required
        if not self.mongodb.uri:
            errors.append("MONGODB_URI is required")
        if not self.mongodb.database_name:
            errors.append("DATABASE_NAME is required")
        
        # Azure OpenAI is required
        if not self.azure_openai.api_key:
            errors.append("AZURE_OPENAI_API_KEY is required")
        if not self.azure_openai.endpoint:
            errors.append("AZURE_OPENAI_ENDPOINT is required")
        
        return errors
    
    def validate_whatsapp(self) -> List[str]:
        """
        Validate WhatsApp-specific configuration.
        
        Returns:
            List[str]: List of missing WhatsApp config items
        """
        errors = []
        if not self.whatsapp.token:
            errors.append("WHATSAPP_TOKEN")
        if not self.whatsapp.phone_number_id:
            errors.append("WHATSAPP_PHONE_NUMBER_ID")
        return errors
    
    def is_whatsapp_configured(self) -> bool:
        """
        Check if WhatsApp integration is fully configured.
        
        Returns:
            bool: True if all WhatsApp settings are present
        """
        return len(self.validate_whatsapp()) == 0


# =============================================================================
# GLOBAL CONFIG INSTANCE
# =============================================================================

# Create global config instance - import this in other modules
config = AppConfig()