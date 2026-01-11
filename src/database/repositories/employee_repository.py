# src/database/repositories/employee_repository.py
"""
Employee repository for database operations.
"""
from datetime import date, datetime, timedelta, timezone
from typing import Any, Dict, List, Optional, Tuple

from sqlalchemy import and_, asc, case, delete, desc, func, or_, select, update
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import joinedload, selectinload

from src.config.logging import get_logger
from src.core.exceptions import DatabaseError, NotFoundError, ValidationError
from src.database.core.models import (
    AgentAssignment,
    AgentInteraction,
    Department,
    Employee,
    EmployeeRole,
)
from src.database.crud.base_crud import BaseRepository

logger = get_logger(__name__)


class EmployeeRepository(BaseRepository):
    """
    Repository for Employee model with business-specific queries.
    """

    def __init__(self, db_session: AsyncSession):
        super().__init__(db_session)

    async def get_by_employee_id(self, employee_id: str) -> Optional[Employee]:
        """Get employee by employee_id field"""
        return await self.get_by_field("employee_id", employee_id)

    async def get_by_email(self, email: str) -> Optional[Employee]:
        """Get employee by email"""
        return await self.get_by_field("email", email)

    async def get_with_assignments(self, id: int) -> Optional[Employee]:
        """Get employee with their agent assignments"""
        try:
            stmt = (
                select(Employee)
                .options(
                    joinedload(Employee.assigned_agents).joinedload(
                        AgentAssignment.agent
                    )
                )
                .where(Employee.id == id)
            )
            result = await self.db_session.execute(stmt)
            return result.unique().scalar_one_or_none()
        except SQLAlchemyError as e:
            logger.error(f"Error getting employee {id} with assignments: {e}")
            raise DatabaseError(f"Failed to get employee with assignments: {str(e)}")

    async def get_by_department(self, department: Department) -> List[Employee]:
        """Get all employees in a department"""
        try:
            stmt = (
                select(Employee)
                .where(Employee.department == department)
                .where(Employee.is_active == True)
                .order_by(Employee.last_name, Employee.first_name)
            )
            result = await self.db_session.execute(stmt)
            return list(result.scalars().all())
        except SQLAlchemyError as e:
            logger.error(f"Error getting employees in department {department}: {e}")
            raise DatabaseError(f"Failed to get employees by department: {str(e)}")

    async def get_by_role(self, role: EmployeeRole) -> List[Employee]:
        """Get all employees with a specific role"""
        try:
            stmt = (
                select(Employee)
                .where(Employee.role == role)
                .where(Employee.is_active == True)
                .order_by(Employee.last_name, Employee.first_name)
            )
            result = await self.db_session.execute(stmt)
            return list(result.scalars().all())
        except SQLAlchemyError as e:
            logger.error(f"Error getting employees with role {role}: {e}")
            raise DatabaseError(f"Failed to get employees by role: {str(e)}")

    async def get_active_employees(
        self,
        skip: int = 0,
        limit: int = 100,
        department: Optional[Department] = None,
        role: Optional[EmployeeRole] = None,
    ) -> Tuple[List[Employee], int]:
        """Get active employees with optional filtering and total count"""
        try:
            # Build query
            stmt = select(Employee).where(Employee.is_active == True)
            count_stmt = (
                select(func.count())
                .select_from(Employee)
                .where(Employee.is_active == True)
            )

            # Apply filters
            if department:
                stmt = stmt.where(Employee.department == department)
                count_stmt = count_stmt.where(Employee.department == department)

            if role:
                stmt = stmt.where(Employee.role == role)
                count_stmt = count_stmt.where(Employee.role == role)

            # Ordering
            stmt = stmt.order_by(Employee.last_name, Employee.first_name)

            # Pagination
            stmt = stmt.offset(skip).limit(limit)

            # Execute
            result = await self.db_session.execute(stmt)
            employees = list(result.scalars().all())

            count_result = await self.db_session.execute(count_stmt)
            total = count_result.scalar()

            return employees, total
        except SQLAlchemyError as e:
            logger.error(f"Error getting active employees: {e}")
            raise DatabaseError(f"Failed to get active employees: {str(e)}")

    async def get_managers(self) -> List[Employee]:
        """Get all employees who are managers (have subordinates)"""
        try:
            # Employees who are referenced as managers
            stmt = (
                select(Employee)
                .join(Employee.subordinates)
                .where(Employee.is_active == True)
                .distinct()
                .order_by(Employee.last_name, Employee.first_name)
            )
            result = await self.db_session.execute(stmt)
            return list(result.scalars().all())
        except SQLAlchemyError as e:
            logger.error(f"Error getting managers: {e}")
            raise DatabaseError(f"Failed to get managers: {str(e)}")

    async def get_subordinates(self, manager_id: int) -> List[Employee]:
        """Get all subordinates of a manager"""
        try:
            stmt = (
                select(Employee)
                .where(Employee.manager_id == manager_id)
                .where(Employee.is_active == True)
                .order_by(Employee.last_name, Employee.first_name)
            )
            result = await self.db_session.execute(stmt)
            return list(result.scalars().all())
        except SQLAlchemyError as e:
            logger.error(f"Error getting subordinates for manager {manager_id}: {e}")
            raise DatabaseError(f"Failed to get subordinates: {str(e)}")

    async def search_employees(
        self, query: str, skip: int = 0, limit: int = 50
    ) -> Tuple[List[Employee], int]:
        """Search employees by name, email, or employee_id"""
        try:
            search_term = f"%{query}%"

            # Build search conditions
            conditions = or_(
                Employee.first_name.ilike(search_term),
                Employee.last_name.ilike(search_term),
                Employee.email.ilike(search_term),
                Employee.employee_id.ilike(search_term),
            )

            # Query for results
            stmt = (
                select(Employee)
                .where(conditions)
                .where(Employee.is_active == True)
                .order_by(Employee.last_name, Employee.first_name)
                .offset(skip)
                .limit(limit)
            )

            # Query for count
            count_stmt = (
                select(func.count())
                .select_from(Employee)
                .where(conditions)
                .where(Employee.is_active == True)
            )

            result = await self.db_session.execute(stmt)
            employees = list(result.scalars().all())

            count_result = await self.db_session.execute(count_stmt)
            total = count_result.scalar()

            return employees, total
        except SQLAlchemyError as e:
            logger.error(f"Error searching employees with query '{query}': {e}")
            raise DatabaseError(f"Failed to search employees: {str(e)}")

    async def update_performance(
        self,
        employee_id: int,
        performance_score: Optional[float] = None,
        customer_satisfaction_score: Optional[float] = None,
    ) -> Optional[Employee]:
        """Update employee performance metrics"""
        try:
            update_data = {}
            if performance_score is not None:
                update_data["performance_score"] = performance_score
            if customer_satisfaction_score is not None:
                update_data["customer_satisfaction_score"] = customer_satisfaction_score

            if not update_data:
                return await self.get(employee_id)

            return await self.update(employee_id, update_data)
        except SQLAlchemyError as e:
            logger.error(f"Error updating performance for employee {employee_id}: {e}")
            raise DatabaseError(f"Failed to update employee performance: {str(e)}")

    async def update_system_access(
        self, employee_id: int, access_level: int, api_key: Optional[str] = None
    ) -> Optional[Employee]:
        """Update employee system access level and API key"""
        try:
            update_data = {"system_access_level": access_level}
            if api_key:
                update_data["api_key"] = api_key

            return await self.update(employee_id, update_data)
        except SQLAlchemyError as e:
            logger.error(
                f"Error updating system access for employee {employee_id}: {e}"
            )
            raise DatabaseError(f"Failed to update system access: {str(e)}")

    async def terminate_employee(
        self, employee_id: int, termination_date: Optional[date] = None
    ) -> bool:
        """Terminate an employee"""
        try:
            employee = await self.get(employee_id)
            if not employee:
                raise NotFoundError(f"Employee {employee_id} not found")

            update_data = {
                "is_active": False,
                "termination_date": termination_date
                or datetime.now(timezone.utc).date(),
            }

            await self.update(employee_id, update_data)

            # Also deactivate any active assignments
            stmt = (
                update(AgentAssignment)
                .where(AgentAssignment.employee_id == employee_id)
                .where(AgentAssignment.is_active == True)
                .values(is_active=False, end_date=datetime.now(timezone.utc))
            )
            await self.db_session.execute(stmt)

            logger.info(f"Terminated employee {employee_id}")
            return True
        except SQLAlchemyError as e:
            logger.error(f"Error terminating employee {employee_id}: {e}")
            raise DatabaseError(f"Failed to terminate employee: {str(e)}")

    async def get_employees_without_assignments(self) -> List[Employee]:
        """Get active employees without any agent assignments"""
        try:
            stmt = (
                select(Employee)
                .outerjoin(
                    AgentAssignment,
                    and_(
                        AgentAssignment.employee_id == Employee.id,
                        AgentAssignment.is_active == True,
                    ),
                )
                .where(Employee.is_active == True)
                .where(AgentAssignment.id.is_(None))
                .order_by(Employee.last_name, Employee.first_name)
            )
            result = await self.db_session.execute(stmt)
            return list(result.scalars().all())
        except SQLAlchemyError as e:
            logger.error(f"Error getting employees without assignments: {e}")
            raise DatabaseError(
                f"Failed to get employees without assignments: {str(e)}"
            )

    async def get_employees_with_high_performance(
        self, min_score: float = 4.0, department: Optional[Department] = None
    ) -> List[Employee]:
        """Get employees with high performance scores"""
        try:
            stmt = (
                select(Employee)
                .where(Employee.is_active == True)
                .where(Employee.performance_score >= min_score)
            )

            if department:
                stmt = stmt.where(Employee.department == department)

            stmt = stmt.order_by(desc(Employee.performance_score))

            result = await self.db_session.execute(stmt)
            return list(result.scalars().all())
        except SQLAlchemyError as e:
            logger.error(f"Error getting high-performing employees: {e}")
            raise DatabaseError(f"Failed to get high-performing employees: {str(e)}")

    async def get_department_stats(self) -> Dict[str, Dict[str, Any]]:
        """Get statistics for each department"""
        try:
            stmt = select(
                Employee.department,
                func.count().label("total_employees"),
                func.avg(Employee.performance_score).label("avg_performance"),
                func.avg(Employee.customer_satisfaction_score).label(
                    "avg_satisfaction"
                ),
                func.sum(case((Employee.is_active == True, 1), else_=0)).label(
                    "active_employees"
                ),
            ).group_by(Employee.department)

            result = await self.db_session.execute(stmt)
            rows = result.all()

            stats = {}
            for row in rows:
                if row.department:
                    department = row.department.value
                    stats[department] = {
                        "total_employees": row.total_employees,
                        "active_employees": row.active_employees,
                        "avg_performance": float(row.avg_performance or 0),
                        "avg_satisfaction": float(row.avg_satisfaction or 0),
                    }

            return stats
        except SQLAlchemyError as e:
            logger.error(f"Error getting department stats: {e}")
            raise DatabaseError(f"Failed to get department statistics: {str(e)}")

    async def get_employee_stats(self, employee_id: int) -> Dict[str, Any]:
        """Get comprehensive statistics for an employee"""
        try:
            from sqlalchemy import case

            employee = await self.get_with_assignments(employee_id)
            if not employee:
                raise NotFoundError(f"Employee {employee_id} not found")

            # Get assignment stats
            assignments_stmt = (
                select(
                    func.count().label("total_assignments"),
                    func.sum(
                        case((AgentAssignment.is_active == True, 1), else_=0)
                    ).label("active_assignments"),
                )
                .select_from(AgentAssignment)
                .where(AgentAssignment.employee_id == employee_id)
            )

            assignments_result = await self.db_session.execute(assignments_stmt)
            assignments_row = assignments_result.one()

            # Get recent interactions count (last 30 days)
            thirty_days_ago = datetime.now(timezone.utc) - timedelta(days=30)

            # Note: This assumes AgentInteraction model exists
            interactions_stmt = (
                select(func.count())
                .select_from(AgentInteraction)
                .where(AgentInteraction.employee_id == employee_id)
                .where(AgentInteraction.started_at >= thirty_days_ago)
            )
            interactions_result = await self.db_session.execute(interactions_stmt)
            recent_interactions = interactions_result.scalar() or 0

            stats = {
                "employee_id": employee.employee_id,
                "full_name": employee.full_name(),
                "department": employee.department.value
                if employee.department
                else None,
                "role": employee.role.value if employee.role else None,
                "hire_date": employee.hire_date.isoformat()
                if employee.hire_date
                else None,
                "tenure_days": (
                    datetime.now(timezone.utc).date() - employee.hire_date.date()
                ).days
                if employee.hire_date
                else 0,
                "performance_score": employee.performance_score,
                "customer_satisfaction_score": employee.customer_satisfaction_score,
                "system_access_level": employee.system_access_level,
                "is_active": employee.is_active,
                "total_assignments": assignments_row.total_assignments or 0,
                "active_assignments": assignments_row.active_assignments or 0,
                "recent_interactions": recent_interactions,
                "manager_id": employee.manager_id,
                "has_subordinates": len(employee.subordinates) > 0
                if employee.subordinates
                else False,
            }

            return stats
        except SQLAlchemyError as e:
            logger.error(f"Error getting stats for employee {employee_id}: {e}")
            raise DatabaseError(f"Failed to get employee statistics: {str(e)}")
