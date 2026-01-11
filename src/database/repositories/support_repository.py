# src/database/repositories/support_repository.py
from typing import Any, Dict, List, Optional

from src.database.core.database import AsyncDatabase


class SupportRepository:
    """Repository for support-related database operations"""

    def __init__(self, db: AsyncDatabase = None):
        self.db = db or AsyncDatabase()

    async def create_ticket(self, ticket: Dict[str, Any]) -> bool:
        """Create a support ticket"""
        query = """
            INSERT INTO support_tickets (ticket_id, customer_id, subject, description, 
                                        status, priority, created_by, created_at)
            VALUES (:ticket_id, :customer_id, :subject, :description, 
                    :status, :priority, :created_by, :created_at)
        """
        return await self.db.execute(query, ticket)

    async def get_support_metrics(self) -> Dict[str, Any]:
        """Get support metrics and statistics"""
        query = """
            SELECT 
                COUNT(*) as total_tickets,
                SUM(CASE WHEN status = 'open' THEN 1 ELSE 0 END) as open_tickets,
                SUM(CASE WHEN status = 'closed' THEN 1 ELSE 0 END) as closed_tickets,
                SUM(CASE WHEN status = 'pending' THEN 1 ELSE 0 END) as pending_tickets,
                SUM(CASE WHEN priority = 'high' THEN 1 ELSE 0 END) as high_priority_tickets,
                AVG(TIMESTAMPDIFF(HOUR, created_at, updated_at)) as avg_resolution_hours
            FROM support_tickets
            WHERE created_at >= DATE_SUB(CURRENT_TIMESTAMP, INTERVAL 30 DAY)
        """
        result = await self.db.fetch_one(query, {})
        return result or {}

    async def update_ticket_status(
        self, ticket_id: str, status: str, notes: str, updated_by: str
    ) -> bool:
        """Update ticket status"""
        query = """
            UPDATE support_tickets 
            SET status = :status, notes = :notes, updated_by = :updated_by, 
                updated_at = CURRENT_TIMESTAMP
            WHERE ticket_id = :ticket_id
        """
        params = {
            "ticket_id": ticket_id,
            "status": status,
            "notes": notes,
            "updated_by": updated_by,
        }
        return await self.db.execute(query, params)

    async def get_ticket(self, ticket_id: str) -> Optional[Dict[str, Any]]:
        """Get ticket details"""
        query = "SELECT * FROM support_tickets WHERE ticket_id = :ticket_id"
        return await self.db.fetch_one(query, {"ticket_id": ticket_id})

    async def search_tickets(
        self, customer_email: str = None, customer_id: str = None, status: str = None
    ) -> List[Dict[str, Any]]:
        """Search customer tickets"""
        conditions = []
        params = {}

        if customer_email:
            conditions.append("customer_email = :customer_email")
            params["customer_email"] = customer_email
        if customer_id:
            conditions.append("customer_id = :customer_id")
            params["customer_id"] = customer_id
        if status:
            conditions.append("status = :status")
            params["status"] = status

        where_clause = " AND ".join(conditions) if conditions else "1=1"
        query = f"SELECT * FROM support_tickets WHERE {where_clause} ORDER BY created_at DESC"
        return await self.db.fetch_all(query, params)

    async def create_return(self, return_auth: Dict[str, Any]) -> bool:
        """Create return authorization"""
        query = """
            INSERT INTO return_authorizations (return_id, ticket_id, order_id, 
                                              reason, status, created_at)
            VALUES (:return_id, :ticket_id, :order_id, :reason, :status, :created_at)
        """
        return await self.db.execute(query, return_auth)

    async def get_return(self, return_id: str) -> Optional[Dict[str, Any]]:
        """Get return details"""
        query = "SELECT * FROM return_authorizations WHERE return_id = :return_id"
        return await self.db.fetch_one(query, {"return_id": return_id})

    async def create_refund(self, refund: Dict[str, Any]) -> bool:
        """Create refund record"""
        query = """
            INSERT INTO refunds (refund_id, ticket_id, order_id, amount, 
                               reason, status, created_at)
            VALUES (:refund_id, :ticket_id, :order_id, :amount, 
                    :reason, :status, :created_at)
        """
        return await self.db.execute(query, refund)

    async def create_resend(self, resend_order: Dict[str, Any]) -> bool:
        """Create resend order"""
        query = """
            INSERT INTO resend_orders (resend_id, ticket_id, original_order_id, 
                                     new_order_id, reason, created_at)
            VALUES (:resend_id, :ticket_id, :original_order_id, 
                    :new_order_id, :reason, :created_at)
        """
        return await self.db.execute(query, resend_order)

    async def schedule_callback(self, callback: Dict[str, Any]) -> bool:
        """Schedule callback"""
        query = """
            INSERT INTO callbacks (callback_id, ticket_id, customer_id, 
                                 scheduled_time, phone_number, notes, status)
            VALUES (:callback_id, :ticket_id, :customer_id, 
                    :scheduled_time, :phone_number, :notes, :status)
        """
        return await self.db.execute(query, callback)

    async def escalate_ticket(self, escalation: Dict[str, Any]) -> bool:
        """Escalate ticket"""
        query = """
            INSERT INTO ticket_escalations (escalation_id, ticket_id, escalated_to, 
                                          reason, priority, created_at)
            VALUES (:escalation_id, :ticket_id, :escalated_to, 
                    :reason, :priority, :created_at)
        """
        return await self.db.execute(query, escalation)

    async def get_ticket_history(
        self, ticket_id: str = None, customer_id: str = None, timeframe_days: int = 90
    ) -> List[Dict[str, Any]]:
        """Get ticket history for a ticket or customer"""
        conditions = [
            "created_at >= DATE_SUB(CURRENT_TIMESTAMP, INTERVAL :timeframe_days DAY)"
        ]
        params = {"timeframe_days": timeframe_days}

        if ticket_id:
            conditions.append("ticket_id = :ticket_id")
            params["ticket_id"] = ticket_id
        if customer_id:
            conditions.append("customer_id = :customer_id")
            params["customer_id"] = customer_id

        where_clause = " AND ".join(conditions)
        query = f"SELECT * FROM support_tickets WHERE {where_clause} ORDER BY created_at DESC"
        return await self.db.fetch_all(query, params)

    async def create_technical_ticket(self, ticket: Dict[str, Any]) -> bool:
        """Create technical ticket"""
        query = """
            INSERT INTO technical_tickets (ticket_id, issue_type, severity, 
                                         description, affected_systems, created_at)
            VALUES (:ticket_id, :issue_type, :severity, 
                    :description, :affected_systems, :created_at)
        """
        return await self.db.execute(query, ticket)

    async def create_engineering_escalation(self, escalation: Dict[str, Any]) -> bool:
        """Create engineering escalation"""
        query = """
            INSERT INTO engineering_escalations (escalation_id, ticket_id, team, 
                                               priority, details, created_at)
            VALUES (:escalation_id, :ticket_id, :team, 
                    :priority, :details, :created_at)
        """
        return await self.db.execute(query, escalation)

    async def schedule_maintenance(self, maintenance: Dict[str, Any]) -> bool:
        """Schedule maintenance"""
        query = """
            INSERT INTO scheduled_maintenance (maintenance_id, ticket_id, 
                                             scheduled_time, duration, description)
            VALUES (:maintenance_id, :ticket_id, 
                    :scheduled_time, :duration, :description)
        """
        return await self.db.execute(query, maintenance)

    async def create_escalation_case(self, case: Dict[str, Any]) -> bool:
        """Create escalation case"""
        query = """
            INSERT INTO escalation_cases (case_id, ticket_id, customer_id, severity, 
                                        reason, status, created_at)
            VALUES (:case_id, :ticket_id, :customer_id, :severity, 
                    :reason, :status, :created_at)
        """
        return await self.db.execute(query, case)

    async def assign_escalation_owner(
        self, case_id: str, owner_id: str, reason: str
    ) -> bool:
        """Assign escalation owner"""
        query = """
            UPDATE escalation_cases 
            SET owner_id = :owner_id, assignment_reason = :reason, 
                assigned_at = CURRENT_TIMESTAMP
            WHERE case_id = :case_id
        """
        params = {"case_id": case_id, "owner_id": owner_id, "reason": reason}
        return await self.db.execute(query, params)

    async def update_escalation_status(
        self, case_id: str, status: str, notes: str
    ) -> bool:
        """Update escalation status"""
        query = """
            UPDATE escalation_cases 
            SET status = :status, notes = :notes, updated_at = CURRENT_TIMESTAMP
            WHERE case_id = :case_id
        """
        params = {"case_id": case_id, "status": status, "notes": notes}
        return await self.db.execute(query, params)

    async def get_escalation_history(
        self, customer_id: str = None, case_id: str = None, timeframe_days: int = 365
    ) -> List[Dict[str, Any]]:
        """Get escalation history"""
        conditions = [
            "created_at >= DATE_SUB(CURRENT_TIMESTAMP, INTERVAL :timeframe_days DAY)"
        ]
        params = {"timeframe_days": timeframe_days}

        if customer_id:
            conditions.append("customer_id = :customer_id")
            params["customer_id"] = customer_id
        if case_id:
            conditions.append("case_id = :case_id")
            params["case_id"] = case_id

        where_clause = " AND ".join(conditions)
        query = f"SELECT * FROM escalation_cases WHERE {where_clause} ORDER BY created_at DESC"
        return await self.db.fetch_all(query, params)

    async def create_policy_exception(self, exception: Dict[str, Any]) -> bool:
        """Create policy exception"""
        query = """
            INSERT INTO policy_exceptions (exception_id, case_id, policy_type, 
                                         justification, approved_by, created_at)
            VALUES (:exception_id, :case_id, :policy_type, 
                    :justification, :approved_by, :created_at)
        """
        return await self.db.execute(query, exception)

    async def create_compensation(self, compensation: Dict[str, Any]) -> bool:
        """Create compensation"""
        query = """
            INSERT INTO compensations (compensation_id, case_id, customer_id, 
                                     type, amount, reason, created_at)
            VALUES (:compensation_id, :case_id, :customer_id, 
                    :type, :amount, :reason, :created_at)
        """
        return await self.db.execute(query, compensation)

    async def create_department_coordination(
        self, coordination: Dict[str, Any]
    ) -> bool:
        """Create department coordination"""
        query = """
            INSERT INTO department_coordinations (coordination_id, case_id, 
                                                departments, action_items, created_at)
            VALUES (:coordination_id, :case_id, 
                    :departments, :action_items, :created_at)
        """
        return await self.db.execute(query, coordination)

    async def schedule_executive_callback(self, callback: Dict[str, Any]) -> bool:
        """Schedule executive callback"""
        query = """
            INSERT INTO executive_callbacks (callback_id, case_id, executive_id, 
                                           scheduled_time, purpose, created_at)
            VALUES (:callback_id, :case_id, :executive_id, 
                    :scheduled_time, :purpose, :created_at)
        """
        return await self.db.execute(query, callback)

    async def create_escalation_report(self, report: Dict[str, Any]) -> bool:
        """Create escalation report"""
        query = """
            INSERT INTO escalation_reports (report_id, case_id, summary, 
                                          actions_taken, outcome, created_at)
            VALUES (:report_id, :case_id, :summary, 
                    :actions_taken, :outcome, :created_at)
        """
        return await self.db.execute(query, report)

    async def create_stakeholder_notification(
        self, notification: Dict[str, Any]
    ) -> bool:
        """Create stakeholder notification"""
        query = """
            INSERT INTO stakeholder_notifications (notification_id, case_id, 
                                                  stakeholders, message, sent_at)
            VALUES (:notification_id, :case_id, 
                    :stakeholders, :message, :sent_at)
        """
        return await self.db.execute(query, notification)

    async def create_executive_brief(self, brief: Dict[str, Any]) -> bool:
        """Create executive brief"""
        query = """
            INSERT INTO executive_briefs (brief_id, case_id, summary, 
                                        impact, recommendations, created_at)
            VALUES (:brief_id, :case_id, :summary, 
                    :impact, :recommendations, :created_at)
        """
        return await self.db.execute(query, brief)

    async def create_recovery_plan(self, plan: Dict[str, Any]) -> bool:
        """Create recovery plan"""
        query = """
            INSERT INTO recovery_plans (plan_id, case_id, steps, 
                                      timeline, responsible_party, created_at)
            VALUES (:plan_id, :case_id, :steps, 
                    :timeline, :responsible_party, :created_at)
        """
        return await self.db.execute(query, plan)

    async def create_goodwill_gesture(self, gesture: Dict[str, Any]) -> bool:
        """Create goodwill gesture"""
        query = """
            INSERT INTO goodwill_gestures (gesture_id, case_id, customer_id, 
                                         type, value, reason, created_at)
            VALUES (:gesture_id, :case_id, :customer_id, 
                    :type, :value, :reason, :created_at)
        """
        return await self.db.execute(query, gesture)

    async def schedule_post_escalation_review(self, review: Dict[str, Any]) -> bool:
        """Schedule post-escalation review"""
        query = """
            INSERT INTO post_escalation_reviews (review_id, case_id, 
                                               scheduled_date, participants, agenda)
            VALUES (:review_id, :case_id, 
                    :scheduled_date, :participants, :agenda)
        """
        return await self.db.execute(query, review)

    async def get_escalation_case(self, case_id: str) -> Optional[Dict[str, Any]]:
        """Get escalation case"""
        query = "SELECT * FROM escalation_cases WHERE case_id = :case_id"
        return await self.db.fetch_one(query, {"case_id": case_id})

    async def get_sla_compliance(self, timeframe_days: int = 30) -> Dict[str, Any]:
        """Get SLA compliance metrics"""
        query = """
            SELECT 
                COUNT(*) as total_tickets,
                SUM(CASE WHEN response_time <= sla_response_time THEN 1 ELSE 0 END) as response_compliant,
                SUM(CASE WHEN resolution_time <= sla_resolution_time THEN 1 ELSE 0 END) as resolution_compliant,
                AVG(response_time) as avg_response_time,
                AVG(resolution_time) as avg_resolution_time,
                AVG(sla_response_time) as avg_sla_response_time,
                AVG(sla_resolution_time) as avg_sla_resolution_time
            FROM support_tickets
            WHERE created_at >= DATE_SUB(CURRENT_TIMESTAMP, INTERVAL :timeframe_days DAY)
            AND status = 'closed'
        """
        result = await self.db.fetch_one(query, {"timeframe_days": timeframe_days})
        return result or {}
