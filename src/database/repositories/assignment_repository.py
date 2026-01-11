# src/database/repositories/assignment_repository.py
"""
Agent assignment repository for database operations.
"""
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple

from sqlalchemy import and_, asc, delete, desc, func, or_, select, update
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import joinedload

from src.config.logging import get_logger
from src.core.exceptions import DatabaseError, NotFoundError, ValidationError
from src.database.core.models import Agent, AgentAssignment, Employee
from src.database.crud.base_crud import BaseRepository

logger = get_logger(__name__)


class AgentAssignmentRepository(BaseRepository):
    """
    Repository for AgentAssignment model.
    """

    def __init__(self, db_session: AsyncSession):
        super().__init__(db_session)

    async def get_by_employee_and_agent(
        self, employee_id: int, agent_id: int
    ) -> Optional[AgentAssignment]:
        """Get assignment by employee and agent"""
        try:
            stmt = (
                select(AgentAssignment)
                .where(AgentAssignment.employee_id == employee_id)
                .where(AgentAssignment.agent_id == agent_id)
            )
            result = await self.db_session.execute(stmt)
            return result.scalar_one_or_none()
        except SQLAlchemyError as e:
            logger.error(
                f"Error getting assignment for employee {employee_id}, agent {agent_id}: {e}"
            )
            raise DatabaseError(f"Failed to get assignment: {str(e)}")

    async def get_active_assignments(
        self, employee_id: Optional[int] = None, agent_id: Optional[int] = None
    ) -> List[AgentAssignment]:
        """Get active assignments with optional filters"""
        try:
            stmt = select(AgentAssignment).where(AgentAssignment.is_active == True)

            if employee_id:
                stmt = stmt.where(AgentAssignment.employee_id == employee_id)

            if agent_id:
                stmt = stmt.where(AgentAssignment.agent_id == agent_id)

            stmt = stmt.order_by(AgentAssignment.start_date.desc())

            result = await self.db_session.execute(stmt)
            return list(result.scalars().all())
        except SQLAlchemyError as e:
            logger.error(f"Error getting active assignments: {e}")
            raise DatabaseError(f"Failed to get active assignments: {str(e)}")

    async def get_assignments_with_details(
        self,
        skip: int = 0,
        limit: int = 100,
        employee_id: Optional[int] = None,
        agent_id: Optional[int] = None,
        active_only: bool = True,
    ) -> Tuple[List[AgentAssignment], int]:
        """Get assignments with employee and agent details"""
        try:
            # Build query
            stmt = select(AgentAssignment).options(
                joinedload(AgentAssignment.employee), joinedload(AgentAssignment.agent)
            )

            # Apply filters
            if active_only:
                stmt = stmt.where(AgentAssignment.is_active == True)

            if employee_id:
                stmt = stmt.where(AgentAssignment.employee_id == employee_id)

            if agent_id:
                stmt = stmt.where(AgentAssignment.agent_id == agent_id)

            # Count query
            count_stmt = select(func.count()).select_from(AgentAssignment)
            if active_only:
                count_stmt = count_stmt.where(AgentAssignment.is_active == True)
            if employee_id:
                count_stmt = count_stmt.where(
                    AgentAssignment.employee_id == employee_id
                )
            if agent_id:
                count_stmt = count_stmt.where(AgentAssignment.agent_id == agent_id)

            # Ordering and pagination
            stmt = stmt.order_by(AgentAssignment.start_date.desc())
            stmt = stmt.offset(skip).limit(limit)

            # Execute
            result = await self.db_session.execute(stmt)
            assignments = list(result.unique().scalars().all())

            count_result = await self.db_session.execute(count_stmt)
            total = count_result.scalar()

            return assignments, total
        except SQLAlchemyError as e:
            logger.error(f"Error getting assignments with details: {e}")
            raise DatabaseError(f"Failed to get assignments: {str(e)}")

    async def assign_agent_to_employee(
        self,
        employee_id: int,
        agent_id: int,
        assignment_type: str = "primary",
        responsibilities: Optional[List[str]] = None,
        access_level: int = 1,
    ) -> AgentAssignment:
        """Assign an agent to an employee"""
        try:
            # Check if assignment already exists
            existing = await self.get_by_employee_and_agent(employee_id, agent_id)
            if existing:
                if existing.is_active:
                    raise ValidationError(
                        f"Active assignment already exists for employee {employee_id} and agent {agent_id}"
                    )
                else:
                    # Reactivate existing assignment
                    update_data = {
                        "is_active": True,
                        "start_date": datetime.now(timezone.utc),
                        "end_date": None,
                        "assignment_type": assignment_type,
                        "responsibilities": responsibilities or [],
                        "access_level": access_level,
                    }
                    return await self.update(existing.id, update_data)

            # Create new assignment
            assignment_data = {
                "employee_id": employee_id,
                "agent_id": agent_id,
                "assignment_type": assignment_type,
                "start_date": datetime.now(timezone.utc),
                "is_active": True,
                "responsibilities": responsibilities or [],
                "access_level": access_level,
            }

            return await self.create(assignment_data)
        except SQLAlchemyError as e:
            logger.error(
                f"Error assigning agent {agent_id} to employee {employee_id}: {e}"
            )
            raise DatabaseError(f"Failed to assign agent: {str(e)}")

    async def unassign_agent(self, employee_id: int, agent_id: int) -> bool:
        """Unassign an agent from an employee"""
        try:
            assignment = await self.get_by_employee_and_agent(employee_id, agent_id)
            if not assignment or not assignment.is_active:
                return False

            update_data = {"is_active": False, "end_date": datetime.now(timezone.utc)}

            await self.update(assignment.id, update_data)
            logger.info(f"Unassigned agent {agent_id} from employee {employee_id}")
            return True
        except SQLAlchemyError as e:
            logger.error(
                f"Error unassigning agent {agent_id} from employee {employee_id}: {e}"
            )
            raise DatabaseError(f"Failed to unassign agent: {str(e)}")

    async def get_agents_assigned_to_employee(self, employee_id: int) -> List[Agent]:
        """Get all agents assigned to an employee"""
        try:
            stmt = (
                select(Agent)
                .join(AgentAssignment, AgentAssignment.agent_id == Agent.id)
                .where(AgentAssignment.employee_id == employee_id)
                .where(AgentAssignment.is_active == True)
                .order_by(Agent.name)
            )
            result = await self.db_session.execute(stmt)
            return list(result.scalars().all())
        except SQLAlchemyError as e:
            logger.error(
                f"Error getting agents assigned to employee {employee_id}: {e}"
            )
            raise DatabaseError(f"Failed to get assigned agents: {str(e)}")

    async def get_employees_assigned_to_agent(self, agent_id: int) -> List[Employee]:
        """Get all employees assigned to an agent"""
        try:
            stmt = (
                select(Employee)
                .join(AgentAssignment, AgentAssignment.employee_id == Employee.id)
                .where(AgentAssignment.agent_id == agent_id)
                .where(AgentAssignment.is_active == True)
                .where(Employee.is_active == True)
                .order_by(Employee.last_name, Employee.first_name)
            )
            result = await self.db_session.execute(stmt)
            return list(result.scalars().all())
        except SQLAlchemyError as e:
            logger.error(f"Error getting employees assigned to agent {agent_id}: {e}")
            raise DatabaseError(f"Failed to get assigned employees: {str(e)}")

    async def update_assignment_responsibilities(
        self, assignment_id: int, responsibilities: List[str]
    ) -> Optional[AgentAssignment]:
        """Update assignment responsibilities"""
        try:
            update_data = {"responsibilities": responsibilities}
            return await self.update(assignment_id, update_data)
        except SQLAlchemyError as e:
            logger.error(
                f"Error updating responsibilities for assignment {assignment_id}: {e}"
            )
            raise DatabaseError(
                f"Failed to update assignment responsibilities: {str(e)}"
            )

    async def update_assignment_access_level(
        self, assignment_id: int, access_level: int
    ) -> Optional[AgentAssignment]:
        """Update assignment access level"""
        try:
            if not 1 <= access_level <= 3:
                raise ValidationError("Access level must be between 1 and 3")

            update_data = {"access_level": access_level}
            return await self.update(assignment_id, update_data)
        except SQLAlchemyError as e:
            logger.error(
                f"Error updating access level for assignment {assignment_id}: {e}"
            )
            raise DatabaseError(f"Failed to update assignment access level: {str(e)}")
