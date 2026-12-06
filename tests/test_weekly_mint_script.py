"""Tests for private weekly Team/Lab batch minting, public teasers, and bare-repo git push."""

from __future__ import annotations

import json
import subprocess
from pathlib import Path

import pytest
from private.factory.watermark import CanaryWatermarkEngine
from private.scripts.mint_weekly_batch import (
    PACK_SLUGS,
    _resolve_master_key,
    mint_public_teasers,
)
from private.scripts.mint_weekly_batch import main as mint_main
from private.scripts.ssh_git import build_git_push_env, resolve_git_ssh_key
from private.scripts.subscriber_dispatch import SubscriberRegistry, derive_drop_seq
from pydantic import ValidationError

from caltrop.core.schemas import EngineId


def _init_bare_and_clone(tmp_path: Path) -> tuple[Path, Path]:
    bare_repo = tmp_path / "remote.git"
    subprocess.run(["git", "init", "--bare", str(bare_repo)], check=True, capture_output=True)

    drops_repo = tmp_path / "drops_worktree"
    subprocess.run(
        ["git", "clone", str(bare_repo), str(drops_repo)], check=True, capture_output=True
    )
    subprocess.run(
        ["git", "-C", str(drops_repo), "config", "user.email", "ci@caltrop.local"], check=True
    )
    subprocess.run(
        ["git", "-C", str(drops_repo), "config", "user.name", "Caltrop Bot"], check=True
    )
    subprocess.run(
        ["git", "-C", str(drops_repo), "checkout", "-B", "main"], check=True, capture_output=True
    )
    (drops_repo / "README.md").write_text("# Private Drops\n", encoding="utf-8")
    subprocess.run(["git", "-C", str(drops_repo), "add", "README.md"], check=True)
    subprocess.run(
        ["git", "-C", str(drops_repo), "commit", "-m", "init"], check=True, capture_output=True
    )
    subprocess.run(
        ["git", "-C", str(drops_repo), "push", "-u", "origin", "main"],
        check=True,
        capture_output=True,
    )
    return bare_repo, drops_repo


def test_weekly_mint_team_tier_and_git_push(tmp_path: Path) -> None:
    bare_repo, drops_repo = _init_bare_and_clone(tmp_path)

    rc = mint_main(
        [
            "--tier",
            "team",
            "--pack",
            "cre-lease",
            "--count",
            "10",
            "--drop-id",
            "2026-W46",
            "--output-root",
            str(drops_repo),
            "--subscriber-id",
            "sub_team_01",
            "--subscriber-seq",
            "42",
            "--push",
            "--remote",
            "origin",
            "--branch",
            "main",
        ]
    )
    assert rc == 0

    drop_dir = drops_repo / "team" / "cre-lease" / "2026-W46"
    assert (drop_dir / "drop.jsonl").exists()
    meta = json.loads((drop_dir / "drop_meta.json").read_text(encoding="utf-8"))
    assert meta["tier"] == "team"
    assert meta["pack_id"] == "cre-lease"
    assert meta["count"] == 10
    assert meta["watermarked"] is True
    assert "canary_id" in meta

    log = subprocess.run(
        ["git", "-C", str(bare_repo), "log", "--oneline", "main"],
        check=True,
        capture_output=True,
        text=True,
    )
    assert "team/cre-lease" in log.stdout
    assert "2026-W46" in log.stdout


def test_weekly_mint_lab_tier_covers_all_5_packs_and_4_engines(tmp_path: Path) -> None:
    bare_repo, drops_repo = _init_bare_and_clone(tmp_path)

    rc = mint_main(
        [
            "--tier",
            "lab",
            "--count",
            "50",
            "--drop-id",
            "2026-W46",
            "--output-root",
            str(drops_repo),
            "--subscriber-id",
            "sub_lab_99",
            "--subscriber-seq",
            "99",
            "--push",
            "--remote",
            "origin",
            "--branch",
            "main",
        ]
    )
    assert rc == 0

    lab_dir = drops_repo / "lab" / "2026-W46"
    root_meta = json.loads((lab_dir / "drop_meta.json").read_text(encoding="utf-8"))
    assert root_meta["tier"] == "lab"
    assert root_meta["count"] == 50
    assert root_meta["watermarked"] is True
    assert set(root_meta["packs"].keys()) == set(PACK_SLUGS)
    assert set(root_meta["engines"].keys()) == {e.value for e in EngineId}

    for slug in PACK_SLUGS:
        pack_dir = lab_dir / "packs" / slug
        assert (pack_dir / "drop.jsonl").exists()
        assert (pack_dir / "drop_meta.json").exists()

    log = subprocess.run(
        ["git", "-C", str(bare_repo), "log", "--oneline", "main"],
        check=True,
        capture_output=True,
        text=True,
    )
    assert "lab multi-pack batch 2026-W46" in log.stdout


def test_mint_public_teasers_all_5_packs_in_tmp_repo(tmp_path: Path) -> None:
    written = mint_public_teasers(repo_root=tmp_path)
    assert set(written.keys()) == set(PACK_SLUGS)

    for slug, manifest_path in written.items():
        assert manifest_path.exists()
        lines = [ln for ln in manifest_path.read_text(encoding="utf-8").splitlines() if ln.strip()]
        expected_count = 25 if slug == "eu-vat" else 10
        assert len(lines) == expected_count
        meta = json.loads((manifest_path.parent / "drop_meta.json").read_text(encoding="utf-8"))
        assert meta["watermarked"] is False
        assert meta["count"] == expected_count


def test_subscriber_registry_validation_rejects_collisions_and_traversal() -> None:
    with pytest.raises(ValidationError):
        SubscriberRegistry.model_validate(
            {
                "subscribers": [
                    {"subscriber_id": "sub_a", "subscriber_seq": 1, "tier": "lab"},
                    {"subscriber_id": "sub_b", "subscriber_seq": 1, "tier": "lab"},
                ]
            }
        )

    with pytest.raises(ValidationError):
        SubscriberRegistry.model_validate(
            {
                "subscribers": [
                    {"subscriber_id": "../escape", "subscriber_seq": 1, "tier": "lab"},
                ]
            }
        )

    with pytest.raises(ValidationError):
        SubscriberRegistry.model_validate(
            {
                "subscribers": [
                    {"subscriber_id": "sub_team", "subscriber_seq": 2, "tier": "team"},
                ]
            }
        )

    with pytest.raises(ValidationError):
        SubscriberRegistry.model_validate(
            {
                "subscribers": [
                    {
                        "subscriber_id": "sub_lab",
                        "subscriber_seq": 3,
                        "tier": "lab",
                        "pack": "eu-vat",
                    }
                ]
            }
        )

    assert derive_drop_seq("2026-W47") == 47


def test_per_subscriber_dispatch_isolates_repos_watermarks_and_source(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    bare_team = tmp_path / "remote_team.git"
    bare_lab = tmp_path / "remote_lab.git"
    subprocess.run(["git", "init", "--bare", "-b", "main", str(bare_team)], check=True)
    subprocess.run(["git", "init", "--bare", "-b", "main", str(bare_lab)], check=True)

    subs_root = tmp_path / "subscribers"
    subs_file = subs_root / "subscribers.json"
    subs_root.mkdir(parents=True)
    subs_file.write_text(
        json.dumps(
            {
                "subscribers": [
                    {
                        "subscriber_id": "sub_alpha",
                        "subscriber_seq": 11,
                        "tier": "team",
                        "pack": "cre-lease",
                        "count": 4,
                        "active": True,
                        "remote_url": str(bare_team),
                    },
                    {
                        "subscriber_id": "sub_beta",
                        "subscriber_seq": 22,
                        "tier": "lab",
                        "count": 10,
                        "active": True,
                        "remote_url": str(bare_lab),
                    },
                    {
                        "subscriber_id": "sub_paused",
                        "subscriber_seq": 33,
                        "tier": "lab",
                        "count": 5,
                        "active": False,
                    },
                ]
            }
        ),
        encoding="utf-8",
    )

    key_hex = "ab" * 32
    key_file = tmp_path / "master.caltrop.key"
    key_file.write_text(key_hex + "\n", encoding="utf-8")
    monkeypatch.delenv("CALTROP_MASTER_KEY", raising=False)
    monkeypatch.setenv("CALTROP_MASTER_KEY_FILE", str(key_file))
    assert _resolve_master_key() == bytes.fromhex(key_hex)

    rc = mint_main(
        [
            "--subscribers-file",
            str(subs_file),
            "--subscribers-root",
            str(subs_root),
            "--drop-id",
            "2026-W47",
            "--push",
        ]
    )
    assert rc == 0

    assert not (subs_root / "sub_paused").exists()

    engine = CanaryWatermarkEngine(bytes.fromhex(key_hex))
    team_meta = json.loads(
        (subs_root / "sub_alpha" / "team" / "cre-lease" / "2026-W47" / "drop_meta.json").read_text(
            encoding="utf-8"
        )
    )
    lab_meta = json.loads(
        (subs_root / "sub_beta" / "lab" / "2026-W47" / "drop_meta.json").read_text(
            encoding="utf-8"
        )
    )
    assert team_meta["canary_id"] == engine.derive_canary_id("2026-W47", "sub_alpha")
    assert lab_meta["canary_id"] == engine.derive_canary_id("2026-W47", "sub_beta")
    assert team_meta["canary_id"] != lab_meta["canary_id"]

    # Confirm each bare repo has only its own drop and zero generator source files
    team_files = subprocess.run(
        ["git", "-C", str(bare_team), "ls-tree", "-r", "--name-only", "HEAD"],
        check=True,
        capture_output=True,
        text=True,
    ).stdout.splitlines()
    lab_files = subprocess.run(
        ["git", "-C", str(bare_lab), "ls-tree", "-r", "--name-only", "HEAD"],
        check=True,
        capture_output=True,
        text=True,
    ).stdout.splitlines()

    assert any(p.startswith("team/cre-lease/2026-W47/") for p in team_files)
    assert not any("sub_beta" in p or p.startswith("lab/") for p in team_files)
    assert not any("factory" in p or "scripts" in p or "caltrop.key" in p for p in team_files)

    assert any(p.startswith("lab/2026-W47/") for p in lab_files)
    assert not any("sub_alpha" in p or p.startswith("team/") for p in lab_files)
    assert not any("factory" in p or "scripts" in p or "caltrop.key" in p for p in lab_files)


def test_empty_subscribers_manifest_exits_zero(tmp_path: Path) -> None:
    empty_manifest = tmp_path / "subscribers.json"
    empty_manifest.write_text('{"subscribers": []}\n', encoding="utf-8")
    rc = mint_main(
        [
            "--subscribers-file",
            str(empty_manifest),
            "--subscribers-root",
            str(tmp_path / "subscribers"),
        ]
    )
    assert rc == 0


def test_ssh_key_resolution_and_git_push_env(tmp_path: Path) -> None:
    ssh_dir = tmp_path / "ssh"
    ssh_dir.mkdir()

    # Missing both keys -> graceful clear RuntimeError naming both paths
    with pytest.raises(RuntimeError, match="kobba_caltrop-team-eu-vat_ed25519"):
        resolve_git_ssh_key("caltrop-team-eu-vat", ssh_dir=ssh_dir)

    default_key = ssh_dir / "kobba_caltrop_ed25519"
    default_key.write_text("dummy-default-key\n", encoding="utf-8")
    assert resolve_git_ssh_key("caltrop-team-eu-vat", ssh_dir=ssh_dir) == default_key

    per_repo_key = ssh_dir / "kobba_caltrop-team-eu-vat_ed25519"
    per_repo_key.write_text("dummy-repo-key\n", encoding="utf-8")
    assert resolve_git_ssh_key("caltrop-team-eu-vat", ssh_dir=ssh_dir) == per_repo_key
    assert resolve_git_ssh_key("caltrop-lab", ssh_dir=ssh_dir) == default_key

    repo_dir = tmp_path / "caltrop-team-eu-vat"
    subprocess.run(["git", "init", "-b", "main", str(repo_dir)], check=True, capture_output=True)
    subprocess.run(
        [
            "git",
            "-C",
            str(repo_dir),
            "remote",
            "add",
            "origin",
            "git@github.com:kobba-studios/caltrop-team-eu-vat.git",
        ],
        check=True,
    )
    push_env = build_git_push_env(repo_dir, "origin", ssh_dir=ssh_dir)
    assert f"ssh -i {per_repo_key}" in push_env["GIT_SSH_COMMAND"]
    assert "BatchMode=yes" in push_env["GIT_SSH_COMMAND"]
