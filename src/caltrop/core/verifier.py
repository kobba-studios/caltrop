"""Deterministic single-process and multi-process RLVR batch verifier."""

from __future__ import annotations

import json
from collections.abc import Sequence
from concurrent.futures import ProcessPoolExecutor
from decimal import Decimal
from pathlib import Path
from typing import Any

from caltrop.core.base import BasePack
from caltrop.core.registry import default_pack_registry
from caltrop.core.schemas import Scenario

_WORKER_VERIFIER: BatchVerifier | None = None


def _init_worker(bundle_root: str) -> None:
    """Initialize a process-local BatchVerifier once per worker process."""
    global _WORKER_VERIFIER
    _WORKER_VERIFIER = BatchVerifier(bundle_root)


def _verify_chunk(chunk: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Verify one chunk of prediction items inside a worker process."""
    if _WORKER_VERIFIER is None:
        raise RuntimeError("Worker BatchVerifier was not initialized")
    return _WORKER_VERIFIER.verify_batch(chunk, workers=1)


class BatchVerifier:
    """Loads a Caltrop RLVR bundle and computes deterministic decimal rewards."""

    def __init__(self, bundle_root: str | Path = ".") -> None:
        self.bundle_root = Path(bundle_root).resolve()
        manifest_path = self.bundle_root / "manifest.json"
        if not manifest_path.exists():
            raise FileNotFoundError(f"Bundle manifest not found: {manifest_path}")

        self.manifest: dict[str, Any] = json.loads(manifest_path.read_text(encoding="utf-8"))
        registry = default_pack_registry
        self._packs: dict[str, BasePack[Any, Any, Any]] = {}
        self._by_pair: dict[
            tuple[str, str], tuple[BasePack[Any, Any, Any], Scenario[Any, Any]]
        ] = {}
        self._by_scenario_id: dict[
            str, list[tuple[BasePack[Any, Any, Any], Scenario[Any, Any]]]
        ] = {}

        packs_meta = self.manifest.get("packs", {})
        for pack_slug, pack_info in packs_meta.items():
            pack = registry.get(pack_slug)
            self._packs[pack_slug] = pack
            dataset_path = self.bundle_root / pack_info["manifest"]
            for scenario in pack.load_scenarios(dataset_path):
                entry = (pack, scenario)
                self._by_pair[(pack_slug, scenario.scenario_id)] = entry
                self._by_scenario_id.setdefault(scenario.scenario_id, []).append(entry)

    def _resolve_entry(
        self,
        scenario_id: str,
        pack_id: str | None = None,
    ) -> tuple[BasePack[Any, Any, Any], Scenario[Any, Any]]:
        if pack_id is not None:
            pair = (pack_id, scenario_id)
            if pair not in self._by_pair:
                raise KeyError(f"Scenario not found for pack={pack_id!r}, id={scenario_id!r}")
            return self._by_pair[pair]

        matches = self._by_scenario_id.get(scenario_id, [])
        if not matches:
            raise KeyError(f"Scenario not found: {scenario_id!r}")
        if len(matches) > 1:
            raise KeyError(f"Ambiguous scenario_id={scenario_id!r}; pass pack_id")
        return matches[0]

    def verify(
        self,
        scenario_id: str,
        prediction: dict[str, Any] | str,
        *,
        pack_id: str | None = None,
    ) -> dict[str, Any]:
        """Grade one prediction and return deterministic reward plus check diagnostics."""
        pack, scenario = self._resolve_entry(scenario_id, pack_id=pack_id)
        try:
            payload: Any = (
                json.loads(prediction, parse_float=Decimal)
                if isinstance(prediction, str)
                else prediction
            )
            if not isinstance(payload, dict):
                raise ValueError("Prediction must deserialize to a JSON object")
            enriched = dict(payload)
            enriched.setdefault("scenario_id", scenario.scenario_id)
            enriched.setdefault("pack_id", scenario.pack_id.value)
            enriched.setdefault("engine_id", scenario.engine_id.value)
            validated = pack.prediction_schema().model_validate(enriched)
        except Exception as exc:
            return {
                "scenario_id": scenario.scenario_id,
                "pack_id": scenario.pack_id.value,
                "engine_id": scenario.engine_id.value,
                "reward": 0.0,
                "score_decimal": "0.0000",
                "passed": False,
                "hard_fail": True,
                "hard_fail_reason": f"schema_validation_error: {exc}",
                "checks": [],
            }

        res = pack.grade(scenario, validated)
        return {
            "scenario_id": res.scenario_id,
            "pack_id": res.pack_id.value,
            "engine_id": res.engine_id.value,
            "reward": float(res.score),
            "score_decimal": str(res.score),
            "passed": res.passed,
            "hard_fail": res.hard_fail,
            "hard_fail_reason": res.hard_fail_reason,
            "checks": [
                {
                    "check_id": chk.check_id,
                    "passed": chk.passed,
                    "weight_decimal": str(chk.weight),
                    "score_decimal": str(chk.score),
                    "message": chk.message,
                }
                for chk in res.checks
            ],
        }

    def verify_batch(
        self,
        items: Sequence[dict[str, Any]],
        *,
        workers: int = 1,
        chunk_size: int | None = None,
    ) -> list[dict[str, Any]]:
        """Verify a batch of {'scenario_id', 'prediction', optional 'pack_id'} items."""
        if workers < 1:
            raise ValueError("workers must be >= 1")
        if not items:
            return []
        if workers == 1 or len(items) == 1:
            return [
                self.verify(
                    str(item["scenario_id"]),
                    item["prediction"],
                    pack_id=item.get("pack_id"),
                )
                for item in items
            ]

        effective_workers = min(workers, len(items))
        resolved_chunk = (
            chunk_size
            if chunk_size is not None and chunk_size >= 1
            else max(1, (len(items) + effective_workers - 1) // effective_workers)
        )
        chunks = [list(items[i : i + resolved_chunk]) for i in range(0, len(items), resolved_chunk)]
        results: list[dict[str, Any]] = []
        with ProcessPoolExecutor(
            max_workers=effective_workers,
            initializer=_init_worker,
            initargs=(str(self.bundle_root),),
        ) as executor:
            for chunk_out in executor.map(_verify_chunk, chunks):
                results.extend(chunk_out)
        return results

    def run_self_test(self, *, workers: int = 1) -> dict[str, Any]:
        """Verify every ground-truth trajectory grades to reward=1.0000 and passed=True."""
        items: list[dict[str, Any]] = []
        for (pack_slug, _sc_id), (pack, scenario) in sorted(self._by_pair.items()):
            pred_cls = pack.prediction_schema()
            gt_obj = json.loads(scenario.ground_truth.model_dump_json())
            gt_obj["scenario_id"] = scenario.scenario_id
            gt_obj["pack_id"] = scenario.pack_id.value
            gt_obj["engine_id"] = scenario.engine_id.value
            allowed = set(pred_cls.model_fields.keys())
            filtered = {k: v for k, v in gt_obj.items() if k in allowed}
            items.append(
                {
                    "scenario_id": scenario.scenario_id,
                    "pack_id": pack_slug,
                    "prediction": filtered,
                }
            )

        outcomes = self.verify_batch(items, workers=workers)
        failures = [
            outcome
            for outcome in outcomes
            if not (outcome["passed"] and outcome["score_decimal"] == "1.0000")
        ]
        return {
            "total": len(outcomes),
            "passed": len(outcomes) - len(failures),
            "failures": failures,
        }
