#!/usr/bin/env python3
"""
Beaver's Choice Paper Company - Index Rebuild Script
Rebuilds vector store indexes and optimizes search performance.
"""

import asyncio
import sys
import json
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Any, Optional
import logging

# Add src to path
sys.path.insert(0, str(Path(__file__).parent.parent.parent / "src"))

from src.config.settings import settings
from src.rag.store.vector_store import VectorStore
from src.rag.store.embedding_manager import EmbeddingManager
from src.rag.knowledge.document_loader import DocumentLoader

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)


class IndexRebuilder:
    """Rebuilds and optimizes vector store indexes"""
    
    def __init__(self):
        self.vector_store = VectorStore()
        self.embedding_manager = EmbeddingManager()
        self.document_loader = DocumentLoader()
        
        # Collections to rebuild
        self.collections = [
            "products",
            "customers",
            "policies",
            "market_research",
            "sales_history"
        ]
    
    async def check_index_health(self) -> Dict[str, Any]:
        """Check the health of all vector indexes"""
        logger.info("Checking index health...")
        
        health_report = {
            "timestamp": datetime.now().isoformat(),
            "collections": {},
            "overall_health": "healthy",
            "issues": []
        }
        
        for collection in self.collections:
            try:
                # Check if collection exists
                exists = await self.vector_store.collection_exists(collection)
                
                if not exists:
                    health_report["collections"][collection] = {
                        "exists": False,
                        "health": "missing",
                        "document_count": 0,
                        "issues": ["Collection does not exist"]
                    }
                    health_report["issues"].append(f"Collection missing: {collection}")
                    continue
                
                # Get collection info
                info = await self.vector_store.get_collection_info(collection)
                doc_count = info.get("vectors_count", 0)
                
                # Check document count
                if doc_count == 0:
                    health = "empty"
                    issues = ["Collection is empty"]
                    health_report["issues"].append(f"Collection empty: {collection}")
                elif doc_count < 10:
                    health = "warning"
                    issues = [f"Low document count: {doc_count}"]
                else:
                    health = "healthy"
                    issues = []
                
                # Check vector dimensions
                if info.get("params", {}).get("vectors", {}).get("size"):
                    vector_size = info["params"]["vectors"]["size"]
                    if vector_size != self.embedding_manager.embedding_dimension:
                        health = "warning"
                        issues.append(
                            f"Vector size mismatch: {vector_size} != "
                            f"{self.embedding_manager.embedding_dimension}"
                        )
                
                health_report["collections"][collection] = {
                    "exists": True,
                    "health": health,
                    "document_count": doc_count,
                    "vector_size": vector_size if 'vector_size' in locals() else None,
                    "issues": issues
                }
                
            except Exception as e:
                logger.error(f"Error checking collection {collection}: {e}")
                health_report["collections"][collection] = {
                    "exists": "error",
                    "health": "error",
                    "error": str(e)
                }
                health_report["issues"].append(f"Error checking {collection}: {e}")
        
        # Determine overall health
        error_count = sum(1 for c in health_report["collections"].values() 
                         if c.get("health") in ["error", "missing"])
        warning_count = sum(1 for c in health_report["collections"].values() 
                          if c.get("health") == "warning")
        
        if error_count > 0:
            health_report["overall_health"] = "unhealthy"
        elif warning_count > 0:
            health_report["overall_health"] = "warning"
        
        return health_report
    
    async def backup_collection(self, collection: str, 
                              backup_dir: Path) -> Optional[Path]:
        """Backup a collection before rebuilding"""
        logger.info(f"Backing up collection: {collection}")
        
        try:
            # Create backup directory
            backup_dir.mkdir(parents=True, exist_ok=True)
            
            # Get all points from collection
            points = await self.vector_store.get_all_points(collection)
            
            if not points:
                logger.warning(f"Collection {collection} is empty, nothing to backup")
                return None
            
            # Save to file
            backup_file = backup_dir / f"{collection}_backup_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json"
            
            with open(backup_file, 'w') as f:
                json.dump(points, f, indent=2)
            
            logger.info(f"Backup saved: {backup_file} ({len(points)} points)")
            return backup_file
            
        except Exception as e:
            logger.error(f"Backup failed for {collection}: {e}")
            return None
    
    async def rebuild_collection(self, 
                               collection: str,
                               source_dir: Optional[Path] = None) -> Dict[str, Any]:
        """Rebuild a single collection from source data"""
        logger.info(f"Rebuilding collection: {collection}")
        
        result = {
            "collection": collection,
            "start_time": datetime.now().isoformat(),
            "documents_processed": 0,
            "documents_indexed": 0,
            "errors": []
        }
        
        try:
            # Delete existing collection
            await self.vector_store.delete_collection(collection)
            logger.info(f"Deleted existing collection: {collection}")
            
            # Recreate collection
            await self.vector_store.create_collection(collection)
            logger.info(f"Created new collection: {collection}")
            
            # Load and index documents based on collection type
            documents = []
            
            if collection == "products":
                documents = await self._load_product_documents(source_dir)
            elif collection == "customers":
                documents = await self._load_customer_documents(source_dir)
            elif collection == "policies":
                documents = await self._load_policy_documents(source_dir)
            elif collection == "market_research":
                documents = await self._load_market_documents(source_dir)
            elif collection == "sales_history":
                documents = await self._load_sales_documents(source_dir)
            else:
                logger.warning(f"No document loader for collection: {collection}")
                result["errors"].append(f"No document loader for {collection}")
                return result
            
            result["documents_processed"] = len(documents)
            
            # Index documents
            successful = 0
            for doc in documents:
                try:
                    await self.vector_store.add_document(
                        collection_name=collection,
                        document_id=doc["id"],
                        text=doc["text"],
                        metadata=doc.get("metadata", {})
                    )
                    successful += 1
                    
                    if successful % 10 == 0:
                        logger.info(f"Indexed {successful}/{len(documents)} documents")
                        
                except Exception as e:
                    error_msg = f"Error indexing document {doc.get('id', 'unknown')}: {e}"
                    logger.error(error_msg)
                    result["errors"].append(error_msg)
            
            result["documents_indexed"] = successful
            
            # Optimize collection
            await self.vector_store.optimize_collection(collection)
            logger.info(f"Optimized collection: {collection}")
            
        except Exception as e:
            error_msg = f"Failed to rebuild collection {collection}: {e}"
            logger.error(error_msg)
            result["errors"].append(error_msg)
        
        result["end_time"] = datetime.now().isoformat()
        result["success"] = len(result["errors"]) == 0
        
        duration = datetime.fromisoformat(result["end_time"]) - datetime.fromisoformat(result["start_time"])
        result["duration_seconds"] = duration.total_seconds()
        
        logger.info(f"Rebuild completed for {collection}: "
                   f"{result['documents_indexed']}/{result['documents_processed']} documents, "
                   f"{len(result['errors'])} errors, {duration.total_seconds():.1f}s")
        
        return result
    
    async def _load_product_documents(self, source_dir: Optional[Path]) -> List[Dict]:
        """Load product documents for indexing"""
        logger.info("Loading product documents...")
        
        documents = []
        
        try:
            # Try to load from database
            from src.database.repositories.product_repository import ProductRepository
            from src.database.core.database import get_db
            
            db = next(get_db())
            repo = ProductRepository(db)
            
            products = await repo.get_all()
            
            for product in products:
                doc_text = f"""
                Product: {product.name}
                SKU: {product.sku}
                Category: {product.category}
                Description: {product.description}
                Specifications: {product.specifications if hasattr(product, 'specifications') else 'N/A'}
                Price: ${product.unit_price} per {product.unit_of_measure}
                Minimum Order: {product.minimum_order_quantity}
                Lead Time: {product.lead_time_days} days
                """
                
                documents.append({
                    "id": product.sku,
                    "text": doc_text,
                    "metadata": {
                        "type": "product",
                        "category": product.category,
                        "price": product.unit_price,
                        "sku": product.sku
                    }
                })
            
            logger.info(f"Loaded {len(documents)} product documents from database")
            
        except Exception as e:
            logger.warning(f"Could not load products from database: {e}")
            
            # Fallback: load from files
            if source_dir:
                product_dir = source_dir / "products"
                if product_dir.exists():
                    file_docs = await self.document_loader.load_from_directory(
                        product_dir, 
                        file_patterns=["*.txt", "*.md", "*.json"]
                    )
                    documents.extend(file_docs)
                    logger.info(f"Loaded {len(file_docs)} product documents from files")
        
        return documents
    
    async def _load_customer_documents(self, source_dir: Optional[Path]) -> List[Dict]:
        """Load customer documents for indexing"""
        logger.info("Loading customer documents...")
        
        documents = []
        
        try:
            # Similar pattern for customers
            # Load from database or files
            
            if source_dir:
                customer_dir = source_dir / "customers"
                if customer_dir.exists():
                    file_docs = await self.document_loader.load_from_directory(
                        customer_dir,
                        file_patterns=["*.txt", "*.md", "*.json"]
                    )
                    documents.extend(file_docs)
            
            logger.info(f"Loaded {len(documents)} customer documents")
            
        except Exception as e:
            logger.error(f"Error loading customer documents: {e}")
        
        return documents
    
    async def _load_policy_documents(self, source_dir: Optional[Path]) -> List[Dict]:
        """Load policy documents for indexing"""
        logger.info("Loading policy documents...")
        
        documents = []
        
        try:
            # Load from knowledge base
            policy_dir = Path("data/knowledge_base/policies")
            
            if policy_dir.exists():
                file_docs = await self.document_loader.load_from_directory(
                    policy_dir,
                    file_patterns=["*.txt", "*.md", "*.json"]
                )
                documents.extend(file_docs)
            
            logger.info(f"Loaded {len(documents)} policy documents")
            
        except Exception as e:
            logger.error(f"Error loading policy documents: {e}")
        
        return documents
    
    async def _load_market_documents(self, source_dir: Optional[Path]) -> List[Dict]:
        """Load market research documents for indexing"""
        logger.info("Loading market research documents...")
        
        documents = []
        
        try:
            market_dir = Path("data/knowledge_base/market")
            
            if market_dir.exists():
                file_docs = await self.document_loader.load_from_directory(
                    market_dir,
                    file_patterns=["*.txt", "*.md", "*.json", "*.pdf"]
                )
                documents.extend(file_docs)
            
            logger.info(f"Loaded {len(documents)} market research documents")
            
        except Exception as e:
            logger.error(f"Error loading market documents: {e}")
        
        return documents
    
    async def _load_sales_documents(self, source_dir: Optional[Path]) -> List[Dict]:
        """Load sales history documents for indexing"""
        logger.info("Loading sales history documents...")
        
        documents = []
        
        try:
            # Try to load from database
            from src.database.repositories.order_repository import OrderRepository
            from src.database.core.database import get_db
            
            db = next(get_db())
            repo = OrderRepository(db)
            
            orders = await repo.get_recent_orders(limit=1000)
            
            for order in orders:
                doc_text = f"""
                Order: {order.order_number}
                Customer: {order.customer_code}
                Date: {order.order_date}
                Status: {order.status}
                Total Amount: ${order.total_amount if hasattr(order, 'total_amount') else 'N/A'}
                Priority: {order.priority}
                Notes: {order.notes if hasattr(order, 'notes') else 'N/A'}
                """
                
                documents.append({
                    "id": order.order_number,
                    "text": doc_text,
                    "metadata": {
                        "type": "order",
                        "customer": order.customer_code,
                        "date": order.order_date.isoformat() if hasattr(order.order_date, 'isoformat') else str(order.order_date),
                        "status": order.status,
                        "amount": order.total_amount if hasattr(order, 'total_amount') else 0
                    }
                })
            
            logger.info(f"Loaded {len(documents)} sales history documents from database")
            
        except Exception as e:
            logger.warning(f"Could not load sales history from database: {e}")
        
        return documents
    
    async def optimize_all_collections(self) -> Dict[str, Any]:
        """Optimize all collections for better performance"""
        logger.info("Optimizing all collections...")
        
        results = {
            "timestamp": datetime.now().isoformat(),
            "optimizations": {},
            "performance_improvements": {}
        }
        
        for collection in self.collections:
            try:
                # Check if collection exists
                exists = await self.vector_store.collection_exists(collection)
                if not exists:
                    logger.warning(f"Collection {collection} does not exist, skipping")
                    continue
                
                # Get before stats
                before_info = await self.vector_store.get_collection_info(collection)
                
                # Optimize
                await self.vector_store.optimize_collection(collection)
                
                # Get after stats
                after_info = await self.vector_store.get_collection_info(collection)
                
                results["optimizations"][collection] = {
                    "success": True,
                    "before": before_info,
                    "after": after_info
                }
                
                logger.info(f"Optimized collection: {collection}")
                
            except Exception as e:
                logger.error(f"Failed to optimize {collection}: {e}")
                results["optimizations"][collection] = {
                    "success": False,
                    "error": str(e)
                }
        
        return results
    
    async def run_complete_rebuild(self,
                                  collections: Optional[List[str]] = None,
                                  backup: bool = True,
                                  optimize: bool = True) -> Dict[str, Any]:
        """Run complete index rebuild process"""
        logger.info("Starting complete index rebuild")
        
        collections_to_rebuild = collections or self.collections
        backup_dir = Path("data/backups/index_backups")
        
        results = {
            "timestamp": datetime.now().isoformat(),
            "collections_rebuilt": [],
            "backups_created": [],
            "optimizations_performed": {},
            "errors": []
        }
        
        try:
            # Step 1: Health check
            health = await self.check_index_health()
            results["initial_health"] = health
            
            # Step 2: Create backups
            if backup:
                backup_dir.mkdir(parents=True, exist_ok=True)
                
                for collection in collections_to_rebuild:
                    if health["collections"].get(collection, {}).get("exists"):
                        backup_file = await self.backup_collection(collection, backup_dir)
                        if backup_file:
                            results["backups_created"].append(str(backup_file))
            
            # Step 3: Rebuild collections
            rebuild_tasks = []
            for collection in collections_to_rebuild:
                task = self.rebuild_collection(collection)
                rebuild_tasks.append((collection, asyncio.create_task(task)))
            
            for collection, task in rebuild_tasks:
                try:
                    result = await task
                    results["collections_rebuilt"].append(result)
                except Exception as e:
                    error_msg = f"Rebuild failed for {collection}: {e}"
                    logger.error(error_msg)
                    results["errors"].append(error_msg)
            
            # Step 4: Optimize
            if optimize:
                optimization_results = await self.optimize_all_collections()
                results["optimizations_performed"] = optimization_results["optimizations"]
            
            # Step 5: Final health check
            final_health = await self.check_index_health()
            results["final_health"] = final_health
            
            # Summary
            successful_rebuilds = sum(1 for r in results["collections_rebuilt"] 
                                    if r.get("success", False))
            total_rebuilds = len(results["collections_rebuilt"])
            
            results["summary"] = {
                "collections_targeted": len(collections_to_rebuild),
                "collections_rebuilt": total_rebuilds,
                "successful_rebuilds": successful_rebuilds,
                "failed_rebuilds": total_rebuilds - successful_rebuilds,
                "backups_created": len(results["backups_created"]),
                "total_errors": len(results["errors"])
            }
            
            logger.info(f"Index rebuild completed: {successful_rebuilds}/{total_rebuilds} successful")
            
        except Exception as e:
            error_msg = f"Complete rebuild process failed: {e}"
            logger.error(error_msg)
            results["errors"].append(error_msg)
            results["success"] = False
        else:
            results["success"] = True
        
        return results
    
    def generate_report(self, results: Dict[str, Any]) -> str:
        """Generate a human-readable rebuild report"""
        report = []
        
        report.append("=" * 70)
        report.append("Beaver's Choice Paper Company - Index Rebuild Report")
        report.append("=" * 70)
        report.append(f"Timestamp: {results.get('timestamp', 'Unknown')}")
        report.append("")
        
        summary = results.get("summary", {})
        
        if summary:
            report.append("REBUILD SUMMARY:")
            report.append(f"  Collections targeted: {summary.get('collections_targeted', 0)}")
            report.append(f"  Collections rebuilt: {summary.get('collections_rebuilt', 0)}")
            report.append(f"  Successful rebuilds: {summary.get('successful_rebuilds', 0)}")
            report.append(f"  Failed rebuilds: {summary.get('failed_rebuilds', 0)}")
            report.append(f"  Backups created: {summary.get('backups_created', 0)}")
            report.append("")
        
        # Collection details
        rebuilds = results.get("collections_rebuilt", [])
        if rebuilds:
            report.append("COLLECTION REBUILD DETAILS:")
            for rebuild in rebuilds:
                collection = rebuild.get("collection", "unknown")
                success = rebuild.get("success", False)
                indexed = rebuild.get("documents_indexed", 0)
                processed = rebuild.get('documents_processed', 0)
                duration = rebuild.get('duration_seconds', 0)
                errors = len(rebuild.get('errors', []))
                
                status_symbol = "✓" if success else "✗"
                report.append(f"  {status_symbol} {collection}:")
                report.append(f"    Documents: {indexed}/{processed} indexed")
                report.append(f"    Duration: {duration:.1f}s")
                report.append(f"    Errors: {errors}")
            report.append("")
        
        # Health comparison
        initial_health = results.get("initial_health", {})
        final_health = results.get('final_health', {})
        
        if initial_health and final_health:
            report.append("HEALTH IMPROVEMENT:")
            
            for collection in self.collections:
                initial = initial_health.get('collections', {}).get(collection, {})
                final = final_health.get('collections', {}).get(collection, {})
                
                if initial and final:
                    initial_status = initial.get('health', 'unknown')
                    final_status = final.get('health', 'unknown')
                    
                    if initial_status != final_status:
                        report.append(f"  {collection}: {initial_status} → {final_status}")
                    
                    initial_count = initial.get('document_count', 0)
                    final_count = final.get('document_count', 0)
                    
                    if final_count > initial_count:
                        report.append(f"    Documents: {initial_count} → {final_count} "
                                    f"(+{final_count - initial_count})")
            
            report.append("")
        
        # Errors
        errors = results.get("errors", [])
        if errors:
            report.append("ERRORS:")
            for error in errors[:5]:  # Show first 5 errors
                report.append(f"  • {error}")
            if len(errors) > 5:
                report.append(f"  ... and {len(errors) - 5} more errors")
            report.append("")
        
        # Backups
        backups = results.get("backups_created", [])
        if backups:
            report.append("BACKUPS CREATED:")
            for backup in backups[:3]:
                report.append(f"  • {Path(backup).name}")
            if len(backups) > 3:
                report.append(f"  ... and {len(backups) - 3} more")
            report.append("")
        
        # Final status
        success = results.get("success", False)
        if success:
            report.append("✅ Index rebuild completed successfully")
        else:
            report.append("❌ Index rebuild failed or had errors")
        
        return "\n".join(report)


async def main():
    """Main index rebuild function"""
    import argparse
    
    parser = argparse.ArgumentParser(
        description="Beaver's Choice Paper Company - Index Rebuild"
    )
    
    subparsers = parser.add_subparsers(dest="command", help="Command to execute")
    
    # Health check command
    health_parser = subparsers.add_parser("health", help="Check index health")
    
    # Rebuild command
    rebuild_parser = subparsers.add_parser("rebuild", help="Rebuild indexes")
    rebuild_parser.add_argument(
        "--collections",
        nargs="+",
        choices=["products", "customers", "policies", 
                "market_research", "sales_history", "all"],
        default=["all"],
        help="Collections to rebuild"
    )
    rebuild_parser.add_argument(
        "--no-backup",
        action="store_true",
        help="Skip backup before rebuild"
    )
    rebuild_parser.add_argument(
        "--no-optimize",
        action="store_true",
        help="Skip optimization after rebuild"
    )
    
    # Optimize command
    optimize_parser = subparsers.add_parser("optimize", help="Optimize existing indexes")
    
    # Common arguments
    for subparser in [health_parser, rebuild_parser, optimize_parser]:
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
    
    rebuilder = IndexRebuilder()
    
    try:
        if args.command == "health":
            results = await rebuilder.check_index_health()
            
        elif args.command == "optimize":
            results = await rebuilder.optimize_all_collections()
            
        elif args.command == "rebuild":
            collections = args.collections
            if "all" in collections:
                collections = rebuilder.collections
            
            results = await rebuilder.run_complete_rebuild(
                collections=collections,
                backup=not args.no_backup,
                optimize=not args.no_optimize
            )
        
        # Output results
        if args.output in ["text", "both"]:
            print(rebuilder.generate_report(results))
        
        if args.output in ["json", "both"]:
            print(json.dumps(results, indent=2))
        
        # Save results if requested
        if args.save:
            with open(args.save, 'w') as f:
                json.dump(results, f, indent=2)
            print(f"\nResults saved to: {args.save}")
        
        # Return appropriate exit code
        if args.command == "rebuild":
            success = results.get("success", False)
            return 0 if success else 1
        else:
            return 0
        
    except Exception as e:
        logger.error(f"Index rebuild failed: {e}")
        import traceback
        traceback.print_exc()
        return 1


if __name__ == "__main__":
    exit_code = asyncio.run(main())
    sys.exit(exit_code)
