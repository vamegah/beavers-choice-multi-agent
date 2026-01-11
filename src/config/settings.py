# src/config/settings.py
"""
Configuration settings for the multi-agent system.
Supports multiple environments and configuration sources.
"""
import logging
import os
import secrets
from enum import Enum
from typing import Any, Dict, List, Optional

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings


class Environment(str, Enum):
    """Environment types"""

    DEVELOPMENT = "development"
    STAGING = "staging"
    PRODUCTION = "production"
    TESTING = "testing"


class LLMProvider(str, Enum):
    """Supported LLM providers"""

    OPENAI = "openai"
    ANTHROPIC = "anthropic"
    AZURE_OPENAI = "azure_openai"
    LOCAL = "local"


class VectorStoreType(str, Enum):
    """Supported vector store types"""

    QDRANT = "qdrant"
    PINECONE = "pinecone"
    WEAVIATE = "weaviate"
    CHROMA = "chroma"
    FAISS = "faiss"


class Settings(BaseSettings):
    """Application settings"""

    # ===== Application =====
    APP_NAME: str = "Beaver's Choice Paper Company Sales System"
    APP_VERSION: str = "1.0.0"
    ENVIRONMENT: Environment = Field(default=Environment.DEVELOPMENT)
    DEBUG: bool = Field(default=False)
    SECRET_KEY: str = Field(default_factory=lambda: secrets.token_urlsafe(32))
    API_PREFIX: str = "/api/v1"

    # ===== Server =====
    HOST: str = "0.0.0.0"
    PORT: int = 8000
    WORKERS: int = 4
    RELOAD: bool = Field(default=False)

    # ===== CORS =====
    CORS_ORIGINS: List[str] = Field(default=["http://localhost:3000"])
    CORS_CREDENTIALS: bool = True
    CORS_METHODS: List[str] = Field(default=["*"])
    CORS_HEADERS: List[str] = Field(default=["*"])

    # ===== LLM Configuration =====
    LLM_PROVIDER: LLMProvider = Field(default=LLMProvider.OPENAI)

    # OpenAI
    OPENAI_API_KEY: Optional[str] = None
    OPENAI_API_BASE: Optional[str] = None
    OPENAI_MODEL: str = "gpt-4-turbo-preview"
    OPENAI_TEMPERATURE: float = 0.1
    OPENAI_MAX_TOKENS: int = 4000

    # Anthropic
    ANTHROPIC_API_KEY: Optional[str] = None
    ANTHROPIC_MODEL: str = "claude-3-opus-20240229"

    # Azure OpenAI
    AZURE_OPENAI_API_KEY: Optional[str] = None
    AZURE_OPENAI_ENDPOINT: Optional[str] = None
    AZURE_OPENAI_DEPLOYMENT: Optional[str] = None
    AZURE_OPENAI_API_VERSION: str = "2024-02-01"

    # Local models
    LOCAL_MODEL_PATH: Optional[str] = None
    LOCAL_MODEL_DEVICE: str = "cuda"

    # ===== Database =====
    DATABASE_URL: str = Field(
        default="postgresql+asyncpg://postgres:password@localhost:5432/beavers_choice"
    )
    DATABASE_POOL_SIZE: int = 20
    DATABASE_MAX_OVERFLOW: int = 40
    DATABASE_POOL_RECYCLE: int = 3600
    DATABASE_ECHO: bool = Field(default=False)

    # ===== Redis =====
    REDIS_URL: str = Field(default="redis://localhost:6379/0")
    REDIS_PASSWORD: Optional[str] = None
    REDIS_MAX_CONNECTIONS: int = 100
    REDIS_STATE_TTL: int = 86400  # 24 hours

    # ===== Vector Database =====
    VECTOR_DB_PROVIDER: str = "qdrant"
    VECTOR_STORE_TYPE: VectorStoreType = VectorStoreType.QDRANT
    QDRANT_HOST: str = "localhost"
    QDRANT_PORT: int = 6333
    QDRANT_GRPC_PORT: int = 6334
    QDRANT_API_KEY: Optional[str] = None
    QDRANT_PREFER_GRPC: bool = True
    QDRANT_COLLECTION_PREFIX: str = "beavers_choice"

    # ===== Agent Configuration =====
    AGENT_TIMEOUT_SECONDS: int = 30
    AGENT_MAX_RETRIES: int = 3
    AGENT_THINKING_TIME_MS: int = 500
    AGENT_PARALLEL_EXECUTION: bool = True
    AGENT_MAX_PARALLEL_TASKS: int = 10

    # ===== Routing Configuration =====
    ROUTING_THRESHOLD: float = 0.7
    ROUTING_PRIORITY_WEIGHTS: Dict[str, float] = Field(
        default={"emergency": 1.0, "high": 0.8, "normal": 0.5, "low": 0.3}
    )
    ROUTING_FALLBACK_AGENT: str = "customer_support_agent"

    # ===== State Management =====
    STATE_PERSISTENCE_INTERVAL_SECONDS: int = 60
    STATE_CLEANUP_INTERVAL_HOURS: int = 24
    STATE_MAX_CONVERSATION_LENGTH: int = 100
    STATE_COMPRESSION_ENABLED: bool = True

    # ===== RAG Configuration =====
    RAG_EMBEDDING_MODEL: str = "sentence-transformers/all-mpnet-base-v2"
    EMBEDDING_MODEL: str = (
        "sentence-transformers/all-mpnet-base-v2"  # Alias for compatibility
    )
    RAG_CHUNK_SIZE: int = 1000
    RAG_CHUNK_OVERLAP: int = 200
    RAG_SIMILARITY_THRESHOLD: float = 0.7
    RAG_MAX_RETRIEVAL_DOCS: int = 10
    RAG_ENABLE_HYBRID_SEARCH: bool = True

    # ===== Observability =====
    LOG_LEVEL: str = "INFO"
    LOG_FORMAT: str = "json"
    ENABLE_METRICS: bool = True
    ENABLE_TRACING: bool = True
    TRACING_SAMPLE_RATE: float = 0.1
    METRICS_PORT: int = 9090

    # ===== Security =====
    API_KEY_HEADER: str = "X-API-Key"
    RATE_LIMIT_ENABLED: bool = True
    RATE_LIMIT_REQUESTS: int = 100
    RATE_LIMIT_PERIOD_SECONDS: int = 60
    JWT_SECRET_KEY: Optional[str] = None
    JWT_ALGORITHM: str = "HS256"
    JWT_ACCESS_TOKEN_EXPIRE_MINUTES: int = 30

    # ===== External Services =====
    EMAIL_SERVICE_URL: Optional[str] = None
    SMS_SERVICE_URL: Optional[str] = None
    PAYMENT_GATEWAY_URL: Optional[str] = None
    CRM_API_URL: Optional[str] = None
    ERP_API_URL: Optional[str] = None

    # ===== File Storage =====
    UPLOAD_DIR: str = "./data/uploads"
    KNOWLEDGE_BASE_DIR: str = "./data/knowledge_base"
    EMBEDDINGS_DIR: str = "./data/embeddings"
    EMBEDDINGS_PATH: str = "./data/embeddings"  # Alias for compatibility
    LOGS_DIR: str = "./data/logs"

    # ===== Company Specific =====
    COMPANY_NAME: str = "Beaver's Choice Paper Company"
    DEFAULT_CURRENCY: str = "USD"
    DEFAULT_TIMEZONE: str = "America/New_York"
    BUSINESS_HOURS_START: int = 9
    BUSINESS_HOURS_END: int = 17
    EMERGENCY_CONTACT: str = "support@beaverschoice.com"

    # Email Service
    EMAIL_API_KEY: Optional[str] = os.getenv("EMAIL_API_KEY")
    EMAIL_BASE_URL: str = os.getenv("EMAIL_BASE_URL", "https://api.emailservice.com")
    DEFAULT_FROM_EMAIL: str = os.getenv(
        "DEFAULT_FROM_EMAIL", "noreply@beaverschoice.com"
    )
    DEFAULT_FROM_NAME: str = os.getenv(
        "DEFAULT_FROM_NAME", "Beaver's Choice Paper Company"
    )

    # SMS Service
    SMS_API_KEY: Optional[str] = os.getenv("SMS_API_KEY")
    SMS_BASE_URL: str = os.getenv("SMS_BASE_URL", "https://api.smsservice.com")
    DEFAULT_SMS_FROM: str = os.getenv("DEFAULT_SMS_FROM", "BeaverChoice")

    # Payment Gateway
    PAYMENT_API_KEY: Optional[str] = os.getenv("PAYMENT_API_KEY")
    PAYMENT_BASE_URL: str = os.getenv(
        "PAYMENT_BASE_URL", "https://api.paymentservice.com"
    )

    # Credit Check Service
    CREDIT_CHECK_API_KEY: Optional[str] = os.getenv("CREDIT_CHECK_API_KEY")
    CREDIT_CHECK_BASE_URL: str = os.getenv(
        "CREDIT_CHECK_BASE_URL", "https://api.creditservice.com"
    )

    # Shipping Service
    SHIPPING_API_KEY: Optional[str] = os.getenv("SHIPPING_API_KEY")
    SHIPPING_BASE_URL: str = os.getenv(
        "SHIPPING_BASE_URL", "https://api.shippingservice.com"
    )

    # Weather Service
    WEATHER_API_KEY: Optional[str] = os.getenv("WEATHER_API_KEY")
    WEATHER_BASE_URL: str = os.getenv(
        "WEATHER_BASE_URL", "https://api.weatherservice.com"
    )

    # Market Data Service
    MARKET_DATA_API_KEY: Optional[str] = os.getenv("MARKET_DATA_API_KEY")
    MARKET_DATA_BASE_URL: str = os.getenv(
        "MARKET_DATA_BASE_URL", "https://api.marketdataservice.com"
    )

    # External Service Timeouts (seconds)
    EXTERNAL_SERVICE_TIMEOUT: int = int(os.getenv("EXTERNAL_SERVICE_TIMEOUT", "30"))
    EXTERNAL_SERVICE_MAX_RETRIES: int = int(
        os.getenv("EXTERNAL_SERVICE_MAX_RETRIES", "3")
    )

    # Mock Mode for Development
    MOCK_EXTERNAL_SERVICES: bool = (
        os.getenv("MOCK_EXTERNAL_SERVICES", "False").lower() == "true"
    )

    class Config:
        env_file = ".env"
        env_file_encoding = "utf-8"
        case_sensitive = False
        extra = "ignore"

    @field_validator("DEBUG", mode="before")
    def set_debug_from_environment(cls, v, values):
        """Set debug mode based on environment"""
        env = values.data.get("ENVIRONMENT", Environment.DEVELOPMENT)
        if env == Environment.DEVELOPMENT:
            return True
        return v

    @field_validator("DATABASE_URL")
    def validate_database_url(cls, v):
        """Ensure database URL is valid"""
        if not v:
            raise ValueError("DATABASE_URL is required")
        valid_prefixes = (
            "postgresql://",
            "postgresql+asyncpg://",
            "sqlite://",
            "sqlite+aiosqlite:///",
        )
        if not v.startswith(valid_prefixes):
            raise ValueError(f"DATABASE_URL must start with one of: {valid_prefixes}")
        return v

    @field_validator("LOG_LEVEL")
    def validate_log_level(cls, v):
        """Validate log level"""
        valid_levels = ["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"]
        if v.upper() not in valid_levels:
            raise ValueError(f"LOG_LEVEL must be one of {valid_levels}")
        return v.upper()

    @property
    def is_development(self) -> bool:
        """Check if running in development environment"""
        return self.ENVIRONMENT == Environment.DEVELOPMENT

    @property
    def is_production(self) -> bool:
        """Check if running in production environment"""
        return self.ENVIRONMENT == Environment.PRODUCTION

    @property
    def is_testing(self) -> bool:
        """Check if running in testing environment"""
        return self.ENVIRONMENT == Environment.TESTING

    @property
    def database_url_async(self) -> str:
        """Get async database URL"""
        if self.DATABASE_URL.startswith("postgresql://"):
            return self.DATABASE_URL.replace(
                "postgresql://", "postgresql+asyncpg://", 1
            )
        return self.DATABASE_URL

    def get_llm_config(self) -> Dict[str, Any]:
        """Get LLM configuration based on provider"""
        if self.LLM_PROVIDER == LLMProvider.OPENAI:
            return {
                "api_key": self.OPENAI_API_KEY,
                "model": self.OPENAI_MODEL,
                "temperature": self.OPENAI_TEMPERATURE,
                "max_tokens": self.OPENAI_MAX_TOKENS,
                "base_url": self.OPENAI_API_BASE,
            }
        elif self.LLM_PROVIDER == LLMProvider.ANTHROPIC:
            return {
                "api_key": self.ANTHROPIC_API_KEY,
                "model": self.ANTHROPIC_MODEL,
            }
        elif self.LLM_PROVIDER == LLMProvider.AZURE_OPENAI:
            return {
                "api_key": self.AZURE_OPENAI_API_KEY,
                "endpoint": self.AZURE_OPENAI_ENDPOINT,
                "deployment": self.AZURE_OPENAI_DEPLOYMENT,
                "api_version": self.AZURE_OPENAI_API_VERSION,
            }
        else:  # LOCAL
            return {
                "model_path": self.LOCAL_MODEL_PATH,
                "device": self.LOCAL_MODEL_DEVICE,
            }

    def get_vector_db_config(self) -> Dict[str, Any]:
        """Get vector database configuration"""
        if self.VECTOR_DB_PROVIDER == "qdrant":
            return {
                "host": self.QDRANT_HOST,
                "port": self.QDRANT_PORT,
                "grpc_port": self.QDRANT_GRPC_PORT,
                "api_key": self.QDRANT_API_KEY,
                "prefer_grpc": self.QDRANT_PREFER_GRPC,
            }
        return {}


# Global settings instance
settings = Settings()

# Environment-based overrides
if settings.is_development:
    settings.DEBUG = True
    settings.DATABASE_ECHO = True
    settings.LOG_LEVEL = "DEBUG"

elif settings.is_production:
    settings.DEBUG = False
    settings.DATABASE_ECHO = False
    settings.LOG_LEVEL = "INFO"
    settings.AGENT_THINKING_TIME_MS = 100
    settings.STATE_COMPRESSION_ENABLED = True
