"""Tests for Eval-Only Data License fence and $25k Frontier RLVR export bundle."""

from __future__ import annotations

import hashlib
import importlib.util
import json
import subprocess
import sys
import tarfile
from pathlib import Path
from typing import Any

import pytest
from private.scripts.export_rlvr_bundle import (
    FRONTIER_LICENSE_ID,
    PUBLIC_TEASER_SEED,
    _derive_frontier_seeds,
)
from private.scripts.export_rlvr_bundle import (
    main as export_main,
)
from private.scripts.mint_weekly_batch import (
    EVAL_ONLY_LICENSE_ID,
    PACK_SLUGS,
    _derive_batch_seed,
)
from private.scripts.mint_weekly_batch import (
    main as mint_main,
)

REPO_ROOT = Path(__file__).resolve().parent.parent


def _init_bare_and_clone(tmp_path: Path, name: str) -> tuple[Path, Path]:
    bare_repo = tmp_path / f"{name}_remote.git"
    subprocess.run(
        ["git", "init", "--bare", "-b", "main", str(bare_repo)],
        check=True,
        capture_output=True,
    )
    work_repo = tmp_path / f"{name}_worktree"
    subprocess.run(
        ["git", "clone", str(bare_repo), str(work_repo)],
        check=True,
        capture_output=True,
    )
    subprocess.run(
        ["git", "-C", str(work_repo), "config", "user.email", "ci@caltrop.local"],
        check=True,
    )
    subprocess.run(
        ["git", "-C", str(work_repo), "config", "user.name", "Caltrop Bot"],
        check=True,
    )
    subprocess.run(
        ["git", "-C", str(work_repo), "checkout", "-B", "main"],
        check=True,
        capture_output=True,
    )
    (work_repo / "README.md").write_text("# Drops\n", encoding="utf-8")
    subprocess.run(["git", "-C", str(work_repo), "add", "README.md"], check=True)
    subprocess.run(
        ["git", "-C", str(work_repo), "commit", "-m", "init"],
        check=True,
        capture_output=True,
    )
    subprocess.run(
        ["git", "-C", str(work_repo), "push", "-u", "origin", "main"],
        check=True,
        capture_output=True,
    )
    return bare_repo, work_repo


def test_eval_only_license_template_has_fence_and_upgrade_clause() -> None:
    lic_path = REPO_ROOT / "private" / "templates" / "LICENSE-DATA.md"
    assert lic_path.exists()
    content = lic_path.read_text(encoding="utf-8")
    assert EVAL_ONLY_LICENSE_ID in content
    assert "CI/CD" in content
    assert "SFT" in content
    assert "RLVR" in content
    assert "distill" in content.lower()
    assert "kobba-studios" in content
    assert "$25,000" in content


def test_weekly_team_and_lab_drops_ship_license_fence_and_manifest(tmp_path: Path) -> None:
    bare_team, work_team = _init_bare_and_clone(tmp_path, "team")
    rc_team = mint_main(
        [
            "--tier",
            "team",
            "--pack",
            "eu-vat",
            "--count",
            "5",
            "--drop-id",
            "2026-W47",
            "--output-root",
            str(work_team),
            "--subscriber-id",
            "sub_team_fence",
            "--subscriber-seq",
            "7",
            "--push",
        ]
    )
    assert rc_team == 0
    assert (work_team / "LICENSE-DATA.md").exists()

    team_drop = work_team / "team" / "eu-vat" / "2026-W47"
    team_manifest = json.loads((team_drop / "manifest.json").read_text(encoding="utf-8"))
    team_meta = json.loads((team_drop / "drop_meta.json").read_text(encoding="utf-8"))
    for doc in (team_manifest, team_meta):
        assert doc["license"] == EVAL_ONLY_LICENSE_ID
        assert doc["training_prohibited"] is True
        assert doc["license_file"] == "LICENSE-DATA.md"

    team_tree = subprocess.run(
        ["git", "-C", str(bare_team), "ls-tree", "-r", "--name-only", "HEAD"],
        check=True,
        capture_output=True,
        text=True,
    ).stdout.splitlines()
    assert "LICENSE-DATA.md" in team_tree
    assert "team/eu-vat/2026-W47/manifest.json" in team_tree

    bare_lab, work_lab = _init_bare_and_clone(tmp_path, "lab")
    rc_lab = mint_main(
        [
            "--tier",
            "lab",
            "--count",
            "10",
            "--drop-id",
            "2026-W47",
            "--output-root",
            str(work_lab),
            "--subscriber-id",
            "sub_lab_fence",
            "--subscriber-seq",
            "8",
            "--push",
        ]
    )
    assert rc_lab == 0
    assert (work_lab / "LICENSE-DATA.md").exists()

    lab_drop = work_lab / "lab" / "2026-W47"
    lab_manifest = json.loads((lab_drop / "manifest.json").read_text(encoding="utf-8"))
    assert lab_manifest["license"] == EVAL_ONLY_LICENSE_ID
    assert lab_manifest["training_prohibited"] is True
    for slug in PACK_SLUGS:
        p_manifest = json.loads(
            (lab_drop / "packs" / slug / "manifest.json").read_text(encoding="utf-8")
        )
        assert p_manifest["license"] == EVAL_ONLY_LICENSE_ID
        assert p_manifest["training_prohibited"] is True

    lab_tree = subprocess.run(
        ["git", "-C", str(bare_lab), "ls-tree", "-r", "--name-only", "HEAD"],
        check=True,
        capture_output=True,
        text=True,
    ).stdout.splitlines()
    assert "LICENSE-DATA.md" in lab_tree
    assert "lab/2026-W47/manifest.json" in lab_tree


def test_export_rlvr_bundle_disjoint_seeds_and_container_verifier(tmp_path: Path) -> None:
    key = hashlib.sha256(b"frontier-test-master-key").digest()
    key_file = tmp_path / "master.caltrop.key"
    key_file.write_text(key.hex() + "\n", encoding="utf-8")

    out_root = tmp_path / "dist"
    seed_log = tmp_path / "logs" / "frontier_seeds.jsonl"

    rc_acme = export_main(
        [
            "--client",
            "acme_lab",
            "--count",
            "25",
            "--packs",
            "all",
            "--output-root",
            str(out_root),
            "--seed-log",
            str(seed_log),
            "--salt",
            "acme-secret-salt-001",
            "--master-key-file",
            str(key_file),
        ]
    )
    assert rc_acme == 0

    acme_dir = out_root / "frontier_acme_lab"
    assert (acme_dir / "manifest.json").exists()
    assert (acme_dir / "trajectories.jsonl").exists()
    assert (acme_dir / "LICENSE-FRONTIER.md").exists()
    assert (acme_dir / "verifier.py").exists()
    assert (acme_dir / "Dockerfile").exists()

    manifest = json.loads((acme_dir / "manifest.json").read_text(encoding="utf-8"))
    assert manifest["license"] == FRONTIER_LICENSE_ID
    assert manifest["training_prohibited"] is False
    assert manifest["training_permitted"] is True
    assert manifest["rlvr_rights_granted"] is True
    assert manifest["total_count"] == 25
    assert set(manifest["packs"].keys()) == set(PACK_SLUGS)

    raw_traj = (acme_dir / "trajectories.jsonl").read_text(encoding="utf-8")
    traj_lines = [ln for ln in raw_traj.splitlines() if ln]
    assert len(traj_lines) == 25

    # Run exported verifier CLI self-test in subprocess (parallel --workers 2)
    self_test_proc = subprocess.run(
        [
            sys.executable,
            str(acme_dir / "verifier.py"),
            "--bundle",
            str(acme_dir),
            "--self-test",
            "--workers",
            "2",
        ],
        check=False,
        capture_output=True,
        text=True,
    )
    assert self_test_proc.returncode == 0, (
        f"verifier --self-test failed ({self_test_proc.returncode}):\n"
        f"{self_test_proc.stdout}\n{self_test_proc.stderr}"
    )
    summary = json.loads(self_test_proc.stdout)
    assert summary["total"] == 25
    assert summary["passed"] == 25
    assert summary["failures"] == []

    # Import FrontierVerifier directly and verify parallel verify_batch matches sequential
    spec = importlib.util.spec_from_file_location("frontier_verifier", acme_dir / "verifier.py")
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    verifier: Any = mod.FrontierVerifier(acme_dir)
    first_traj = json.loads(traj_lines[0])
    second_traj = json.loads(traj_lines[1])
    bad_items = [
        {
            "scenario_id": first_traj["scenario_id"],
            "pack_id": first_traj["pack_id"],
            "prediction": {"bogus": "invalid"},
        },
        {
            "scenario_id": second_traj["scenario_id"],
            "pack_id": second_traj["pack_id"],
            "prediction": {"bogus": "invalid"},
        },
    ]
    seq_res = verifier.verify_batch(bad_items, workers=1)
    par_res = verifier.verify_batch(bad_items, workers=2)
    assert par_res == seq_res
    bad_res = seq_res[0]
    assert bad_res["reward"] == 0.0
    assert bad_res["passed"] is False
    assert bad_res["hard_fail"] is True

    # Second client export produces completely disjoint seeds and fingerprints
    rc_beta = export_main(
        [
            "--client",
            "beta_lab",
            "--count",
            "10",
            "--packs",
            "all",
            "--output-root",
            str(out_root),
            "--seed-log",
            str(seed_log),
            "--salt",
            "beta-secret-salt-002",
            "--master-key-file",
            str(key_file),
        ]
    )
    assert rc_beta == 0

    log_entries = [
        json.loads(line)
        for line in seed_log.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    assert len(log_entries) == 2
    e_acme, e_beta = log_entries[0], log_entries[1]
    assert e_acme["seed_fingerprint_sha256"] != e_beta["seed_fingerprint_sha256"]
    assert set(e_acme["pack_seed_hashes"].values()).isdisjoint(
        set(e_beta["pack_seed_hashes"].values())
    )

    # Confirm Frontier PRNG integers are disjoint from weekly & public seeds
    _, acme_seeds, _, _ = _derive_frontier_seeds(
        client="acme_lab",
        secret_salt="acme-secret-salt-001",
        master_key=key,
        packs=PACK_SLUGS,
    )
    _, beta_seeds, _, _ = _derive_frontier_seeds(
        client="beta_lab",
        secret_salt="beta-secret-salt-002",
        master_key=key,
        packs=PACK_SLUGS,
    )
    weekly_seeds = {
        _derive_batch_seed("2026-W47", key, tier=t, pack_slug=slug)
        for t in ("team", "lab")
        for slug in PACK_SLUGS
    }
    assert set(acme_seeds.values()).isdisjoint(set(beta_seeds.values()))
    assert set(acme_seeds.values()).isdisjoint(weekly_seeds)
    assert PUBLIC_TEASER_SEED not in set(acme_seeds.values())

    # Reusing the same client + explicit salt MUST fail overlap check
    with pytest.raises(RuntimeError, match="collides"):
        export_main(
            [
                "--client",
                "acme_lab",
                "--count",
                "10",
                "--packs",
                "all",
                "--output-root",
                str(out_root),
                "--seed-log",
                str(seed_log),
                "--salt",
                "acme-secret-salt-001",
                "--master-key-file",
                str(key_file),
                "--allow-overwrite",
            ]
        )


def test_frontier_per_client_repo_release_tarball_and_quarterly_refresh(tmp_path: Path) -> None:
    key = hashlib.sha256(b"frontier-per-client-key").digest()
    key_file = tmp_path / "master.caltrop.key"
    key_file.write_text(key.hex() + "\n", encoding="utf-8")

    bare_remote = tmp_path / "caltrop-frontier-acme_corp.git"
    subprocess.run(
        ["git", "init", "--bare", "-b", "main", str(bare_remote)],
        check=True,
        capture_output=True,
    )

    client_repo = tmp_path / "caltrop-frontier-acme_corp"
    seed_log = tmp_path / "logs" / "frontier_seeds.jsonl"

    # Batch 1: 2027q1 with --per-client-repo --release-tarball --push
    rc_q1 = export_main(
        [
            "--client",
            "acme_corp",
            "--batch-id",
            "2027q1",
            "--count",
            "15",
            "--packs",
            "all",
            "--per-client-repo",
            "--output-root",
            str(client_repo),
            "--remote-url",
            str(bare_remote),
            "--release-tarball",
            "--seed-log",
            str(seed_log),
            "--master-key-file",
            str(key_file),
            "--push",
        ]
    )
    assert rc_q1 == 0

    # Verify local git identity is Kobba Studios bot (never personal identity)
    author_name = subprocess.run(
        ["git", "-C", str(client_repo), "config", "--local", "--get", "user.name"],
        check=True,
        capture_output=True,
        text=True,
    ).stdout.strip()
    author_email = subprocess.run(
        ["git", "-C", str(client_repo), "config", "--local", "--get", "user.email"],
        check=True,
        capture_output=True,
        text=True,
    ).stdout.strip()
    assert author_name == "Kobba Studios"
    assert author_email == "359795068+kobba-studios-dev@users.noreply.github.com"

    # Verify release tarball + SHA256SUMS
    tarball_q1 = client_repo / "releases" / "frontier_acme_corp_2027q1.tar.gz"
    assert tarball_q1.exists()
    bundle_q1 = client_repo / "frontier_acme_corp_2027q1"
    sums_text = (bundle_q1 / "SHA256SUMS").read_text(encoding="utf-8").strip()
    expected_digest = hashlib.sha256(tarball_q1.read_bytes()).hexdigest()
    assert sums_text == f"{expected_digest}  frontier_acme_corp_2027q1.tar.gz"

    manifest_q1 = json.loads((bundle_q1 / "manifest.json").read_text(encoding="utf-8"))
    assert manifest_q1["batch_id"] == "2027q1"
    assert manifest_q1["delivery_mode"] == "release-tarball"
    assert manifest_q1["release_tag"] == "v-2027q1"
    assert manifest_q1["archive_filename"] == "frontier_acme_corp_2027q1.tar.gz"
    assert manifest_q1["archive_sha256"] == expected_digest

    # Verify bare remote contains ONLY lightweight control-plane files (zero heavy payloads)
    remote_files_q1 = subprocess.run(
        ["git", "-C", str(bare_remote), "ls-tree", "-r", "--name-only", "HEAD"],
        check=True,
        capture_output=True,
        text=True,
    ).stdout.splitlines()
    assert "frontier_acme_corp_2027q1/manifest.json" in remote_files_q1
    assert "frontier_acme_corp_2027q1/LICENSE-FRONTIER.md" in remote_files_q1
    assert "frontier_acme_corp_2027q1/verifier.py" in remote_files_q1
    assert "frontier_acme_corp_2027q1/Dockerfile" in remote_files_q1
    assert "frontier_acme_corp_2027q1/README.md" in remote_files_q1
    assert "frontier_acme_corp_2027q1/SHA256SUMS" in remote_files_q1
    assert not any(f.endswith(".tar.gz") for f in remote_files_q1)
    assert not any(f.endswith("trajectories.jsonl") for f in remote_files_q1)
    assert not any("/data/" in f for f in remote_files_q1)

    # Simulate client workflow: fresh clone of bare remote + unpack release tarball + self-test
    client_clone = tmp_path / "client_clone"
    subprocess.run(
        ["git", "clone", str(bare_remote), str(client_clone)],
        check=True,
        capture_output=True,
    )
    clone_bundle = client_clone / "frontier_acme_corp_2027q1"
    assert not (clone_bundle / "trajectories.jsonl").exists()
    with tarfile.open(tarball_q1, "r:gz") as tf:
        tf.extractall(clone_bundle, filter="data")

    # After unpacking, git status in the client clone stays clean thanks to .gitignore
    clone_status = subprocess.run(
        ["git", "-C", str(client_clone), "status", "--porcelain"],
        check=True,
        capture_output=True,
        text=True,
    ).stdout.strip()
    assert clone_status == ""

    self_test_proc = subprocess.run(
        [
            sys.executable,
            str(clone_bundle / "verifier.py"),
            "--bundle",
            str(clone_bundle),
            "--self-test",
            "--workers",
            "2",
        ],
        check=False,
        capture_output=True,
        text=True,
    )
    assert self_test_proc.returncode == 0, self_test_proc.stderr
    summary = json.loads(self_test_proc.stdout)
    assert summary["total"] == 15
    assert summary["passed"] == 15
    assert summary["failures"] == []

    # Batch 2: Quarterly refresh (2027q2) in same per-client repo produces disjoint seeds
    rc_q2 = export_main(
        [
            "--client",
            "acme_corp",
            "--batch-id",
            "2027q2",
            "--count",
            "10",
            "--packs",
            "all",
            "--per-client-repo",
            "--output-root",
            str(client_repo),
            "--remote-url",
            str(bare_remote),
            "--release-tarball",
            "--seed-log",
            str(seed_log),
            "--master-key-file",
            str(key_file),
            "--push",
        ]
    )
    assert rc_q2 == 0
    manifest_q2 = json.loads(
        (client_repo / "frontier_acme_corp_2027q2" / "manifest.json").read_text(encoding="utf-8")
    )
    assert manifest_q2["seed_fingerprint_sha256"] != manifest_q1["seed_fingerprint_sha256"]
    remote_files_q2 = subprocess.run(
        ["git", "-C", str(bare_remote), "ls-tree", "-r", "--name-only", "HEAD"],
        check=True,
        capture_output=True,
        text=True,
    ).stdout.splitlines()
    assert "frontier_acme_corp_2027q1/manifest.json" in remote_files_q2
    assert "frontier_acme_corp_2027q2/manifest.json" in remote_files_q2
    assert not any(f.endswith("trajectories.jsonl") for f in remote_files_q2)

    # Safety guards: --publish-release without --release-tarball & --invite on shared repo
    with pytest.raises(ValueError, match="--publish-release requires --release-tarball"):
        export_main(
            [
                "--client",
                "acme_corp",
                "--count",
                "5",
                "--publish-release",
                "--output-root",
                str(tmp_path / "guard1"),
                "--seed-log",
                str(seed_log),
                "--master-key-file",
                str(key_file),
            ]
        )
    with pytest.raises(ValueError, match="Refusing to invite collaborators"):
        export_main(
            [
                "--client",
                "acme_corp",
                "--count",
                "5",
                "--output-root",
                str(tmp_path / "caltrop-frontier"),
                "--invite",
                "some-github-user",
                "--seed-log",
                str(seed_log),
                "--master-key-file",
                str(key_file),
            ]
        )
