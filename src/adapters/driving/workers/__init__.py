"""Scale-to-Zero Drain-Until-Empty Worker Entrypoints (`Q-S1P-01` / `Q-S1P-23`)."""

from __future__ import annotations

import importlib
from typing import Any

from src.adapters.driving.workers.ingestion_drain_handlers import (
    OpticalExtractionDrainReport,
    PreemptionSignalTrap,
    QuarantineSasVerificationReport,
    drain_quarantine_sas_verifications_once,
    parse_claim_check_uri,
)

__all__ = [
    "OpticalExtractionDrainReport",
    "PreemptionSignalTrap",
    "QuarantineSasVerificationReport",
    "WorkerDrainReport",
    "drain_fenced_queue_once",
    "drain_optical_extractions_once",
    "drain_quarantine_sas_verifications_once",
    "parse_claim_check_uri",
    "process_single_claimed_job",
    "run_airlocked_canary_job_once",
]

_LAZY_WORKER_EXPORTS: dict[str, str] = {
    "run_airlocked_canary_job_once": "src.adapters.driving.workers.canary_eval_worker",
    "WorkerDrainReport": "src.adapters.driving.workers.catalog_ingestion_worker",
    "drain_fenced_queue_once": "src.adapters.driving.workers.catalog_ingestion_worker",
    "drain_optical_extractions_once": "src.adapters.driving.workers.catalog_ingestion_worker",
    "process_single_claimed_job": "src.adapters.driving.workers.catalog_ingestion_worker",
}


def __getattr__(name: str) -> Any:
    mod_name = _LAZY_WORKER_EXPORTS.get(name)
    if mod_name is not None:
        mod = importlib.import_module(mod_name)
        return getattr(mod, name)
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
