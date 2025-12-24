"""
Configuration Module
====================

Handles all application configuration settings.

Usage:
    from config import config
    
    print(config.mongodb.database_name)
"""

import os
from dataclasses import dataclass, field
from typing import List
from dotenv import load_dotenv

load_dotenv()


@dataclass
class MongoDBConfig:
    """MongoDB connection configuration."""
    uri: str = field(default_factory=lambda: os.getenv("MONGODB_URI", ""))
    database_name: str = field(default_factory=lambda: os.getenv("DATABASE_NAME", "test_database"))
    timeout_ms: int = field(default_factory=lambda: int(os.getenv("MONGODB_TIMEOUT_MS", "5000")))


@dataclass
class AzureOpenAIConfig:
    """Azure OpenAI API configuration."""
    api_key: str = field(default_factory=lambda: os.getenv("AZURE_OPENAI_API_KEY", ""))
    endpoint: str = field(default_factory=lambda: os.getenv("AZURE_OPENAI_ENDPOINT", ""))
    deployment: str = field(default_factory=lambda: os.getenv("AZURE_OPENAI_DEPLOYMENT", "gpt-4o"))
    api_version: str = field(default_factory=lambda: os.getenv("AZURE_OPENAI_API_VERSION", "2024-12-01-preview"))
    temperature: float = field(default_factory=lambda: float(os.getenv("LLM_TEMPERATURE", "0.1")))
    max_tokens: int = field(default_factory=lambda: int(os.getenv("LLM_MAX_TOKENS", "4096")))


@dataclass
class WhatsAppConfig:
    """WhatsApp Business API configuration."""
    token: str = field(default_factory=lambda: os.getenv("WHATSAPP_TOKEN", ""))
    phone_number_id: str = field(default_factory=lambda: os.getenv("WHATSAPP_PHONE_NUMBER_ID", ""))
    verify_token: str = field(default_factory=lambda: os.getenv("VERIFY_TOKEN", "your_verify_token"))
    api_version: str = field(default_factory=lambda: os.getenv("WHATSAPP_API_VERSION", "v22.0"))


@dataclass
class AgentConfig:
    """ReAct Agent configuration."""
    max_attempts: int = field(default_factory=lambda: int(os.getenv("MAX_ATTEMPTS", "5")))
    sample_docs_count: int = field(default_factory=lambda: int(os.getenv("SAMPLE_DOCS_COUNT", "3")))


@dataclass
class ServerConfig:
    """Flask server configuration."""
    port: int = field(default_factory=lambda: int(os.getenv("PORT", "5000")))
    host: str = field(default_factory=lambda: os.getenv("HOST", "0.0.0.0"))
    debug: bool = field(default_factory=lambda: os.getenv("DEBUG", "false").lower() == "true")
    secret_key: str = field(default_factory=lambda: os.getenv("FLASK_SECRET_KEY", "change-this-secret-key"))


@dataclass
class AppConfig:
    """Main application configuration."""
    mongodb: MongoDBConfig = field(default_factory=MongoDBConfig)
    azure_openai: AzureOpenAIConfig = field(default_factory=AzureOpenAIConfig)
    whatsapp: WhatsAppConfig = field(default_factory=WhatsAppConfig)
    agent: AgentConfig = field(default_factory=AgentConfig)
    server: ServerConfig = field(default_factory=ServerConfig)
    
    def validate(self) -> List[str]:
        """Validate required configuration."""
        errors = []
        if not self.mongodb.uri:
            errors.append("MONGODB_URI is required")
        if not self.mongodb.database_name:
            errors.append("DATABASE_NAME is required")
        if not self.azure_openai.api_key:
            errors.append("AZURE_OPENAI_API_KEY is required")
        if not self.azure_openai.endpoint:
            errors.append("AZURE_OPENAI_ENDPOINT is required")
        return errors
    
    def validate_whatsapp(self) -> List[str]:
        """Validate WhatsApp configuration."""
        errors = []
        if not self.whatsapp.token:
            errors.append("WHATSAPP_TOKEN")
        if not self.whatsapp.phone_number_id:
            errors.append("WHATSAPP_PHONE_NUMBER_ID")
        return errors
    
    def is_whatsapp_configured(self) -> bool:
        """Check if WhatsApp is fully configured."""
        return len(self.validate_whatsapp()) == 0


# Global config instance
config = AppConfig()