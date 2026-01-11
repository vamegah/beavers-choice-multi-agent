# src/utils/helpers/datetime_helpers.py
"""
DateTime utilities for Beaver's Choice Paper Company
"""
import calendar
from datetime import date, datetime, time, timedelta
from typing import Any, Dict, List, Optional, Tuple

import pytz
from dateutil import parser

from src.config.logging import get_logger

logger = get_logger(__name__)


class DateTimeHelper:
    """DateTime manipulation and formatting utilities"""

    # Business timezone (Eastern Time for Beaver's Choice headquarters)
    BUSINESS_TZ = pytz.timezone("America/New_York")

    @staticmethod
    def now() -> datetime:
        """Get current datetime in business timezone"""
        return datetime.now(DateTimeHelper.BUSINESS_TZ)

    @staticmethod
    def utc_now() -> datetime:
        """Get current UTC datetime"""
        return datetime.utcnow().replace(tzinfo=pytz.UTC)

    @staticmethod
    def today() -> date:
        """Get current date in business timezone"""
        return DateTimeHelper.now().date()

    @staticmethod
    def get_current_time() -> time:
        """Get current time in business timezone"""
        return DateTimeHelper.now().time()

    @staticmethod
    def parse_datetime(datetime_str: str, timezone: Optional[str] = None) -> datetime:
        """Parse datetime string with flexible format"""
        try:
            dt = parser.parse(datetime_str)

            # If no timezone info, assume business timezone
            if dt.tzinfo is None:
                if timezone:
                    tz = pytz.timezone(timezone)
                    dt = tz.localize(dt)
                else:
                    dt = DateTimeHelper.BUSINESS_TZ.localize(dt)

            return dt
        except Exception as e:
            logger.error(f"Failed to parse datetime string '{datetime_str}': {e}")
            raise ValueError(f"Invalid datetime format: {datetime_str}")

    @staticmethod
    def format_datetime(
        dt: datetime,
        format_str: str = "%Y-%m-%d %H:%M:%S",
        timezone: Optional[str] = None,
    ) -> str:
        """Format datetime to string"""
        if dt.tzinfo is None:
            # Assume UTC if no timezone
            dt = pytz.UTC.localize(dt)

        if timezone:
            target_tz = pytz.timezone(timezone)
            dt = dt.astimezone(target_tz)

        return dt.strftime(format_str)

    @staticmethod
    def human_readable_delta(dt1: datetime, dt2: datetime) -> str:
        """Get human-readable time difference between two datetimes"""
        delta = abs(dt1 - dt2)

        if delta.days > 365:
            years = delta.days // 365
            return f"{years} year{'s' if years > 1 else ''}"
        elif delta.days > 30:
            months = delta.days // 30
            return f"{months} month{'s' if months > 1 else ''}"
        elif delta.days > 0:
            return f"{delta.days} day{'s' if delta.days > 1 else ''}"
        elif delta.seconds > 3600:
            hours = delta.seconds // 3600
            return f"{hours} hour{'s' if hours > 1 else ''}"
        elif delta.seconds > 60:
            minutes = delta.seconds // 60
            return f"{minutes} minute{'s' if minutes > 1 else ''}"
        else:
            return f"{delta.seconds} second{'s' if delta.seconds > 1 else ''}"

    @staticmethod
    def is_business_day(check_date: date) -> bool:
        """Check if a date is a business day (Monday-Friday, not holiday)"""
        # Check if weekend
        if check_date.weekday() >= 5:  # 5 = Saturday, 6 = Sunday
            return False

        # Check if holiday (simplified list)
        holidays = DateTimeHelper._get_holidays(check_date.year)
        return check_date not in holidays

    @staticmethod
    def _get_holidays(year: int) -> List[date]:
        """Get US holidays for a given year"""
        holidays = []

        # New Year's Day
        holidays.append(date(year, 1, 1))

        # Martin Luther King Jr. Day (3rd Monday in January)
        mlk_day = DateTimeHelper._get_nth_weekday(year, 1, 0, 3)  # Monday = 0
        holidays.append(mlk_day)

        # Memorial Day (last Monday in May)
        memorial_day = DateTimeHelper._get_last_weekday(year, 5, 0)  # Monday = 0
        holidays.append(memorial_day)

        # Independence Day
        holidays.append(date(year, 7, 4))

        # Labor Day (1st Monday in September)
        labor_day = DateTimeHelper._get_nth_weekday(year, 9, 0, 1)
        holidays.append(labor_day)

        # Thanksgiving (4th Thursday in November)
        thanksgiving = DateTimeHelper._get_nth_weekday(year, 11, 3, 4)  # Thursday = 3
        holidays.append(thanksgiving)

        # Christmas Day
        holidays.append(date(year, 12, 25))

        return holidays

    @staticmethod
    def _get_nth_weekday(year: int, month: int, weekday: int, n: int) -> date:
        """Get nth weekday of a given month"""
        # weekday: 0 = Monday, 1 = Tuesday, ..., 6 = Sunday
        cal = calendar.Calendar()

        month_days = cal.monthdatescalendar(year, month)
        weekdays = [
            day
            for week in month_days
            for day in week
            if day.month == month and day.weekday() == weekday
        ]

        return weekdays[n - 1]

    @staticmethod
    def _get_last_weekday(year: int, month: int, weekday: int) -> date:
        """Get last weekday of a given month"""
        cal = calendar.Calendar()

        month_days = cal.monthdatescalendar(year, month)
        weekdays = [
            day
            for week in month_days
            for day in week
            if day.month == month and day.weekday() == weekday
        ]

        return weekdays[-1]

    @staticmethod
    def add_business_days(start_date: date, days: int) -> date:
        """Add business days to a date"""
        current_date = start_date
        added_days = 0

        while added_days < days:
            current_date += timedelta(days=1)
            if DateTimeHelper.is_business_day(current_date):
                added_days += 1

        return current_date

    @staticmethod
    def business_days_between(start_date: date, end_date: date) -> int:
        """Count business days between two dates"""
        if start_date > end_date:
            start_date, end_date = end_date, start_date

        business_days = 0
        current_date = start_date

        while current_date <= end_date:
            if DateTimeHelper.is_business_day(current_date):
                business_days += 1
            current_date += timedelta(days=1)

        return business_days

    @staticmethod
    def next_business_day(check_date: date) -> date:
        """Get the next business day"""
        next_date = check_date + timedelta(days=1)
        while not DateTimeHelper.is_business_day(next_date):
            next_date += timedelta(days=1)
        return next_date

    @staticmethod
    def previous_business_day(check_date: date) -> date:
        """Get the previous business day"""
        prev_date = check_date - timedelta(days=1)
        while not DateTimeHelper.is_business_day(prev_date):
            prev_date -= timedelta(days=1)
        return prev_date


class DateRange:
    """Represents a date range with business logic"""

    def __init__(self, start_date: date, end_date: date):
        if start_date > end_date:
            raise ValueError("start_date must be before or equal to end_date")

        self.start_date = start_date
        self.end_date = end_date


class TimePeriod:
    """Represents common time periods for reporting"""

    DAY = "day"
    WEEK = "week"
    MONTH = "month"
    QUARTER = "quarter"
    YEAR = "year"

    @staticmethod
    def get_date_range(period: str, reference_date: Optional[date] = None) -> DateRange:
        """Get date range for a time period"""
        if reference_date is None:
            reference_date = DateTimeHelper.today()

        if period == TimePeriod.DAY:
            return DateRange(reference_date, reference_date)
        elif period == TimePeriod.WEEK:
            # Week starts on Monday
            start = reference_date - timedelta(days=reference_date.weekday())
            end = start + timedelta(days=6)
            return DateRange(start, end)
        elif period == TimePeriod.MONTH:
            start = reference_date.replace(day=1)
            next_month = start + timedelta(days=32)
            end = next_month.replace(day=1) - timedelta(days=1)
            return DateRange(start, end)
        elif period == TimePeriod.QUARTER:
            quarter = (reference_date.month - 1) // 3 + 1
            start_month = (quarter - 1) * 3 + 1
            start = reference_date.replace(month=start_month, day=1)
            end_month = start_month + 2
            next_month = start.replace(month=end_month) + timedelta(days=32)
            end = next_month.replace(day=1) - timedelta(days=1)
            return DateRange(start, end)
        elif period == TimePeriod.YEAR:
            start = reference_date.replace(month=1, day=1)
            end = reference_date.replace(month=12, day=31)
            return DateRange(start, end)
        else:
            raise ValueError(f"Unknown time period: {period}")


class DateRangeExtended(DateRange):
    """Extended DateRange with additional business methods"""

    @property
    def days(self) -> int:
        """Total days in range (inclusive)"""
        return (self.end_date - self.start_date).days + 1

    @property
    def business_days(self) -> int:
        """Business days in range"""
        return DateTimeHelper.business_days_between(self.start_date, self.end_date)

    def contains(self, check_date: date) -> bool:
        """Check if date is within range"""
        return self.start_date <= check_date <= self.end_date

    def overlaps(self, other: "DateRange") -> bool:
        """Check if ranges overlap"""
        return self.start_date <= other.end_date and self.end_date >= other.start_date

    def intersection(self, other: "DateRange") -> Optional["DateRange"]:
        """Get intersection of two ranges"""
        if not self.overlaps(other):
            return None

        start = max(self.start_date, other.start_date)
        end = min(self.end_date, other.end_date)

        return DateRange(start, end)

    def union(self, other: "DateRange") -> "DateRange":
        """Get union of two ranges"""
        start = min(self.start_date, other.start_date)
        end = max(self.end_date, other.end_date)

        return DateRange(start, end)

    def split_by_month(self) -> List["DateRange"]:
        """Split range by month"""
        ranges = []
        current_start = self.start_date

        while current_start <= self.end_date:
            # Last day of current month
            if current_start.month == 12:
                month_end = date(current_start.year, 12, 31)
            else:
                month_end = date(
                    current_start.year, current_start.month + 1, 1
                ) - timedelta(days=1)

            # Adjust if beyond end_date
            month_end = min(month_end, self.end_date)

            ranges.append(DateRange(current_start, month_end))

            # Move to next month
            current_start = month_end + timedelta(days=1)

        return ranges


class BusinessDayCalculator:
    """Calculator for business day operations"""

    def __init__(self, holidays: Optional[List[date]] = None):
        self.holidays = holidays or []

    def add_business_days_with_holidays(
        self, start_date: date, days: int, include_start: bool = True
    ) -> date:
        """Add business days considering custom holidays"""
        current_date = start_date
        added_days = 0

        if not include_start:
            current_date += timedelta(days=1)

        while added_days < days:
            if self.is_business_day_with_holidays(current_date):
                added_days += 1

            if added_days < days:
                current_date += timedelta(days=1)

        return current_date

    def is_business_day_with_holidays(self, check_date: date) -> bool:
        """Check if date is business day considering custom holidays"""
        # Check weekend
        if check_date.weekday() >= 5:
            return False

        # Check holiday
        if check_date in self.holidays:
            return False

        return True

    def business_days_between_with_holidays(
        self, start_date: date, end_date: date
    ) -> int:
        """Count business days between dates considering custom holidays"""
        if start_date > end_date:
            start_date, end_date = end_date, start_date

        business_days = 0
        current_date = start_date

        while current_date <= end_date:
            if self.is_business_day_with_holidays(current_date):
                business_days += 1
            current_date += timedelta(days=1)

        return business_days

    def generate_business_calendar(
        self, start_date: date, end_date: date
    ) -> Dict[date, Dict[str, Any]]:
        """Generate business calendar for date range"""
        calendar_data = {}
        current_date = start_date

        while current_date <= end_date:
            is_business = self.is_business_day_with_holidays(current_date)
            day_type = "business" if is_business else "non_business"

            if not is_business:
                if current_date.weekday() >= 5:
                    reason = "weekend"
                elif current_date in self.holidays:
                    reason = "holiday"
                else:
                    reason = "other"
            else:
                reason = ""

            calendar_data[current_date] = {
                "is_business_day": is_business,
                "day_type": day_type,
                "reason": reason,
                "weekday": current_date.strftime("%A"),
                "date_str": current_date.isoformat(),
            }

            current_date += timedelta(days=1)

        return calendar_data
