# src/agents/tools/calculator_tools.py
import decimal
import math
import statistics
from datetime import datetime, timedelta
from decimal import ROUND_HALF_UP, Decimal
from enum import Enum
from typing import Any, Dict, List, Optional, Union

from src.config.logging import get_logger
from src.core.exceptions import CalculationError, ValidationError

logger = get_logger(__name__)


class Currency(str, Enum):
    USD = "USD"
    EUR = "EUR"
    GBP = "GBP"
    JPY = "JPY"
    CAD = "CAD"
    AUD = "AUD"


class Unit(str, Enum):
    KILOGRAM = "kg"
    GRAM = "g"
    POUND = "lb"
    OUNCE = "oz"
    METER = "m"
    CENTIMETER = "cm"
    INCH = "in"
    FOOT = "ft"


class CalculatorTools:
    """Comprehensive calculation tools for business and mathematical operations"""

    def __init__(self, precision: int = 2):
        self.precision = precision
        decimal.getcontext().rounding = ROUND_HALF_UP

        # Exchange rates (in production, fetch from API)
        self.exchange_rates = {
            "USD": 1.0,
            "EUR": 0.92,
            "GBP": 0.79,
            "JPY": 150.0,
            "CAD": 1.35,
            "AUD": 1.55,
        }

        # Unit conversion factors
        self.conversion_factors = {
            # Weight conversions (to kg)
            "kg": 1.0,
            "g": 0.001,
            "lb": 0.453592,
            "oz": 0.0283495,
            # Length conversions (to meters)
            "m": 1.0,
            "cm": 0.01,
            "mm": 0.001,
            "in": 0.0254,
            "ft": 0.3048,
            "yd": 0.9144,
        }

    def _to_decimal(self, value: Union[int, float, str, Decimal]) -> Decimal:
        """Convert value to Decimal with proper precision"""
        if isinstance(value, Decimal):
            return value
        return Decimal(str(value))

    def _round_decimal(self, value: Decimal, precision: int = None) -> Decimal:
        """Round Decimal to specified precision"""
        if precision is None:
            precision = self.precision
        return value.quantize(Decimal(f"1.{'0' * precision}"))

    async def calculate_price(
        self,
        unit_price: float,
        quantity: int,
        discount_percentage: float = 0,
        tax_percentage: float = 0,
    ) -> Dict[str, Any]:
        """Calculate total price with discount and tax"""
        try:
            unit_price_dec = self._to_decimal(unit_price)
            quantity_dec = self._to_decimal(quantity)
            discount_dec = self._to_decimal(discount_percentage)
            tax_dec = self._to_decimal(tax_percentage)

            # Calculate subtotal
            subtotal = unit_price_dec * quantity_dec

            # Apply discount
            discount_amount = subtotal * (discount_dec / Decimal("100"))
            discounted_subtotal = subtotal - discount_amount

            # Apply tax
            tax_amount = discounted_subtotal * (tax_dec / Decimal("100"))
            total = discounted_subtotal + tax_amount

            return {
                "unit_price": float(self._round_decimal(unit_price_dec)),
                "quantity": int(quantity),
                "subtotal": float(self._round_decimal(subtotal)),
                "discount_percentage": float(discount_dec),
                "discount_amount": float(self._round_decimal(discount_amount)),
                "discounted_subtotal": float(self._round_decimal(discounted_subtotal)),
                "tax_percentage": float(tax_dec),
                "tax_amount": float(self._round_decimal(tax_amount)),
                "total": float(self._round_decimal(total)),
            }

        except Exception as e:
            logger.error(f"Price calculation failed: {e}")
            raise CalculationError(f"Price calculation error: {str(e)}")

    async def calculate_volume_discount(
        self,
        quantities: List[int],
        unit_prices: List[float],
        discount_tiers: Dict[int, float],
    ) -> Dict[str, Any]:
        """Calculate volume-based discount"""
        try:
            if len(quantities) != len(unit_prices):
                raise ValidationError(
                    "Quantities and unit_prices must have same length"
                )

            # Calculate base totals
            items = []
            total_quantity = 0
            base_total = Decimal("0")

            for qty, price in zip(quantities, unit_prices):
                qty_dec = self._to_decimal(qty)
                price_dec = self._to_decimal(price)
                item_total = qty_dec * price_dec

                items.append(
                    {
                        "quantity": int(qty),
                        "unit_price": float(price_dec),
                        "item_total": float(self._round_decimal(item_total)),
                    }
                )

                total_quantity += qty
                base_total += item_total

            # Find applicable discount tier
            applicable_discount = Decimal("0")
            applicable_tier = 0

            sorted_tiers = sorted(
                discount_tiers.items(), key=lambda x: x[0], reverse=True
            )

            for tier_quantity, discount_percentage in sorted_tiers:
                if total_quantity >= tier_quantity:
                    applicable_discount = self._to_decimal(discount_percentage)
                    applicable_tier = tier_quantity
                    break

            # Calculate discount
            discount_amount = base_total * (applicable_discount / Decimal("100"))
            final_total = base_total - discount_amount

            return {
                "total_quantity": total_quantity,
                "base_total": float(self._round_decimal(base_total)),
                "applicable_tier": applicable_tier,
                "discount_percentage": float(applicable_discount),
                "discount_amount": float(self._round_decimal(discount_amount)),
                "final_total": float(self._round_decimal(final_total)),
                "items": items,
            }

        except Exception as e:
            logger.error(f"Volume discount calculation failed: {e}")
            raise CalculationError(f"Volume discount error: {str(e)}")

    async def convert_currency(
        self, amount: float, from_currency: Currency, to_currency: Currency
    ) -> Dict[str, Any]:
        """Convert amount between currencies"""
        try:
            if (
                from_currency not in self.exchange_rates
                or to_currency not in self.exchange_rates
            ):
                raise ValidationError(
                    f"Unsupported currency: {from_currency} or {to_currency}"
                )

            amount_dec = self._to_decimal(amount)
            from_rate = self._to_decimal(self.exchange_rates[from_currency])
            to_rate = self._to_decimal(self.exchange_rates[to_currency])

            # Convert to USD first, then to target currency
            amount_usd = amount_dec / from_rate
            converted_amount = amount_usd * to_rate

            return {
                "original_amount": float(amount_dec),
                "from_currency": from_currency.value,
                "to_currency": to_currency.value,
                "converted_amount": float(self._round_decimal(converted_amount)),
                "exchange_rate": float(self._round_decimal(to_rate / from_rate, 4)),
                "timestamp": datetime.now().isoformat(),
            }

        except Exception as e:
            logger.error(f"Currency conversion failed: {e}")
            raise CalculationError(f"Currency conversion error: {str(e)}")

    async def convert_units(
        self, value: float, from_unit: str, to_unit: str, unit_type: str = "weight"
    ) -> Dict[str, Any]:
        """Convert between different units"""
        try:
            if (
                from_unit not in self.conversion_factors
                or to_unit not in self.conversion_factors
            ):
                raise ValidationError(f"Unsupported unit: {from_unit} or {to_unit}")

            value_dec = self._to_decimal(value)
            from_factor = self._to_decimal(self.conversion_factors[from_unit])
            to_factor = self._to_decimal(self.conversion_factors[to_unit])

            # Convert to base unit first, then to target unit
            base_value = value_dec * from_factor
            converted_value = base_value / to_factor

            return {
                "original_value": float(value_dec),
                "from_unit": from_unit,
                "to_unit": to_unit,
                "converted_value": float(self._round_decimal(converted_value)),
                "conversion_factor": float(
                    self._round_decimal(to_factor / from_factor, 6)
                ),
            }

        except Exception as e:
            logger.error(f"Unit conversion failed: {e}")
            raise CalculationError(f"Unit conversion error: {str(e)}")

    async def calculate_shipping_cost(
        self,
        weight: float,
        dimensions: Dict[str, float],
        distance: float,
        service_type: str = "standard",
    ) -> Dict[str, Any]:
        """Calculate shipping cost based on weight, dimensions, and distance"""
        try:
            weight_dec = self._to_decimal(weight)
            distance_dec = self._to_decimal(distance)

            # Base cost calculation
            base_cost = Decimal("5.00")  # Base shipping fee

            # Weight-based cost
            weight_cost = weight_dec * Decimal("0.50")

            # Dimensional weight calculation (if provided)
            dimensional_weight = Decimal("0")
            if dimensions:
                length = self._to_decimal(dimensions.get("length", 0))
                width = self._to_decimal(dimensions.get("width", 0))
                height = self._to_decimal(dimensions.get("height", 0))

                if length > 0 and width > 0 and height > 0:
                    dimensional_weight = (length * width * height) / Decimal("139")

            # Use the greater of actual or dimensional weight
            chargeable_weight = max(weight_dec, dimensional_weight)
            weight_cost = chargeable_weight * Decimal("0.50")

            # Distance-based cost
            distance_cost = distance_dec * Decimal("0.10")

            # Service type multiplier
            service_multipliers = {
                "standard": Decimal("1.0"),
                "expedited": Decimal("1.5"),
                "overnight": Decimal("2.5"),
                "international": Decimal("3.0"),
            }

            multiplier = service_multipliers.get(service_type.lower(), Decimal("1.0"))

            # Calculate total
            total_cost = (base_cost + weight_cost + distance_cost) * multiplier

            return {
                "weight_kg": float(weight_dec),
                "dimensional_weight_kg": float(dimensional_weight),
                "chargeable_weight_kg": float(chargeable_weight),
                "distance_km": float(distance_dec),
                "service_type": service_type,
                "base_cost": float(base_cost),
                "weight_cost": float(self._round_decimal(weight_cost)),
                "distance_cost": float(self._round_decimal(distance_cost)),
                "service_multiplier": float(multiplier),
                "total_cost": float(self._round_decimal(total_cost)),
                "breakdown": {
                    "base": float(base_cost),
                    "weight": float(self._round_decimal(weight_cost)),
                    "distance": float(self._round_decimal(distance_cost)),
                    "multiplier": float(multiplier),
                },
            }

        except Exception as e:
            logger.error(f"Shipping cost calculation failed: {e}")
            raise CalculationError(f"Shipping cost error: {str(e)}")

    async def calculate_inventory_value(
        self, inventory_items: List[Dict[str, Any]]
    ) -> Dict[str, Any]:
        """Calculate total value of inventory"""
        try:
            total_value = Decimal("0")
            total_quantity = 0
            items_value = []

            for item in inventory_items:
                quantity = self._to_decimal(item.get("quantity", 0))
                unit_cost = self._to_decimal(item.get("unit_cost", 0))

                item_value = quantity * unit_cost
                total_value += item_value
                total_quantity += quantity

                items_value.append(
                    {
                        "product_id": item.get("product_id", "unknown"),
                        "quantity": float(quantity),
                        "unit_cost": float(unit_cost),
                        "total_value": float(self._round_decimal(item_value)),
                    }
                )

            # Calculate average unit cost
            avg_unit_cost = (
                total_value / total_quantity if total_quantity > 0 else Decimal("0")
            )

            return {
                "total_quantity": float(total_quantity),
                "total_value": float(self._round_decimal(total_value)),
                "average_unit_cost": float(self._round_decimal(avg_unit_cost)),
                "item_count": len(inventory_items),
                "items": items_value,
            }

        except Exception as e:
            logger.error(f"Inventory value calculation failed: {e}")
            raise CalculationError(f"Inventory value error: {str(e)}")

    async def calculate_profit_margin(
        self,
        revenue: float,
        cost: float,
        include_tax: bool = False,
        tax_rate: float = 0,
    ) -> Dict[str, Any]:
        """Calculate profit margin and related metrics"""
        try:
            revenue_dec = self._to_decimal(revenue)
            cost_dec = self._to_decimal(cost)
            tax_rate_dec = self._to_decimal(tax_rate)

            if revenue_dec <= 0:
                raise ValidationError("Revenue must be greater than 0")

            # Calculate tax if included
            if include_tax:
                tax_amount = revenue_dec * (tax_rate_dec / Decimal("100"))
                revenue_after_tax = revenue_dec - tax_amount
            else:
                tax_amount = Decimal("0")
                revenue_after_tax = revenue_dec

            # Calculate profit
            profit = revenue_after_tax - cost_dec

            # Calculate margins
            gross_margin = (
                (profit / revenue_after_tax) * Decimal("100")
                if revenue_after_tax > 0
                else Decimal("0")
            )
            markup = (
                (profit / cost_dec) * Decimal("100") if cost_dec > 0 else Decimal("0")
            )

            # Calculate break-even point
            contribution_margin = revenue_after_tax - cost_dec
            break_even_units = (
                cost_dec / contribution_margin
                if contribution_margin > 0
                else Decimal("0")
            )

            return {
                "revenue": float(revenue_dec),
                "cost": float(cost_dec),
                "tax_included": include_tax,
                "tax_rate": float(tax_rate_dec),
                "tax_amount": float(self._round_decimal(tax_amount)),
                "revenue_after_tax": float(self._round_decimal(revenue_after_tax)),
                "profit": float(self._round_decimal(profit)),
                "gross_margin_percentage": float(self._round_decimal(gross_margin)),
                "markup_percentage": float(self._round_decimal(markup)),
                "contribution_margin": float(self._round_decimal(contribution_margin)),
                "break_even_units": float(self._round_decimal(break_even_units)),
            }

        except Exception as e:
            logger.error(f"Profit margin calculation failed: {e}")
            raise CalculationError(f"Profit margin error: {str(e)}")

    async def calculate_compound_interest(
        self,
        principal: float,
        rate: float,
        time_years: float,
        compounds_per_year: int = 1,
    ) -> Dict[str, Any]:
        """Calculate compound interest"""
        try:
            principal_dec = self._to_decimal(principal)
            rate_dec = self._to_decimal(rate)
            time_dec = self._to_decimal(time_years)
            n_dec = self._to_decimal(compounds_per_year)

            if rate_dec <= 0 or time_dec <= 0 or n_dec <= 0:
                raise ValidationError(
                    "Rate, time, and compounds per year must be greater than 0"
                )

            # Compound interest formula: A = P(1 + r/n)^(nt)
            base = Decimal("1") + (rate_dec / Decimal("100") / n_dec)
            exponent = n_dec * time_dec

            # Since Decimal doesn't support exponentiation with Decimal exponent,
            # we use float for the exponent calculation
            base_float = float(base)
            exponent_float = float(exponent)
            amount_float = principal * (base_float**exponent_float)

            amount_dec = self._to_decimal(amount_float)
            interest = amount_dec - principal_dec

            return {
                "principal": float(principal_dec),
                "annual_rate_percentage": float(rate_dec),
                "time_years": float(time_dec),
                "compounds_per_year": int(compounds_per_year),
                "final_amount": float(self._round_decimal(amount_dec)),
                "total_interest": float(self._round_decimal(interest)),
                "effective_annual_rate": float(
                    self._round_decimal(
                        (
                            (Decimal("1") + rate_dec / Decimal("100") / n_dec) ** n_dec
                            - Decimal("1")
                        )
                        * Decimal("100")
                    )
                ),
                "interest_breakdown": {
                    "yearly": [
                        {
                            "year": year + 1,
                            "amount": float(
                                self._round_decimal(
                                    principal_dec
                                    * (
                                        (
                                            Decimal("1")
                                            + rate_dec / Decimal("100") / n_dec
                                        )
                                        ** (n_dec * Decimal(year + 1))
                                    )
                                )
                            ),
                        }
                        for year in range(min(5, int(time_years)))
                    ]
                },
            }

        except Exception as e:
            logger.error(f"Compound interest calculation failed: {e}")
            raise CalculationError(f"Compound interest error: {str(e)}")

    async def statistical_analysis(self, data: List[float]) -> Dict[str, Any]:
        """Perform statistical analysis on data"""
        try:
            if not data:
                raise ValidationError("Data list cannot be empty")

            data_dec = [self._to_decimal(x) for x in data]
            n = len(data_dec)

            # Basic statistics
            mean = sum(data_dec) / Decimal(str(n))

            # Median
            sorted_data = sorted(data_dec)
            if n % 2 == 0:
                median = (sorted_data[n // 2 - 1] + sorted_data[n // 2]) / Decimal("2")
            else:
                median = sorted_data[n // 2]

            # Mode
            from collections import Counter

            value_counts = Counter([float(x) for x in data_dec])
            mode_values = [
                k for k, v in value_counts.items() if v == max(value_counts.values())
            ]
            mode = mode_values[0] if mode_values else None

            # Variance and standard deviation
            variance = sum((x - mean) ** Decimal("2") for x in data_dec) / Decimal(
                str(n)
            )
            std_dev = variance.sqrt()

            # Range
            data_range = max(data_dec) - min(data_dec)

            # Percentiles
            percentiles = {}
            for p in [25, 50, 75, 90, 95]:
                idx = (p / 100) * (n - 1)
                if idx.is_integer():
                    percentile = sorted_data[int(idx)]
                else:
                    lower = sorted_data[math.floor(idx)]
                    upper = sorted_data[math.ceil(idx)]
                    weight = idx - math.floor(idx)
                    percentile = lower + (upper - lower) * Decimal(str(weight))
                percentiles[f"p{p}"] = float(self._round_decimal(percentile))

            return {
                "count": n,
                "sum": float(self._round_decimal(sum(data_dec))),
                "mean": float(self._round_decimal(mean)),
                "median": float(self._round_decimal(median)),
                "mode": mode,
                "variance": float(self._round_decimal(variance)),
                "standard_deviation": float(self._round_decimal(std_dev)),
                "range": float(self._round_decimal(data_range)),
                "minimum": float(min(data_dec)),
                "maximum": float(max(data_dec)),
                "percentiles": percentiles,
            }

        except Exception as e:
            logger.error(f"Statistical analysis failed: {e}")
            raise CalculationError(f"Statistical analysis error: {str(e)}")

    async def linear_regression(
        self, x_data: List[float], y_data: List[float]
    ) -> Dict[str, Any]:
        """Perform linear regression analysis"""
        try:
            if len(x_data) != len(y_data):
                raise ValidationError("x_data and y_data must have same length")

            if len(x_data) < 2:
                raise ValidationError("At least 2 data points required for regression")

            n = len(x_data)
            x_dec = [self._to_decimal(x) for x in x_data]
            y_dec = [self._to_decimal(y) for y in y_data]

            # Calculate sums
            sum_x = sum(x_dec)
            sum_y = sum(y_dec)
            sum_xy = sum(x * y for x, y in zip(x_dec, y_dec))
            sum_x2 = sum(x * x for x in x_dec)
            sum_y2 = sum(y * y for y in y_dec)

            # Calculate slope (m) and intercept (b)
            n_dec = Decimal(str(n))
            m_numerator = (n_dec * sum_xy) - (sum_x * sum_y)
            m_denominator = (n_dec * sum_x2) - (sum_x * sum_x)

            if m_denominator == Decimal("0"):
                raise CalculationError("Cannot compute regression: denominator is zero")

            m = m_numerator / m_denominator
            b = (sum_y - (m * sum_x)) / n_dec

            # Calculate R-squared
            y_mean = sum_y / n_dec
            ss_total = sum((y - y_mean) ** Decimal("2") for y in y_dec)
            ss_residual = sum(
                (y - (m * x + b)) ** Decimal("2") for x, y in zip(x_dec, y_dec)
            )
            r_squared = (
                Decimal("1") - (ss_residual / ss_total)
                if ss_total != Decimal("0")
                else Decimal("0")
            )

            # Calculate predictions for original x values
            predictions = [float(m * x + b) for x in x_dec]

            return {
                "slope": float(self._round_decimal(m, 4)),
                "intercept": float(self._round_decimal(b, 4)),
                "r_squared": float(self._round_decimal(r_squared, 4)),
                "equation": f"y = {float(self._round_decimal(m, 4))}x + {float(self._round_decimal(b, 4))}",
                "predictions": predictions,
                "data_points": n,
                "summaries": {
                    "sum_x": float(sum_x),
                    "sum_y": float(sum_y),
                    "sum_xy": float(sum_xy),
                    "sum_x2": float(sum_x2),
                    "sum_y2": float(sum_y2),
                },
            }

        except Exception as e:
            logger.error(f"Linear regression failed: {e}")
            raise CalculationError(f"Linear regression error: {str(e)}")

    async def health_check(self) -> Dict[str, Any]:
        """Perform health check on calculator tools"""
        try:
            # Test basic calculations
            price_test = await self.calculate_price(100, 2, 10, 8)
            currency_test = await self.convert_currency(100, Currency.USD, Currency.EUR)
            unit_test = await self.convert_units(10, "kg", "lb")

            tests_passed = all(
                [
                    abs(price_test["total"] - 194.4) < 0.01,
                    currency_test["converted_amount"] > 0,
                    unit_test["converted_value"] > 0,
                ]
            )

            return {
                "status": "healthy" if tests_passed else "unhealthy",
                "tests_passed": tests_passed,
                "precision": self.precision,
                "supported_currencies": list(self.exchange_rates.keys()),
                "supported_units": list(self.conversion_factors.keys()),
                "timestamp": datetime.now().isoformat(),
            }

        except Exception as e:
            return {
                "status": "unhealthy",
                "error": str(e),
                "timestamp": datetime.now().isoformat(),
            }
