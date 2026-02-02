"""
Email Connector Service Configuration
100% Match with Monolith

Environment-based configuration using Pydantic Settings.
Supports AWS Secrets Manager for secure credential storage.
"""

from typing import Optional
from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Service configuration loaded from environment variables."""
    
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore"
    )
    
    # Service Configuration
    SERVICE_NAME: str = Field(default="email-connector", description="Service name")
    SERVICE_VERSION: str = Field(default="1.0.0", description="Service version")
    PORT: int = Field(default=3016, description="Service port")
    HOST: str = Field(default="0.0.0.0", description="Service host")
    ENVIRONMENT: str = Field(default="development", description="Environment")
    DEBUG: bool = Field(default=False, description="Debug mode")
    
    # SMTP Configuration
    SMTP_HOST: str = Field(default="smtp.gmail.com", description="SMTP host")
    SMTP_PORT: int = Field(default=587, description="SMTP port")
    SMTP_USERNAME: str = Field(default="", description="SMTP username")
    SMTP_PASSWORD: str = Field(default="", description="SMTP password")
    SMTP_USE_TLS: bool = Field(default=True, description="Use TLS for SMTP")
    SMTP_FROM_ADDRESS: str = Field(default="", description="Default from email address")
    SMTP_FROM_NAME: str = Field(default="Amanah Agent AI", description="Default from name")
    
    # IMAP Configuration (for receiving emails)
    IMAP_HOST: str = Field(default="imap.gmail.com", description="IMAP host")
    IMAP_PORT: int = Field(default=993, description="IMAP port")
    IMAP_USERNAME: str = Field(default="", description="IMAP username")
    IMAP_PASSWORD: str = Field(default="", description="IMAP password")
    IMAP_USE_SSL: bool = Field(default=True, description="Use SSL for IMAP")
    
    # Email Polling Settings
    POLL_INTERVAL_SECONDS: int = Field(default=60, description="Email polling interval")
    POLL_BATCH_SIZE: int = Field(default=50, description="Max emails to fetch per poll")
    
    # RabbitMQ Configuration (Remote - Matches Monolith)
    RABBITMQ_URL: str = Field(
        default="amqp://guest:guest@rabbitmq:5672/",
        description="RabbitMQ connection URL"
    )
    
    # Redis Configuration (Remote - Matches Monolith)
    REDIS_URL: str = Field(
        default="redis://:password@redis-host:6379/0",
        description="Redis connection URL"
    )
    
    # Omnichannel Gateway Service
    OMNICHANNEL_GATEWAY_URL: str = Field(
        default="http://omnichannel-service:3005",
        description="Omnichannel Gateway service URL"
    )
    OMNICHANNEL_API_KEY: str = Field(default="", description="API key for Omnichannel Gateway")
    
    # Webhook Configuration
    WEBHOOK_SECRET: str = Field(default="", description="Webhook secret for verification")
    
    # Security
    API_KEY: str = Field(default="dev-api-key", description="Internal API key")
    JWT_SECRET_KEY: str = Field(default="your-secret-key-change-in-production", description="JWT secret key")
    JWT_ALGORITHM: str = Field(default="HS256", description="JWT algorithm")
    
    # AWS Configuration (Matches Monolith)
    USE_KMS: bool = Field(default=False, description="Use AWS Secrets Manager/KMS for secrets")
    AWS_ACCESS_KEY_ID: Optional[str] = Field(default=None, description="AWS access key ID")
    AWS_SECRET_ACCESS_KEY: Optional[str] = Field(default=None, description="AWS secret access key")
    AWS_REGION: str = Field(default="ap-southeast-3", description="AWS region")
    AWS_SECRET_PREFIX: str = Field(default="amanahagentai/staging", description="Prefix for AWS secrets")
    
    # CORS Configuration
    CORS_ORIGINS: str = Field(
        default="http://localhost:3000,http://localhost:8080,https://portal.amanahagent.cloud",
        description="Allowed CORS origins (comma-separated)"
    )
    
    # Logging
    LOG_LEVEL: str = Field(default="INFO", description="Logging level")
    LOG_FORMAT: str = Field(default="json", description="Log format (json/text)")
    
    @property
    def is_production(self) -> bool:
        """Check if running in production environment."""
        return self.ENVIRONMENT.lower() == "production"
    
    @property
    def is_development(self) -> bool:
        """Check if running in development environment."""
        return self.ENVIRONMENT.lower() == "development"
    
    @property
    def cors_origins_list(self) -> list:
        """Get CORS origins as a list."""
        return [origin.strip() for origin in self.CORS_ORIGINS.split(",")]


# Global settings instance
settings = Settings()


def _load_aws_secrets():
    """
    Load secrets from AWS Secrets Manager when USE_KMS=true.
    Follows monolith implementation for 100% parity.
    
    ISO 27001 A.10.1.2 - Key Management
    SOC2 CC6.1 - Secure Key Storage
    """
    if not settings.USE_KMS:
        return

    try:
        import boto3
        import json

        prefix = settings.AWS_SECRET_PREFIX or "amanahagentai"
        region = settings.AWS_REGION or "ap-southeast-3"

        # Get AWS credentials from settings (bootstrap credentials in .env)
        access_key = settings.AWS_ACCESS_KEY_ID
        secret_key = settings.AWS_SECRET_ACCESS_KEY

        if access_key and secret_key:
            client = boto3.client(
                'secretsmanager',
                region_name=region,
                aws_access_key_id=access_key,
                aws_secret_access_key=secret_key
            )
        else:
            client = boto3.client('secretsmanager', region_name=region)

        # JSON path mapping: (category, key) -> settings attribute
        SECRETS_MAPPING = {
            "SMTP_PASSWORD": ("channels", "smtp_password"),
            "IMAP_PASSWORD": ("channels", "imap_password"),
            "RABBITMQ_URL": ("infrastructure", "rabbitmq_url"),
            "REDIS_URL": ("infrastructure", "redis_url"),
            "API_KEY": ("app", "api_key"),
            "JWT_SECRET_KEY": ("app", "secret_key"),
        }

        # Load from consolidated secret (single JSON)
        consolidated_name = f"{prefix}/config"
        print(f"[AWS] Loading secrets from {consolidated_name}...")
        
        try:
            response = client.get_secret_value(SecretId=consolidated_name)
            secrets_data = json.loads(response.get('SecretString', '{}'))

            loaded = 0
            for attr_name, (category, key) in SECRETS_MAPPING.items():
                value = secrets_data.get(category, {}).get(key)
                if value:
                    if hasattr(settings, attr_name):
                        setattr(settings, attr_name, value)
                        loaded += 1

            print(f"[AWS] Loaded {loaded} secrets from {consolidated_name}")
        except client.exceptions.ResourceNotFoundException:
            print(f"[AWS] Secret {consolidated_name} not found")

    except ImportError:
        print("[AWS] boto3 not installed - cannot load secrets from AWS")
    except Exception as e:
        print(f"[AWS] Failed to load secrets: {e}")


# Load AWS secrets if USE_KMS=true
_load_aws_secrets()
