# src/external/credit_check_service.py
"""
Credit check service integration for customer credit verification.
Supports multiple credit bureaus and fraud detection.
"""

import asyncio
import hashlib
import json
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from enum import Enum
from typing import Any, Dict, List, Optional, Tuple

import aiohttp
from pydantic import BaseModel, Field, field_validator
from tenacity import (
    retry,
    retry_if_exception_type,
    stop_after_attempt,
    wait_exponential,
)

from ..config.logging import get_logger
from ..config.settings import settings
from ..core.exceptions import ExternalServiceError, ValidationError

logger = get_logger(__name__)


class CreditBureau(str, Enum):
    """Supported credit bureaus."""

    EQUIFAX = "equifax"
    EXPERIAN = "experian"
    TRANSUNION = "transunion"
    DUN_AND_BRADSTREET = "dun_and_bradstreet"  # For business credit


class CreditCheckRequest(BaseModel):
    """Credit check request model."""

    customer_id: Optional[str] = None
    first_name: str
    last_name: str
    email: Optional[str] = None
    phone: Optional[str] = None
    date_of_birth: Optional[str] = None
    ssn_last_four: Optional[str] = None
    address: Optional[Dict[str, str]] = None
    company_name: Optional[str] = None
    ein: Optional[str] = None  # Employer Identification Number for businesses
    requested_amount: Optional[Decimal] = None
    bureau: CreditBureau = CreditBureau.EQUIFAX
    purpose: str = "credit_application"

    @field_validator("ssn_last_four")
    @classmethod
    def validate_ssn_last_four(cls, v):
        """Validate SSN last four digits."""
        if v and (len(v) != 4 or not v.isdigit()):
            raise ValueError("SSN last four must be 4 digits")
        return v

    @field_validator("requested_amount")
    @classmethod
    def validate_requested_amount(cls, v):
        """Validate requested amount."""
        if v and v <= 0:
            raise ValueError("Requested amount must be positive")
        return v


class CreditScore(BaseModel):
    """Credit score model."""

    score: int = Field(..., ge=300, le=850)
    bureau: CreditBureau
    model: str = "FICO_8"  # FICO 8, VantageScore 3.0, etc.
    date: datetime
    factors: List[str] = Field(default_factory=list)
    percentile: Optional[float] = None


class CreditReport(BaseModel):
    """Credit report model."""

    request_id: str
    customer_id: Optional[str] = None
    scores: List[CreditScore] = Field(default_factory=list)
    risk_level: str  # low, medium, high, very_high
    recommendation: str  # approve, review, decline
    credit_limit_suggestion: Optional[Decimal] = None
    interest_rate_suggestion: Optional[float] = None
    fraud_indicators: List[str] = Field(default_factory=list)
    public_records: List[Dict[str, Any]] = Field(default_factory=list)
    inquiries: List[Dict[str, Any]] = Field(default_factory=list)
    accounts: List[Dict[str, Any]] = Field(default_factory=list)
    generated_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    expires_at: Optional[datetime] = None


class CreditCheckResult(BaseModel):
    """Credit check result model."""

    success: bool
    report: Optional[CreditReport] = None
    error_message: Optional[str] = None
    request_id: Optional[str] = None
    processing_time_ms: Optional[float] = None


class CreditCheckService:
    """
    Service for checking customer credit through external bureaus.
    Supports caching, retry logic, and multiple bureau integrations.
    """

    def __init__(self, api_key: Optional[str] = None, timeout: int = 30):
        """
        Initialize credit check service.

        Args:
            api_key: API key for credit bureau service
            timeout: Request timeout in seconds
        """
        self.api_key = api_key or settings.CREDIT_CHECK_API_KEY
        self.timeout = timeout
        self.base_url = settings.CREDIT_CHECK_BASE_URL
        # Simple in-memory cache (replace with Redis in production)
        self.cache = {}
        self.session: Optional[aiohttp.ClientSession] = None

        # Service configuration
        self.config = {
            "max_retries": 3,
            "cache_ttl": 3600,  # 1 hour cache TTL
            "mock_mode": settings.DEBUG
            and not self.api_key,  # Mock in debug without API key
            "bureau_priority": [
                CreditBureau.EQUIFAX,
                CreditBureau.EXPERIAN,
                CreditBureau.TRANSUNION,
            ],
        }

        logger.info(
            f"CreditCheckService initialized (mock_mode: {self.config['mock_mode']})"
        )

    async def __aenter__(self):
        """Async context manager entry."""
        await self.connect()
        return self

    async def __aexit__(self, exc_type, exc_val, exc_tb):
        """Async context manager exit."""
        await self.disconnect()

    async def connect(self):
        """Establish connection pool."""
        if not self.session:
            self.session = aiohttp.ClientSession(
                timeout=aiohttp.ClientTimeout(total=self.timeout),
                headers={
                    "User-Agent": "BeaversChoice/1.0",
                    "Accept": "application/json",
                },
            )

    async def disconnect(self):
        """Close connection pool."""
        if self.session:
            await self.session.close()
            self.session = None

    def _generate_request_id(self, request_data: Dict[str, Any]) -> str:
        """Generate unique request ID from request data."""
        data_str = json.dumps(request_data, sort_keys=True, default=str)
        return hashlib.sha256(data_str.encode()).hexdigest()[:16]

    def _get_cache_key(self, request: CreditCheckRequest) -> str:
        """Generate cache key for request."""
        key_data = {
            "first_name": request.first_name.lower(),
            "last_name": request.last_name.lower(),
            "email": request.email.lower() if request.email else "",
            "bureau": request.bureau.value,
            "purpose": request.purpose,
        }
        if request.company_name:
            key_data["company_name"] = request.company_name.lower()
        if request.ein:
            key_data["ein"] = request.ein

        return hashlib.md5(json.dumps(key_data, sort_keys=True).encode()).hexdigest()

    async def _get_cached_report(self, cache_key: str) -> Optional[CreditReport]:
        """Get cached credit report."""
        if cache_key in self.cache:
            cached_item = self.cache[cache_key]
            if cached_item["expires_at"] > datetime.now(timezone.utc):
                logger.debug(f"Cache hit for key: {cache_key}")
                return cached_item["report"]
            else:
                # Cache expired
                del self.cache[cache_key]
        return None

    async def _cache_report(self, cache_key: str, report: CreditReport, ttl: int):
        """Cache credit report."""
        self.cache[cache_key] = {
            "report": report,
            "expires_at": datetime.now(timezone.utc) + timedelta(seconds=ttl),
            "cached_at": datetime.now(timezone.utc),
        }
        logger.debug(f"Cached report for key: {cache_key} (TTL: {ttl}s)")

    @retry(
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=1, min=4, max=10),
        retry=retry_if_exception_type((aiohttp.ClientError, asyncio.TimeoutError)),
    )
    async def _make_api_request(
        self, url: str, method: str = "POST", data: Optional[Dict[str, Any]] = None
    ) -> Dict[str, Any]:
        """
        Make API request to credit bureau with retry logic.

        Args:
            url: API endpoint URL
            method: HTTP method
            data: Request data

        Returns:
            API response as dictionary

        Raises:
            ExternalServiceError: If API request fails
        """
        if not self.session:
            await self.connect()

        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
        }

        try:
            start_time = datetime.now(timezone.utc)

            async with self.session.request(
                method=method, url=url, headers=headers, json=data, timeout=self.timeout
            ) as response:
                processing_time = (
                    datetime.now(timezone.utc) - start_time
                ).total_seconds() * 1000

                if response.status == 200:
                    result = await response.json()
                    logger.debug(
                        f"API request successful: {url} ({processing_time:.2f}ms)"
                    )
                    return result
                elif response.status == 400:
                    error_data = await response.json()
                    logger.warning(f"Bad request: {error_data}")
                    raise ValidationError(
                        f"Credit check validation failed: {error_data.get('message', 'Unknown error')}"
                    )
                elif response.status == 401:
                    raise ExternalServiceError(
                        "Invalid API credentials for credit check service"
                    )
                elif response.status == 403:
                    raise ExternalServiceError(
                        "Access forbidden to credit check service"
                    )
                elif response.status == 429:
                    raise ExternalServiceError(
                        "Rate limit exceeded for credit check service"
                    )
                else:
                    error_text = await response.text()
                    logger.error(
                        f"Credit check API error {response.status}: {error_text}"
                    )
                    raise ExternalServiceError(
                        f"Credit check failed with status {response.status}"
                    )

        except aiohttp.ClientError as e:
            logger.error(f"Network error during credit check: {e}")
            raise ExternalServiceError(f"Network error: {str(e)}")
        except asyncio.TimeoutError:
            logger.error(f"Timeout during credit check request to {url}")
            raise ExternalServiceError("Credit check request timed out")

    async def _mock_credit_check(
        self, request: CreditCheckRequest
    ) -> CreditCheckResult:
        """
        Mock credit check for development/testing.

        Args:
            request: Credit check request

        Returns:
            Mock credit check result
        """
        await asyncio.sleep(0.5)  # Simulate API delay

        # Generate deterministic score based on name hash
        name_hash = hashlib.md5(
            f"{request.first_name}{request.last_name}".encode()
        ).hexdigest()

        # Convert hash to score between 300-850
        score = 300 + (int(name_hash[:8], 16) % 551)

        # Determine risk level
        if score >= 750:
            risk_level = "low"
            recommendation = "approve"
            credit_limit = Decimal("10000.00")
            interest_rate = 5.5
        elif score >= 650:
            risk_level = "medium"
            recommendation = "approve"
            credit_limit = Decimal("5000.00")
            interest_rate = 8.5
        elif score >= 550:
            risk_level = "high"
            recommendation = "review"
            credit_limit = Decimal("2000.00")
            interest_rate = 12.5
        else:
            risk_level = "very_high"
            recommendation = "decline"
            credit_limit = Decimal("500.00")
            interest_rate = 18.5

        # Generate mock report
        report = CreditReport(
            request_id=self._generate_request_id(request.model_dump()),
            customer_id=request.customer_id,
            scores=[
                CreditScore(
                    score=score,
                    bureau=request.bureau,
                    model="FICO_8",
                    date=datetime.now(timezone.utc),
                    factors=[
                        "Length of credit history",
                        "Payment history",
                        "Credit utilization",
                    ],
                    percentile=score / 850 * 100,
                )
            ],
            risk_level=risk_level,
            recommendation=recommendation,
            credit_limit_suggestion=credit_limit,
            interest_rate_suggestion=interest_rate,
            fraud_indicators=[],
            public_records=[],
            inquiries=[
                {
                    "date": (
                        datetime.now(timezone.utc) - timedelta(days=30)
                    ).isoformat(),
                    "company": "Other Credit Provider",
                    "type": "hard_inquiry",
                }
            ],
            accounts=[
                {
                    "type": "credit_card",
                    "company": "Major Bank",
                    "balance": Decimal("1500.00"),
                    "limit": Decimal("5000.00"),
                    "status": "current",
                    "opened_date": (
                        datetime.now(timezone.utc) - timedelta(days=365 * 2)
                    ).isoformat(),
                }
            ],
            generated_at=datetime.now(timezone.utc),
            expires_at=datetime.now(timezone.utc) + timedelta(days=30),
        )

        return CreditCheckResult(
            success=True,
            report=report,
            request_id=report.request_id,
            processing_time_ms=500.0,
        )

    async def check_credit(
        self,
        request: CreditCheckRequest,
        use_cache: bool = True,
        fallback_bureaus: bool = True,
    ) -> CreditCheckResult:
        """
        Perform credit check for a customer.

        Args:
            request: Credit check request
            use_cache: Whether to use cached results
            fallback_bureaus: Whether to try other bureaus if primary fails

        Returns:
            Credit check result with report
        """
        start_time = datetime.now(timezone.utc)

        try:
            # Validate request
            if not self.api_key and not self.config["mock_mode"]:
                raise ExternalServiceError("Credit check API key not configured")

            # Check cache
            cache_key = self._get_cache_key(request)
            if use_cache:
                cached_report = await self._get_cached_report(cache_key)
                if cached_report:
                    processing_time = (
                        datetime.now(timezone.utc) - start_time
                    ).total_seconds() * 1000
                    return CreditCheckResult(
                        success=True,
                        report=cached_report,
                        request_id=cached_report.request_id,
                        processing_time_ms=processing_time,
                    )

            # Mock mode for development
            if self.config["mock_mode"]:
                logger.info(
                    f"Using mock credit check for {request.first_name} {request.last_name}"
                )
                result = await self._mock_credit_check(request)
                if use_cache:
                    await self._cache_report(
                        cache_key, result.report, self.config["cache_ttl"]
                    )
                return result

            # Real API call
            bureaus_to_try = [request.bureau]
            if fallback_bureaus:
                bureaus_to_try.extend(
                    [b for b in self.config["bureau_priority"] if b != request.bureau]
                )

            last_error = None
            for bureau in bureaus_to_try:
                try:
                    logger.info(
                        f"Checking credit with {bureau.value} for {request.first_name} {request.last_name}"
                    )

                    # Prepare API request
                    api_request = {
                        "personal_information": {
                            "first_name": request.first_name,
                            "last_name": request.last_name,
                            "email": request.email,
                            "phone": request.phone,
                            "date_of_birth": request.date_of_birth,
                            "ssn_last_four": request.ssn_last_four,
                            "address": request.address,
                        },
                        "business_information": (
                            {"company_name": request.company_name, "ein": request.ein}
                            if request.company_name
                            else None
                        ),
                        "request_metadata": {
                            "purpose": request.purpose,
                            "requested_amount": (
                                float(request.requested_amount)
                                if request.requested_amount
                                else None
                            ),
                            "bureau": bureau.value,
                            "customer_id": request.customer_id,
                        },
                    }

                    # Make API call
                    response = await self._make_api_request(
                        f"{self.base_url}/credit/check", data=api_request
                    )

                    # Parse response
                    report = self._parse_api_response(
                        response, bureau, request.customer_id
                    )

                    # Cache result
                    if use_cache:
                        await self._cache_report(
                            cache_key, report, self.config["cache_ttl"]
                        )

                    processing_time = (
                        datetime.now(timezone.utc) - start_time
                    ).total_seconds() * 1000

                    logger.info(
                        f"Credit check successful for {request.first_name} {request.last_name} - Score: {report.scores[0].score}"
                    )

                    return CreditCheckResult(
                        success=True,
                        report=report,
                        request_id=report.request_id,
                        processing_time_ms=processing_time,
                    )

                except Exception as e:
                    last_error = e
                    logger.warning(f"Credit check failed with {bureau.value}: {e}")
                    continue  # Try next bureau

            # All bureaus failed
            raise last_error or ExternalServiceError("All credit bureaus failed")

        except ValidationError as e:
            logger.error(f"Credit check validation error: {e}")
            processing_time = (
                datetime.now(timezone.utc) - start_time
            ).total_seconds() * 1000
            return CreditCheckResult(
                success=False, error_message=str(e), processing_time_ms=processing_time
            )
        except ExternalServiceError as e:
            logger.error(f"Credit check service error: {e}")
            processing_time = (
                datetime.now(timezone.utc) - start_time
            ).total_seconds() * 1000
            return CreditCheckResult(
                success=False, error_message=str(e), processing_time_ms=processing_time
            )
        except Exception as e:
            logger.error(f"Unexpected error during credit check: {e}")
            processing_time = (
                datetime.now(timezone.utc) - start_time
            ).total_seconds() * 1000
            return CreditCheckResult(
                success=False,
                error_message="Internal server error",
                processing_time_ms=processing_time,
            )

    def _parse_api_response(
        self, response: Dict[str, Any], bureau: CreditBureau, customer_id: Optional[str]
    ) -> CreditReport:
        """Parse API response into CreditReport model."""
        # Extract scores
        scores = []
        if "scores" in response:
            for score_data in response["scores"]:
                scores.append(
                    CreditScore(
                        score=score_data["score"],
                        bureau=CreditBureau(score_data.get("bureau", bureau.value)),
                        model=score_data.get("model", "FICO_8"),
                        date=datetime.fromisoformat(
                            score_data["date"].replace("Z", "+00:00")
                        ),
                        factors=score_data.get("factors", []),
                        percentile=score_data.get("percentile"),
                    )
                )

        # Extract other data
        risk_level = response.get("risk_level", "medium")
        recommendation = response.get("recommendation", "review")

        credit_limit = None
        if "credit_limit_suggestion" in response:
            credit_limit = Decimal(str(response["credit_limit_suggestion"]))

        interest_rate = response.get("interest_rate_suggestion")

        fraud_indicators = response.get("fraud_indicators", [])
        public_records = response.get("public_records", [])
        inquiries = response.get("inquiries", [])
        accounts = response.get("accounts", [])

        # Convert Decimal strings in accounts
        for account in accounts:
            if "balance" in account:
                account["balance"] = Decimal(str(account["balance"]))
            if "limit" in account:
                account["limit"] = Decimal(str(account["limit"]))

        # Create report
        return CreditReport(
            request_id=response["request_id"],
            customer_id=customer_id,
            scores=scores,
            risk_level=risk_level,
            recommendation=recommendation,
            credit_limit_suggestion=credit_limit,
            interest_rate_suggestion=interest_rate,
            fraud_indicators=fraud_indicators,
            public_records=public_records,
            inquiries=inquiries,
            accounts=accounts,
            generated_at=datetime.fromisoformat(
                response["generated_at"].replace("Z", "+00:00")
            ),
            expires_at=(
                datetime.fromisoformat(response["expires_at"].replace("Z", "+00:00"))
                if "expires_at" in response
                else None
            ),
        )

    async def check_credit_batch(
        self, requests: List[CreditCheckRequest], max_concurrent: int = 5
    ) -> List[CreditCheckResult]:
        """
        Perform batch credit checks.

        Args:
            requests: List of credit check requests
            max_concurrent: Maximum concurrent requests

        Returns:
            List of credit check results
        """
        semaphore = asyncio.Semaphore(max_concurrent)

        async def check_with_semaphore(
            request: CreditCheckRequest,
        ) -> CreditCheckResult:
            async with semaphore:
                return await self.check_credit(request)

        tasks = [check_with_semaphore(request) for request in requests]
        results = await asyncio.gather(*tasks, return_exceptions=True)

        # Handle exceptions in batch
        processed_results = []
        for i, result in enumerate(results):
            if isinstance(result, Exception):
                logger.error(f"Batch credit check failed for request {i}: {result}")
                processed_results.append(
                    CreditCheckResult(success=False, error_message=str(result))
                )
            else:
                processed_results.append(result)

        return processed_results

    async def verify_identity(
        self,
        first_name: str,
        last_name: str,
        date_of_birth: str,
        ssn_last_four: str,
        address: Dict[str, str],
    ) -> Tuple[bool, Optional[str]]:
        """
        Verify customer identity (KYC - Know Your Customer).

        Args:
            first_name: Customer first name
            last_name: Customer last name
            date_of_birth: Date of birth (YYYY-MM-DD)
            ssn_last_four: Last 4 digits of SSN
            address: Address information

        Returns:
            Tuple of (is_verified, verification_id)
        """
        try:
            if self.config["mock_mode"]:
                # Mock verification for development
                await asyncio.sleep(0.2)
                # Simple verification logic (always passes with mock)
                verification_id = f"VER-{hashlib.md5(f'{first_name}{last_name}{date_of_birth}'.encode()).hexdigest()[:12]}"
                return True, verification_id

            # Real API call
            verification_request = {
                "personal_information": {
                    "first_name": first_name,
                    "last_name": last_name,
                    "date_of_birth": date_of_birth,
                    "ssn_last_four": ssn_last_four,
                    "address": address,
                }
            }

            response = await self._make_api_request(
                f"{self.base_url}/identity/verify", data=verification_request
            )

            is_verified = response.get("verified", False)
            verification_id = response.get("verification_id")

            return is_verified, verification_id

        except Exception as e:
            logger.error(f"Identity verification failed: {e}")
            return False, None

    async def get_credit_monitoring_alerts(
        self, customer_id: str, days: int = 30
    ) -> List[Dict[str, Any]]:
        """
        Get credit monitoring alerts for a customer.

        Args:
            customer_id: Customer ID
            days: Number of days to look back

        Returns:
            List of credit monitoring alerts
        """
        try:
            if self.config["mock_mode"]:
                # Mock alerts for development
                await asyncio.sleep(0.1)

                # Generate some mock alerts
                alerts = []
                alert_types = [
                    "new_inquiry",
                    "address_change",
                    "new_account",
                    "credit_limit_change",
                ]

                for i in range(3):
                    alert_date = datetime.now(timezone.utc) - timedelta(days=i * 7)
                    alerts.append(
                        {
                            "alert_id": f"ALERT-{hashlib.md5(f'{customer_id}{alert_date}'.encode()).hexdigest()[:8]}",
                            "type": alert_types[i % len(alert_types)],
                            "description": f"Mock alert {i+1}",
                            "date": alert_date.isoformat(),
                            "severity": (
                                "low" if i == 0 else "medium" if i == 1 else "high"
                            ),
                            "action_required": i == 2,
                        }
                    )

                return alerts

            # Real API call
            response = await self._make_api_request(
                f"{self.base_url}/monitoring/alerts",
                method="GET",
                data={"customer_id": customer_id, "days": days},
            )

            return response.get("alerts", [])

        except Exception as e:
            logger.error(f"Failed to get credit monitoring alerts: {e}")
            return []

    async def calculate_risk_score(
        self,
        customer_data: Dict[str, Any],
        order_amount: Decimal,
        order_history: Optional[List[Dict[str, Any]]] = None,
    ) -> Dict[str, Any]:
        """
        Calculate custom risk score based on multiple factors.

        Args:
            customer_data: Customer information
            order_amount: Current order amount
            order_history: Previous order history

        Returns:
            Risk assessment with score and recommendations
        """
        try:
            # Collect data for risk assessment
            risk_factors = []
            total_score = 100  # Start with perfect score

            # Factor 1: Order amount relative to history
            if order_history:
                avg_order_amount = sum(
                    Decimal(str(order["amount"])) for order in order_history
                ) / len(order_history)

                if order_amount > avg_order_amount * 2:
                    risk_factors.append(
                        "Order amount significantly higher than average"
                    )
                    total_score -= 20

            # Factor 2: Customer tenure
            if "customer_since" in customer_data:
                customer_since = datetime.fromisoformat(
                    customer_data["customer_since"].replace("Z", "+00:00")
                )
                tenure_days = (datetime.now(timezone.utc) - customer_since).days

                if tenure_days < 30:
                    risk_factors.append("New customer (less than 30 days)")
                    total_score -= 15
                elif tenure_days > 365:
                    risk_factors.append("Long-term customer")
                    total_score += 10

            # Factor 3: Payment history
            if "payment_history" in customer_data:
                late_payments = sum(
                    1
                    for payment in customer_data["payment_history"]
                    if payment.get("status") == "late"
                )

                if late_payments > 0:
                    risk_factors.append(f"{late_payments} late payment(s)")
                    total_score -= late_payments * 10

            # Factor 4: Industry risk
            industry_risk = {
                "technology": 5,
                "healthcare": 10,
                "education": 15,
                "construction": 25,
                "hospitality": 30,
            }

            customer_industry = customer_data.get("industry", "other")
            industry_adjustment = industry_risk.get(customer_industry, 20)
            total_score -= industry_adjustment
            risk_factors.append(f"Industry risk: {customer_industry}")

            # Determine risk level
            if total_score >= 80:
                risk_level = "low"
                recommendation = "approve"
            elif total_score >= 60:
                risk_level = "medium"
                recommendation = "approve_with_review"
            elif total_score >= 40:
                risk_level = "high"
                recommendation = "require_deposit"
            else:
                risk_level = "very_high"
                recommendation = "decline"

            return {
                "risk_score": total_score,
                "risk_level": risk_level,
                "recommendation": recommendation,
                "risk_factors": risk_factors,
                "calculated_at": datetime.now(timezone.utc).isoformat(),
            }

        except Exception as e:
            logger.error(f"Failed to calculate risk score: {e}")
            return {
                "risk_score": 50,
                "risk_level": "medium",
                "recommendation": "review",
                "risk_factors": ["Risk calculation failed"],
                "calculated_at": datetime.now(timezone.utc).isoformat(),
            }

    def clear_cache(self):
        """Clear the credit check cache."""
        self.cache.clear()
        logger.info("Credit check cache cleared")

    async def get_service_status(self) -> Dict[str, Any]:
        """Get credit check service status."""
        try:
            if self.config["mock_mode"]:
                return {
                    "status": "operational",
                    "mode": "mock",
                    "timestamp": datetime.now(timezone.utc).isoformat(),
                }

            # Try to make a simple API call
            await self._make_api_request(f"{self.base_url}/health", method="GET")

            return {
                "status": "operational",
                "mode": "live",
                "timestamp": datetime.now(timezone.utc).isoformat(),
            }

        except Exception as e:
            return {
                "status": "degraded",
                "mode": "live",
                "error": str(e),
                "timestamp": datetime.now(timezone.utc).isoformat(),
            }


# Factory function for dependency injection
def get_credit_check_service() -> CreditCheckService:
    """Get credit check service instance for dependency injection."""
    return CreditCheckService()
