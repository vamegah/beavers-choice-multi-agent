#!/usr/bin/env python3
"""
Beaver's Choice Paper Company - Data Validation Script
Validates data integrity and consistency across the system.
"""

import asyncio
import sys
import json
from datetime import datetime, timedelta
from pathlib import Path
from typing import Dict, List, Any, Optional
import logging

# Add src to path
sys.path.insert(0, str(Path(__file__).parent.parent.parent / "src"))

from src.config.settings import settings
from src.database.core.database import get_db, engine
from src.rag.store.vector_store import VectorStore
from src.state_management.store.state_store import StateStore

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)


class DataValidator:
    """Validates data integrity across the system"""
    
    def __init__(self):
        self.db = next(get_db())
        self.vector_store = VectorStore()
        self.state_store = StateStore()
        
        # Validation rules
        self.validation_rules = {
            "products": [
                self._validate_product_required_fields,
                self._validate_product_prices,
                self._validate_product_inventory
            ],
            "customers": [
                self._validate_customer_required_fields,
                self._validate_customer_emails,
                self._validate_customer_credit
            ],
            "orders": [
                self._validate_order_required_fields,
                self._validate_order_totals,
                self._validate_order_status
            ],
            "inventory": [
                self._validate_inventory_quantities,
                self._validate_inventory_consistency
            ],
            "vector_store": [
                self._validate_vector_collections,
                self._validate_vector_embeddings
            ],
            "agent_states": [
                self._validate_agent_state_consistency
            ]
        }
    
    async def validate_database_integrity(self) -> Dict[str, Any]:
        """Validate database integrity and consistency"""
        logger.info("Validating database integrity...")
        
        results = {
            "timestamp": datetime.now().isoformat(),
            "tables": {},
            "foreign_key_checks": {},
            "data_quality": {},
            "issues": []
        }
        
        try:
            # Check each table
            tables = [
                "products", "customers", "orders", 
                "order_items", "inventory", "agents"
            ]
            
            for table in tables:
                table_results = await self._validate_table(table)
                results["tables"][table] = table_results
                
                if table_results["issues"]:
                    results["issues"].extend([
                        f"{table}: {issue}" for issue in table_results["issues"]
                    ])
            
            # Check foreign key constraints
            fk_checks = await self._check_foreign_keys()
            results["foreign_key_checks"] = fk_checks
            
            if fk_checks["orphaned_records"]:
                results["issues"].extend([
                    f"Foreign key violation: {table}.{column} has {count} orphaned records"
                    for table, columns in fk_checks["orphaned_records"].items()
                    for column, count in columns.items()
                ])
            
            # Data quality checks
            quality_checks = await self._check_data_quality()
            results["data_quality"] = quality_checks
            
            # Summary
            total_issues = len(results["issues"])
            if total_issues == 0:
                results["integrity_status"] = "healthy"
                results["summary"] = "All database integrity checks passed"
            elif total_issues <= 5:
                results["integrity_status"] = "warning"
                results["summary"] = f"Database has {total_issues} minor issues"
            else:
                results["integrity_status"] = "unhealthy"
                results["summary"] = f"Database has {total_issues} significant issues"
            
        except Exception as e:
            logger.error(f"Database integrity validation failed: {e}")
            results["integrity_status"] = "error"
            results["error"] = str(e)
        
        return results
    
    async def _validate_table(self, table_name: str) -> Dict[str, Any]:
        """Validate a specific database table"""
        results = {
            "table": table_name,
            "row_count": 0,
            "null_counts": {},
            "unique_counts": {},
            "issues": []
        }
        
        try:
            # Get row count
            row_count_result = self.db.execute(
                f"SELECT COUNT(*) FROM {table_name}"
            )
            results["row_count"] = row_count_result.scalar() or 0
            
            if results["row_count"] == 0:
                results["issues"].append("Table is empty")
                return results
            
            # Get column information
            columns_result = self.db.execute(f"""
                SELECT column_name, data_type, is_nullable
                FROM information_schema.columns
                WHERE table_name = '{table_name}'
            """)
            
            columns = [dict(row) for row in columns_result]
            
            # Check for NULL values in non-nullable columns
            for column in columns:
                col_name = column["column_name"]
                is_nullable = column["is_nullable"] == "YES"
                
                if not is_nullable and column["data_type"] not in ["serial", "bigserial"]:
                    null_check = self.db.execute(f"""
                        SELECT COUNT(*) FROM {table_name}
                        WHERE {col_name} IS NULL
                    """)
                    null_count = null_check.scalar() or 0
                    
                    if null_count > 0:
                        results["null_counts"][col_name] = null_count
                        results["issues"].append(
                            f"Column '{col_name}' has {null_count} NULL values "
                            f"(should be NOT NULL)"
                        )
            
            # Check for duplicate unique constraints
            # This would require knowing unique constraints for each table
            # Simplified version for common patterns
            
            # Check for negative quantities in inventory-related tables
            if table_name in ["inventory", "order_items"]:
                negative_check = self.db.execute(f"""
                    SELECT COUNT(*) FROM {table_name}
                    WHERE quantity < 0
                """)
                negative_count = negative_check.scalar() or 0
                
                if negative_count > 0:
                    results["issues"].append(
                        f"Table has {negative_count} records with negative quantities"
                    )
            
            # Check for dates in the future (for order dates, etc.)
            if table_name in ["orders", "inventory"]:
                date_columns = ["order_date", "required_date", "last_restocked"]
                for date_col in date_columns:
                    try:
                        future_check = self.db.execute(f"""
                            SELECT COUNT(*) FROM {table_name}
                            WHERE {date_col} > CURRENT_DATE + INTERVAL '30 days'
                        """)
                        future_count = future_check.scalar() or 0
                        
                        if future_count > 0:
                            results["issues"].append(
                                f"Column '{date_col}' has {future_count} dates "
                                f"more than 30 days in the future"
                            )
                    except:
                        pass  # Column might not exist
            
        except Exception as e:
            results["issues"].append(f"Validation error: {e}")
        
        return results
    
    async def _check_foreign_keys(self) -> Dict[str, Any]:
        """Check foreign key constraints"""
        results = {
            "orphaned_records": {},
            "constraint_violations": []
        }
        
        try:
            # Common foreign key relationships to check
            fk_checks = [
                {
                    "child_table": "orders",
                    "child_column": "customer_id",
                    "parent_table": "customers",
                    "parent_column": "id"
                },
                {
                    "child_table": "order_items",
                    "child_column": "order_id",
                    "parent_table": "orders",
                    "parent_column": "id"
                },
                {
                    "child_table": "order_items",
                    "child_column": "product_id",
                    "parent_table": "products",
                    "parent_column": "id"
                },
                {
                    "child_table": "inventory",
                    "child_column": "product_id",
                    "parent_table": "products",
                    "parent_column": "id"
                }
            ]
            
            for check in fk_checks:
                orphan_check = self.db.execute(f"""
                    SELECT COUNT(*) FROM {check["child_table"]} c
                    LEFT JOIN {check["parent_table"]} p
                    ON c.{check["child_column"]} = p.{check["parent_column"]}
                    WHERE p.{check["parent_column"]} IS NULL
                """)
                
                orphan_count = orphan_check.scalar() or 0
                
                if orphan_count > 0:
                    if check["child_table"] not in results["orphaned_records"]:
                        results["orphaned_records"][check["child_table"]] = {}
                    
                    results["orphaned_records"][check["child_table"]][
                        check["child_column"]
                    ] = orphan_count
                    
                    results["constraint_violations"].append(
                        f"{check['child_table']}.{check['child_column']}: "
                        f"{orphan_count} orphaned records"
                    )
        
        except Exception as e:
            results["error"] = str(e)
        
        return results
    
    async def _check_data_quality(self) -> Dict[str, Any]:
        """Perform data quality checks"""
        results = {
            "completeness": {},
            "consistency": {},
            "accuracy": {},
            "timeliness": {},
            "issues": []
        }
        
        try:
            # Completeness: Check for missing required data
            completeness_checks = [
                ("products", "description", "empty descriptions"),
                ("customers", "email", "missing emails"),
                ("orders", "status", "missing status"),
            ]
            
            for table, column, issue_desc in completeness_checks:
                try:
                    check = self.db.execute(f"""
                        SELECT COUNT(*) FROM {table}
                        WHERE {column} IS NULL OR {column} = ''
                    """)
                    missing_count = check.scalar() or 0
                    
                    if missing_count > 0:
                        results["completeness"][f"{table}.{column}"] = missing_count
                        results["issues"].append(
                            f"{table} has {missing_count} records with {issue_desc}"
                        )
                except:
                    pass  # Column might not exist
            
            # Consistency: Check for inconsistent data
            # Example: Orders with status 'delivered' but no delivery date
            try:
                consistency_check = self.db.execute("""
                    SELECT COUNT(*) FROM orders
                    WHERE status = 'delivered'
                    AND (shipped_date IS NULL OR delivered_date IS NULL)
                """)
                inconsistent_count = consistency_check.scalar() or 0
                
                if inconsistent_count > 0:
                    results["consistency"]["orders.delivery_dates"] = inconsistent_count
                    results["issues"].append(
                        f"Orders: {inconsistent_count} delivered orders "
                        f"missing delivery dates"
                    )
            except:
                pass
            
            # Accuracy: Check for obviously wrong data
            # Example: Products with negative prices
            try:
                accuracy_check = self.db.execute("""
                    SELECT COUNT(*) FROM products
                    WHERE unit_price < 0
                """)
                inaccurate_count = accuracy_check.scalar() or 0
                
                if inaccurate_count > 0:
                    results["accuracy"]["products.negative_prices"] = inaccurate_count
                    results["issues"].append(
                        f"Products: {inaccurate_count} products with negative prices"
                    )
            except:
                pass
            
            # Timeliness: Check for stale data
            # Example: Inventory not updated in 30 days
            try:
                timeliness_check = self.db.execute("""
                    SELECT COUNT(*) FROM inventory
                    WHERE last_restocked < CURRENT_DATE - INTERVAL '30 days'
                    AND current_quantity > 0
                """)
                stale_count = timeliness_check.scalar() or 0
                
                if stale_count > 0:
                    results["timeliness"]["inventory.stale_restock"] = stale_count
                    results["issues"].append(
                        f"Inventory: {stale_count} items not restocked in 30 days"
                    )
            except:
                pass
            
        except Exception as e:
            results["error"] = str(e)
        
        return results
    
    async def validate_vector_store(self) -> Dict[str, Any]:
        """Validate vector store data and indexes"""
        logger.info("Validating vector store...")
        
        results = {
            "timestamp": datetime.now().isoformat(),
            "collections": {},
            "index_health": {},
            "consistency_checks": {},
            "issues": []
        }
        
        try:
            collections = ["products", "customers", "policies", 
                         "market_research", "sales_history"]
            
            for collection in collections:
                collection_results = await self._validate_vector_collection(collection)
                results["collections"][collection] = collection_results
                
                if collection_results["issues"]:
                    results["issues"].extend([
                        f"{collection}: {issue}" for issue in collection_results["issues"]
                    ])
            
            # Check consistency between database and vector store
            consistency = await self._check_vector_database_consistency()
            results["consistency_checks"] = consistency
            
            if consistency["mismatches"]:
                for mismatch in consistency["mismatches"]:
                    results["issues"].append(
                        f"Consistency: {mismatch['collection']} has "
                        f"{mismatch['missing_in_vector']} missing in vector store, "
                        f"{mismatch['missing_in_database']} missing in database"
                    )
            
            # Summary
            total_issues = len(results["issues"])
            if total_issues == 0:
                results["vector_store_status"] = "healthy"
                results["summary"] = "All vector store validation checks passed"
            elif total_issues <= 3:
                results["vector_store_status"] = "warning"
                results["summary"] = f"Vector store has {total_issues} minor issues"
            else:
                results["vector_store_status"] = "unhealthy"
                results["summary"] = f"Vector store has {total_issues} significant issues"
            
        except Exception as e:
            logger.error(f"Vector store validation failed: {e}")
            results["vector_store_status"] = "error"
            results["error"] = str(e)
        
        return results
    
    async def _validate_vector_collection(self, collection: str) -> Dict[str, Any]:
        """Validate a specific vector collection"""
        results = {
            "collection": collection,
            "exists": False,
            "document_count": 0,
            "embedding_dimensions": None,
            "index_health": "unknown",
            "issues": []
        }
        
        try:
            # Check if collection exists
            exists = await self.vector_store.collection_exists(collection)
            results["exists"] = exists
            
            if not exists:
                results["issues"].append("Collection does not exist")
                return results
            
            # Get collection info
            info = await self.vector_store.get_collection_info(collection)
            results["document_count"] = info.get("vectors_count", 0)
            
            if results["document_count"] == 0:
                results["issues"].append("Collection is empty")
            
            # Check embedding dimensions
            if info.get("params", {}).get("vectors", {}).get("size"):
                vector_size = info["params"]["vectors"]["size"]
                results["embedding_dimensions"] = vector_size
                
                # Verify dimension matches expected
                from src.rag.store.embedding_manager import EmbeddingManager
                embedding_manager = EmbeddingManager()
                
                if vector_size != embedding_manager.embedding_dimension:
                    results["issues"].append(
                        f"Embedding dimension mismatch: {vector_size} != "
                        f"{embedding_manager.embedding_dimension}"
                    )
            
            # Check index health (simplified)
            # In a real implementation, this would check index fragmentation, etc.
            if results["document_count"] > 1000:
                results["index_health"] = "large"
            elif results["document_count"] > 100:
                results["index_health"] = "medium"
            else:
                results["index_health"] = "small"
            
            # Sample some documents to verify they can be retrieved
            sample_count = min(10, results["document_count"])
            if sample_count > 0:
                try:
                    sample = await self.vector_store.search(
                        collection_name=collection,
                        query_text="test",
                        limit=sample_count
                    )
                    
                    if len(sample) < sample_count:
                        results["issues"].append(
                            f"Could only retrieve {len(sample)}/{sample_count} sample documents"
                        )
                except Exception as e:
                    results["issues"].append(f"Sample retrieval failed: {e}")
            
        except Exception as e:
            results["issues"].append(f"Validation error: {e}")
        
        return results
    
    async def _check_vector_database_consistency(self) -> Dict[str, Any]:
        """Check consistency between database and vector store"""
        results = {
            "mismatches": [],
            "sync_status": {}
        }
        
        try:
            # Check products consistency
            from src.database.repositories.product_repository import ProductRepository
            product_repo = ProductRepository(self.db)
            
            # Get all products from database
            db_products = await product_repo.get_all()
            db_product_ids = {p.sku for p in db_products}
            
            # Get all products from vector store
            try:
                vector_products = await self.vector_store.get_all_points("products")
                vector_product_ids = {p.get("id") for p in vector_products 
                                    if p.get("id") and isinstance(p.get("id"), str)}
            except:
                vector_product_ids = set()
            
            # Find mismatches
            missing_in_vector = db_product_ids - vector_product_ids
            missing_in_database = vector_product_ids - db_product_ids
            
            if missing_in_vector or missing_in_database:
                results["mismatches"].append({
                    "collection": "products",
                    "missing_in_vector": len(missing_in_vector),
                    "missing_in_database": len(missing_in_database),
                    "sample_missing_vector": list(missing_in_vector)[:5],
                    "sample_missing_database": list(missing_in_database)[:5]
                })
            
            # Similar checks for other collections...
            
        except Exception as e:
            results["error"] = str(e)
        
        return results
    
    async def validate_agent_states(self) -> Dict[str, Any]:
        """Validate agent state consistency"""
        logger.info("Validating agent states...")
        
        results = {
            "timestamp": datetime.now().isoformat(),
            "agents": {},
            "state_consistency": {},
            "issues": []
        }
        
        try:
            # This would depend on your agent state implementation
            # Simplified version
            
            # Check for orphaned states (agents that don't exist)
            # Check for inconsistent states
            # Check for stale states
            
            # Placeholder implementation
            results["summary"] = "Agent state validation not fully implemented"
            results["agent_state_status"] = "unknown"
            
        except Exception as e:
            logger.error(f"Agent state validation failed: {e}")
            results["agent_state_status"] = "error"
            results["error"] = str(e)
        
        return results
    
    async def validate_system_consistency(self) -> Dict[str, Any]:
        """Validate overall system consistency"""
        logger.info("Validating system consistency...")
        
        results = {
            "timestamp": datetime.now().isoformat(),
            "component_validations": {},
            "cross_component_checks": {},
            "overall_status": "healthy",
            "issues": []
        }
        
        try:
            # Run all component validations
            db_results = await self.validate_database_integrity()
            vector_results = await self.validate_vector_store()
            agent_results = await self.validate_agent_states()
            
            results["component_validations"] = {
                "database": db_results,
                "vector_store": vector_results,
                "agent_states": agent_results
            }
            
            # Collect all issues
            all_issues = []
            all_issues.extend(db_results.get("issues", []))
            all_issues.extend(vector_results.get("issues", []))
            all_issues.extend(agent_results.get("issues", []))
            
            results["issues"] = all_issues
            
            # Cross-component checks
            cross_checks = await self._perform_cross_component_checks()
            results["cross_component_checks"] = cross_checks
            
            if cross_checks.get("issues"):
                results["issues"].extend(cross_checks["issues"])
            
            # Determine overall status
            component_statuses = [
                db_results.get("integrity_status"),
                vector_results.get("vector_store_status"),
                agent_results.get("agent_state_status")
            ]
            
            if any(status == "unhealthy" for status in component_statuses):
                results["overall_status"] = "unhealthy"
            elif any(status == "warning" for status in component_statuses):
                results["overall_status"] = "warning"
            elif any(status == "error" for status in component_statuses):
                results["overall_status"] = "error"
            elif all(status in ["healthy", "unknown"] for status in component_statuses):
                results["overall_status"] = "healthy"
            
            # Summary
            total_issues = len(results["issues"])
            if total_issues == 0:
                results["summary"] = "All system consistency checks passed"
            else:
                results["summary"] = f"Found {total_issues} issues across the system"
            
        except Exception as e:
            logger.error(f"System consistency validation failed: {e}")
            results["overall_status"] = "error"
            results["error"] = str(e)
        
        return results
    
    async def _perform_cross_component_checks(self) -> Dict[str, Any]:
        """Perform checks that span multiple components"""
        results = {
            "checks": [],
            "issues": []
        }
        
        try:
            # Check 1: Product SKUs consistency
            from src.database.repositories.product_repository import ProductRepository
            product_repo = ProductRepository(self.db)
            
            db_products = await product_repo.get_all()
            db_skus = {p.sku for p in db_products}
            
            # Check inventory references
            inventory_check = self.db.execute("""
                SELECT DISTINCT sku FROM inventory
                WHERE sku NOT IN :skus
            """, {"skus": tuple(db_skus)})
            
            orphaned_inventory = inventory_check.fetchall()
            if orphaned_inventory:
                results["issues"].append(
                    f"Inventory references {len(orphaned_inventory)} "
                    f"SKUs not in products table"
                )
                results["checks"].append({
                    "name": "inventory_sku_consistency",
                    "status": "failed",
                    "details": f"{len(orphaned_inventory)} orphaned SKUs"
                })
            else:
                results["checks"].append({
                    "name": "inventory_sku_consistency",
                    "status": "passed"
                })
            
            # Check 2: Customer order consistency
            order_check = self.db.execute("""
                SELECT DISTINCT customer_id FROM orders
                WHERE customer_id NOT IN (
                    SELECT id FROM customers
                )
            """)
            
            orphaned_orders = order_check.fetchall()
            if orphaned_orders:
                results["issues"].append(
                    f"Orders reference {len(orphaned_orders)} "
                    f"customers not in customers table"
                )
                results["checks"].append({
                    "name": "order_customer_consistency",
                    "status": "failed",
                    "details": f"{len(orphaned_orders)} orphaned customer references"
                })
            else:
                results["checks"].append({
                    "name": "order_customer_consistency",
                    "status": "passed"
                })
            
            # Check 3: Agent state and database consistency
            # This would check if agents in the state store match agents in the database
            
        except Exception as e:
            results["error"] = str(e)
        
        return results
    
    async def run_comprehensive_validation(self) -> Dict[str, Any]:
        """Run comprehensive validation of all system components"""
        logger.info("Starting comprehensive data validation")
        
        results = {
            "timestamp": datetime.now().isoformat(),
            "validation_stages": {},
            "repair_suggestions": [],
            "overall_health": "unknown"
        }
        
        try:
            # Stage 1: Database integrity
            logger.info("Stage 1: Validating database integrity...")
            db_results = await self.validate_database_integrity()
            results["validation_stages"]["database"] = db_results
            
            # Stage 2: Vector store
            logger.info("Stage 2: Validating vector store...")
            vector_results = await self.validate_vector_store()
            results["validation_stages"]["vector_store"] = vector_results
            
            # Stage 3: Agent states
            logger.info("Stage 3: Validating agent states...")
            agent_results = await self.validate_agent_states()
            results["validation_stages"]["agent_states"] = agent_results
            
            # Stage 4: System consistency
            logger.info("Stage 4: Validating system consistency...")
            system_results = await self.validate_system_consistency()
            results["validation_stages"]["system_consistency"] = system_results
            
            # Generate repair suggestions
            repair_suggestions = self._generate_repair_suggestions(results)
            results["repair_suggestions"] = repair_suggestions
            
            # Determine overall health
            overall_status = system_results.get("overall_status", "unknown")
            results["overall_health"] = overall_status
            
            # Summary
            total_issues = sum(
                len(stage.get("issues", []))
                for stage in results["validation_stages"].values()
            )
            
            results["summary"] = {
                "total_issues": total_issues,
                "database_status": db_results.get("integrity_status", "unknown"),
                "vector_store_status": vector_results.get("vector_store_status", "unknown"),
                "agent_state_status": agent_results.get("agent_state_status", "unknown"),
                "system_status": overall_status
            }
            
            logger.info(f"Comprehensive validation completed: {overall_status}")
            
        except Exception as e:
            logger.error(f"Comprehensive validation failed: {e}")
            results["error"] = str(e)
            results["overall_health"] = "error"
        
        return results
    
    def _generate_repair_suggestions(self, results: Dict[str, Any]) -> List[Dict[str, Any]]:
        """Generate suggestions for repairing identified issues"""
        suggestions = []
        
        # Database issues
        db_results = results["validation_stages"].get("database", {})
        db_issues = db_results.get("issues", [])
        
        if db_issues:
            # Group similar issues
            null_issues = [i for i in db_issues if "NULL values" in i]
            fk_issues = [i for i in db_issues if "orphaned records" in i]
            
            if null_issues:
                suggestions.append({
                    "component": "database",
                    "issue": "NULL values in NOT NULL columns",
                    "suggestion": "Run data cleanup script to identify and fix NULL values",
                    "priority": "high" if len(null_issues) > 10 else "medium",
                    "affected_tables": list(set(
                        i.split(":")[0].strip() for i in null_issues
                    ))
                })
            
            if fk_issues:
                suggestions.append({
                    "component": "database",
                    "issue": "Foreign key constraint violations",
                    "suggestion": "Run orphaned record cleanup or data synchronization",
                    "priority": "high",
                    "affected_tables": list(set(
                        i.split(".")[0] for i in fk_issues
                    ))
                })
        
        # Vector store issues
        vector_results = results["validation_stages"].get("vector_store", {})
        vector_issues = vector_results.get("issues", [])
        
        if vector_issues:
            empty_collections = [i for i in vector_issues if "Collection is empty" in i]
            mismatch_issues = [i for i in vector_issues if "mismatch" in i]
            
            if empty_collections:
                suggestions.append({
                    "component": "vector_store",
                    "issue": "Empty vector collections",
                    "suggestion": "Rebuild empty collections from source data",
                    "priority": "medium",
                    "affected_collections": list(set(
                        i.split(":")[0].strip() for i in empty_collections
                    ))
                })
            
            if mismatch_issues:
                suggestions.append({
                    "component": "vector_store",
                    "issue": "Data consistency mismatches",
                    "suggestion": "Run index rebuild and synchronization",
                    "priority": "high",
                    "action": "Run scripts/rebuild_indexes.py"
                })
        
        # Cross-component issues
        system_results = results["validation_stages"].get("system_consistency", {})
        system_issues = system_results.get("issues", [])
        
        if system_issues:
            sku_issues = [i for i in system_issues if "SKUs" in i]
            customer_issues = [i for i in system_issues if "customers" in i]
            
            if sku_issues or customer_issues:
                suggestions.append({
                    "component": "system",
                    "issue": "Cross-component data inconsistency",
                    "suggestion": "Run data synchronization and cleanup procedures",
                    "priority": "high",
                    "actions": [
                        "Review and fix orphaned references",
                        "Run comprehensive data validation regularly"
                    ]
                })
        
        # If no issues found
        if not suggestions and not any([
            db_issues, vector_issues, system_issues
        ]):
            suggestions.append({
                "component": "system",
                "issue": "No issues detected",
                "suggestion": "Continue regular validation and monitoring",
                "priority": "low",
                "action": "Schedule regular validation runs"
            })
        
        return suggestions
    
    def generate_report(self, results: Dict[str, Any]) -> str:
        """Generate a human-readable validation report"""
        report = []
        
        report.append("=" * 70)
        report.append("Beaver's Choice Paper Company - Data Validation Report")
        report.append("=" * 70)
        report.append(f"Timestamp: {results.get('timestamp', 'Unknown')}")
        report.append(f"Overall Health: {results.get('overall_health', 'unknown').upper()}")
        report.append("")
        
        summary = results.get("summary", {})
        if summary:
            report.append("VALIDATION SUMMARY:")
            report.append(f"  Total Issues Found: {summary.get('total_issues', 0)}")
            report.append(f"  Database Status: {summary.get('database_status', 'unknown')}")
            report.append(f"  Vector Store Status: {summary.get('vector_store_status', 'unknown')}")
            report.append(f"  Agent State Status: {summary.get('agent_state_status', 'unknown')}")
            report.append(f"  System Status: {summary.get('system_status', 'unknown')}")
            report.append("")
        
        # Issues by component
        all_issues = []
        for stage_name, stage_results in results.get("validation_stages", {}).items():
            issues = stage_results.get('issues', [])
            if issues:
                all_issues.extend([f"{stage_name}: {issue}" for issue in issues])
        
        if all_issues:
            report.append("ISSUES FOUND:")
            for issue in all_issues[:20]:  # Show first 20 issues
                report.append(f"  • {issue}")
            
            if len(all_issues) > 20:
                report.append(f"  ... and {len(all_issues) - 20} more issues")
            
            report.append("")
        
        # Repair suggestions
        suggestions = results.get("repair_suggestions", [])
        if suggestions:
            report.append("REPAIR SUGGESTIONS:")
            for suggestion in suggestions:
                priority = suggestion.get("priority", "medium")
                priority_symbol = '🔴' if priority == 'high' else '🟡' if priority == 'medium' else '🟢'
                
                report.append(f"  {priority_symbol} {suggestion['component'].upper()}: {suggestion['issue']}")
                report.append(f"     Suggestion: {suggestion['suggestion']}")
                
                if suggestion.get('affected_tables'):
                    report.append(f"     Affected: {', '.join(suggestion['affected_tables'])}")
                
                if suggestion.get('action'):
                    report.append(f"     Action: {suggestion['action']}")
                
                report.append("")
        
        # Overall assessment
        overall_health = results.get("overall_health", "unknown")
        if overall_health == 'healthy':
            report.append("✅ SYSTEM HEALTH: GOOD")
            report.append("   All data validation checks passed successfully.")
        elif overall_health == 'warning':
            report.append("⚠ SYSTEM HEALTH: FAIR")
            report.append("   Some issues found, but system is operational.")
            report.append("   Review suggestions above.")
        elif overall_health == 'unhealthy':
            report.append("🔴 SYSTEM HEALTH: POOR")
            report.append("   Significant issues found that require attention.")
            report.append("   Immediate action recommended.")
        elif overall_health == 'error':
            report.append("❌ SYSTEM HEALTH: ERROR")
            report.append("   Validation process encountered errors.")
            report.append("   Check system logs and configuration.")
        
        report.append("")
        report.append("Note: Run validation regularly to maintain data integrity.")
        
        return "\n".join(report)


async def main():
    """Main validation function"""
    import argparse
    
    parser = argparse.ArgumentParser(
        description="Beaver's Choice Paper Company - Data Validation"
    )
    
    subparsers = parser.add_subparsers(dest="command", help="Command to execute")
    
    # Database validation
    db_parser = subparsers.add_parser("database", help="Validate database integrity")
    
    # Vector store validation
    vector_parser = subparsers.add_parser("vector", help="Validate vector store")
    
    # System validation
    system_parser = subparsers.add_parser("system", help="Validate system consistency")
    
    # Comprehensive validation
    comprehensive_parser = subparsers.add_parser("comprehensive", 
                                               help="Run comprehensive validation")
    
    # Common arguments
    for subparser in [db_parser, vector_parser, system_parser, comprehensive_parser]:
        subparser.add_argument(
            "--output",
            choices=["json", "text", "both"],
            default="text",
            help="Output format"
        )
        subparser.add_argument(
            "--save",
            metavar="FILE",
            help="Save results to file"
        )
    
    args = parser.parse_args()
    
    if not args.command:
        parser.print_help()
        return 1
    
    validator = DataValidator()
    
    try:
        if args.command == "database":
            results = await validator.validate_database_integrity()
            
        elif args.command == "vector":
            results = await validator.validate_vector_store()
            
        elif args.command == "system":
            results = await validator.validate_system_consistency()
            
        elif args.command == "comprehensive":
            results = await validator.run_comprehensive_validation()
        
        # Output results
        if args.output in ["text", "both"]:
            print(validator.generate_report(results))
        
        if args.output in ["json", "both"]:
            print(json.dumps(results, indent=2))
        
        # Save results if requested
        if args.save:
            with open(args.save, 'w') as f:
                json.dump(results, f, indent=2)
            print(f"\nResults saved to: {args.save}")
        
        # Return appropriate exit code
        overall_health = results.get("overall_health", "unknown")
        if overall_health == "unhealthy":
            return 1
        elif overall_health == "warning":
            return 2
        elif overall_health == "error":
            return 3
        else:
            return 0
        
    except Exception as e:
        logger.error(f"Data validation failed: {e}")
        import traceback
        traceback.print_exc()
        return 1


if __name__ == "__main__":
    exit_code = asyncio.run(main())
    sys.exit(exit_code)
