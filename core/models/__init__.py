"""Core domain models for platform resources."""

from core.models.base import (
    CostTags,
    Environment,
    Resource,
    ResourceKind,
    ResourceMetadata,
    ResourceSize,
    ResourceStatus,
    WellArchitectedStatus,
)
from core.models.cluster import ClusterAppliedDefaults, ClusterSpec, KubernetesCluster
from core.models.database import Database, DatabaseAppliedDefaults, DatabaseEngine, DatabaseSpec
from core.models.network import Network, NetworkAppliedDefaults, NetworkSpec, NetworkType
from core.models.storage import (
    Storage,
    StorageAppliedDefaults,
    StorageClass,
    StorageSpec,
    StorageType,
)

__all__ = [
    # Base
    "CostTags",
    "Environment",
    "Resource",
    "ResourceKind",
    "ResourceMetadata",
    "ResourceSize",
    "ResourceStatus",
    "WellArchitectedStatus",
    # Cluster
    "ClusterAppliedDefaults",
    "ClusterSpec",
    "KubernetesCluster",
    # Database
    "Database",
    "DatabaseAppliedDefaults",
    "DatabaseEngine",
    "DatabaseSpec",
    # Network
    "Network",
    "NetworkAppliedDefaults",
    "NetworkSpec",
    "NetworkType",
    # Storage
    "Storage",
    "StorageAppliedDefaults",
    "StorageClass",
    "StorageSpec",
    "StorageType",
]
