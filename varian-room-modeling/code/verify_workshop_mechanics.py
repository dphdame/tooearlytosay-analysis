#!/usr/bin/env python3
"""Verify pinned upstream summary artifacts and build the results sidecar.

This script is a summary-and-figure reproduction verifier
(`SUMMARY_AND_FIGURE_REPRODUCTION`). It does not re-estimate the underlying
regressions or benchmark calls from raw primary microdata; instead, it verifies
the four bundled upstream summary artifacts in `data/upstream/` against their
pinned immutable upstream identifiers, expected SHA-256 digests, and byte sizes
in `data/upstream/UPSTREAM_MANIFEST.json` (and cross-checks sibling study paths
when present in a full `tooearlytosay-analysis` checkout).

Evidence classification is preserved strictly:
- Checks 1-3 (`regime_shifts`, `fraud_triage`, `ai_complementarity`) are
  `PUBLIC_STUDY_SUMMARY_ARTIFACT` summaries from published empirical and
  demand-model studies.
- Checks 4-5 (`concept_equivalence_audit`, `penalty_separation_audit`) come from
  the 504-call mutated-packet benchmark and are labeled
  `SOFTWARE_TEST_DEMONSTRATION_NOT_EMPIRICAL_WORKSHOP_DATA` throughout.
"""
from __future__ import annotations

import csv
import hashlib
import json
import math
import os
import shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
UPSTREAM = ROOT / "data" / "upstream"
MANIFEST_PATH = UPSTREAM / "UPSTREAM_MANIFEST.json"

PINNED_UPSTREAM_ARTIFACTS: dict[str, dict[str, object]] = {
    "regime_shifts": {
        "upstream_study_id": "tooearlytosay:public-health-spending-regime-shifts:2026-10-27",
        "upstream_article_url": "https://tooearlytosay.com/research/health-policy/public-health-spending-regime-shifts/",
        "upstream_repo_path": "public-health-regime-shifts/data/regime_comparison_summary.csv",
        "bundled_path": "data/upstream/regime_comparison_summary.csv",
        "expected_sha256": "27c428f00299f685561986e0bcc088120fca230eaf21b86b1ea490fcf95f1c46",
        "expected_bytes": 5913,
        "evidence_status": "PUBLIC_STUDY_SUMMARY_ARTIFACT",
    },
    "fraud_triage": {
        "upstream_study_id": "tooearlytosay:medicaid-managed-care-fraud-triage:2026-11-15",
        "upstream_article_url": "https://tooearlytosay.com/research/health-policy/medicaid-managed-care-fraud-triage/",
        "upstream_repo_path": "medicaid-managed-care-fraud-triage/outputs/tables/mcrr_key_numbers.json",
        "bundled_path": "data/upstream/mcrr_key_numbers.json",
        "expected_sha256": "ac274762600dddebd8480edb4f9c73b760bd46e231a109cc35d38143a7534935",
        "expected_bytes": 3220,
        "evidence_status": "PUBLIC_STUDY_SUMMARY_ARTIFACT",
    },
    "ai_complementarity": {
        "upstream_study_id": "tooearlytosay:scale-dependent-complementarity-ai:2026-11-01",
        "upstream_article_url": "https://tooearlytosay.com/research/methodology/scale-dependent-complementarity-ai/",
        "upstream_repo_path": "scale-dependent-complementarity-ai/data/results.json",
        "bundled_path": "data/upstream/scale_dependent_complementarity_results.json",
        "expected_sha256": "4be5c4a3d6a6123be0db4223ef315a418ab9c1b2e54a6cb7282bcf567e4c4e27",
        "expected_bytes": 3760410,
        "evidence_status": "PUBLIC_STUDY_SUMMARY_ARTIFACT",
    },
    "token_scaling_audit": {
        "upstream_study_id": "tooearlytosay:token-scaling-econometric-audit:2026-11-01:SOFTWARE_TEST",
        "upstream_article_url": "https://tooearlytosay.com/research/methodology/token-scaling-econometric-audit/",
        "upstream_repo_path": "token-scaling-econometric-audit/data/results.json",
        "bundled_path": "data/upstream/token_scaling_audit_results.json",
        "expected_sha256": "b1d4542758d09b9754544cbbcf4d5ff0800c611611549dbc976da3aed095db26",
        "expected_bytes": 907756,
        "evidence_status": "SOFTWARE_TEST_DEMONSTRATION_NOT_EMPIRICAL_WORKSHOP_DATA",
    },
}

PH = ROOT / str(PINNED_UPSTREAM_ARTIFACTS["regime_shifts"]["bundled_path"])
MCRR = ROOT / str(PINNED_UPSTREAM_ARTIFACTS["fraud_triage"]["bundled_path"])
AI_LOCAL = ROOT / str(PINNED_UPSTREAM_ARTIFACTS["ai_complementarity"]["bundled_path"])
AUDIT_LOCAL = ROOT / str(PINNED_UPSTREAM_ARTIFACTS["token_scaling_audit"]["bundled_path"])


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def rel_path(path: Path) -> str:
    return path.resolve().relative_to(ROOT.resolve()).as_posix()


def pointer(obj: object, ptr: str) -> object:
    value = obj
    for part in ptr.lstrip("/").split("/"):
        value = value[int(part)] if isinstance(value, list) else value[part]  # type: ignore[index]
    return value


def require_close(label: str, got: float, expected: float, tol: float = 1e-12) -> None:
    if not math.isclose(float(got), expected, abs_tol=tol, rel_tol=0.0):
        raise RuntimeError(f"Source check failed for {label}: {got!r} != {expected!r}")


def verify_pinned_manifest() -> dict[str, dict[str, object]]:
    if not MANIFEST_PATH.exists():
        raise RuntimeError(f"Missing upstream manifest: {rel_path(MANIFEST_PATH)}")
    manifest = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
    if manifest.get("package_scope") != "SUMMARY_AND_FIGURE_REPRODUCTION":
        raise RuntimeError(f"Unexpected package_scope in manifest: {manifest.get('package_scope')!r}")
    artifacts = manifest.get("artifacts", {})
    if set(artifacts.keys()) != set(PINNED_UPSTREAM_ARTIFACTS.keys()):
        raise RuntimeError("Manifest artifact keys do not match pinned upstream artifact table")

    verified_records: dict[str, dict[str, object]] = {}
    for key, pinned in PINNED_UPSTREAM_ARTIFACTS.items():
        entry = artifacts[key]
        for field in (
            "upstream_study_id",
            "upstream_article_url",
            "upstream_repo_path",
            "bundled_path",
            "expected_sha256",
            "expected_bytes",
            "evidence_status",
        ):
            if entry.get(field) != pinned[field]:
                raise RuntimeError(f"Manifest mismatch for {key}.{field}: {entry.get(field)!r} != {pinned[field]!r}")

        bundled_file = ROOT / str(pinned["bundled_path"])
        if not bundled_file.exists():
            raise RuntimeError(f"Missing bundled upstream artifact: {pinned['bundled_path']}")
        actual_bytes = bundled_file.stat().st_size
        if actual_bytes != int(pinned["expected_bytes"]):
            raise RuntimeError(
                f"Byte size mismatch for {pinned['bundled_path']}: {actual_bytes} != {pinned['expected_bytes']}"
            )
        actual_sha = sha256(bundled_file)
        if actual_sha != str(pinned["expected_sha256"]):
            raise RuntimeError(
                f"SHA-256 mismatch for {pinned['bundled_path']}: {actual_sha} != {pinned['expected_sha256']}"
            )

        sibling_file = ROOT.parent / str(pinned["upstream_repo_path"])
        sibling_verified = False
        if sibling_file.exists():
            sibling_sha = sha256(sibling_file)
            if sibling_sha != str(pinned["expected_sha256"]):
                raise RuntimeError(
                    f"Sibling upstream file drifted from pinned SHA-256 for {key}: {sibling_sha} != {pinned['expected_sha256']}"
                )
            sibling_verified = True

        verified_records[key] = {
            "upstream_study_id": pinned["upstream_study_id"],
            "upstream_article_url": pinned["upstream_article_url"],
            "upstream_repo_path": pinned["upstream_repo_path"],
            "path": str(pinned["bundled_path"]),
            "expected_sha256": pinned["expected_sha256"],
            "sha256": actual_sha,
            "sha256_verified": True,
            "byte_size": actual_bytes,
            "sibling_checkout_verified": sibling_verified,
            "evidence_status": pinned["evidence_status"],
        }
    return verified_records


def load_upstream(verified_records: dict[str, dict[str, object]]) -> tuple[dict[str, object], list[dict[str, object]]]:
    with PH.open(encoding="utf-8") as fh:
        rows = list(csv.DictReader(fh))
    selected_rows = {
        "pre_pandemic": next(r for r in rows if r["specification"].startswith("3. ")),
        "emergency_era": next(r for r in rows if r["specification"].startswith("9. ")),
        "pooled": next(r for r in rows if r["specification"].startswith("10. ")),
    }
    expected_regimes = {
        "pooled": {"N": 1163, "counties": "57", "ols_coef": -0.0243049629812522, "ols_se": 0.0297016366200252, "ols_p": 0.4131837201250274},
        "pre_pandemic": {"N": 943, "counties": "57", "ols_coef": -0.2379001839553469, "ols_se": 0.0775988083441089, "ols_p": 0.0021710945645243},
        "emergency_era": {"N": 220, "counties": "57", "ols_coef": 0.2474477443698344, "ols_se": 0.0757152786080914, "ols_p": 0.0010825875286192},
    }
    for name, expected in expected_regimes.items():
        row = selected_rows[name]
        if int(row["N"]) != expected["N"] or row["counties"] != expected["counties"]:
            raise RuntimeError(f"Source check failed for {name} N/counties")
        for key in ("ols_coef", "ols_se", "ols_p"):
            require_close(f"{name} {key}", float(row[key]), float(expected[key]))
    regime = {
        name: {
            k: (int(row[k]) if k == "N" else float(row[k]) if k in {"ols_coef", "ols_se", "ols_p"} else row[k])
            for k in ("N", "counties", "years", "ols_coef", "ols_se", "ols_p", "specification")
        }
        for name, row in selected_rows.items()
    }

    mcrr = json.loads(MCRR.read_text(encoding="utf-8"))
    decomp = {
        "all": {
            "stage1": pointer(mcrr, "/decomp_50_all/cases_per_staff/log_var_share_pct"),
            "stage2": pointer(mcrr, "/decomp_50_all/indict_per_case/log_var_share_pct"),
            "stage3": pointer(mcrr, "/decomp_50_all/conv_per_indict/log_var_share_pct"),
        },
        "fraud_only": {
            "stage1": pointer(mcrr, "/decomp_50_fraud/cases_per_staff/log_var_share_pct"),
            "stage2": pointer(mcrr, "/decomp_50_fraud/indict_per_case/log_var_share_pct"),
            "stage3": pointer(mcrr, "/decomp_50_fraud/conv_per_indict/log_var_share_pct"),
        },
    }
    for key, expected in {"n": 443, "units": 51, "beta": -0.007, "se": 0.311, "p": 0.981}.items():
        got = mcrr["twfe_tot_comp"][key]
        if key in {"n", "units"} and got != expected:
            raise RuntimeError(f"Source check failed for MCRR {key}: {got!r}")
        if key not in {"n", "units"}:
            require_close(f"MCRR {key}", got, expected)
    for family, expected in {"all": (24.6, 75.4, -0.0), "fraud_only": (19.0, 84.2, -3.2)}.items():
        for stage, value in zip(("stage1", "stage2", "stage3"), expected):
            require_close(f"MCRR {family} {stage}", float(decomp[family][stage]), value)

    ai = json.loads(AI_LOCAL.read_text(encoding="utf-8"))
    ai_pointers = {
        "four_choice_interaction": "/nber_table3_authentic/quotable/quarters/2026Q1/interaction_given_both",
        "four_choice_positive_share": "/nber_table3_authentic/quotable/pairs_2026Q1/Anthropic_x_OpenAI/positive_share_given_both",
        "eleven_choice_interaction": "/nber_table3_authentic/method_B/quarters/2026Q1/metrics/interaction_given_both",
        "eleven_choice_positive_share": "/nber_table3_authentic/method_B/pairs_2026Q1/Anthropic_x_OpenAI/metrics/positive_share_given_both",
        "population_interaction": "/nber_table3_authentic/method_B/quarters/2026Q1/metrics/Gamma",
        "eleven_choice_interaction_mcse": "/nber_table3_authentic/method_B/quarters/2026Q1/mcse/interaction_given_both",
        "eleven_choice_positive_share_mcse": "/nber_table3_authentic/method_B/pairs_2026Q1/Anthropic_x_OpenAI/mcse/positive_share_given_both",
    }
    ai_values = {key: float(pointer(ai, ptr)) for key, ptr in ai_pointers.items()}
    for key, expected in {
        "population_interaction": -6.44,
        "four_choice_interaction": 2.545691124121368,
        "four_choice_positive_share": 0.7479415073370393,
        "eleven_choice_interaction": 2.7673299796079474,
        "eleven_choice_positive_share": 0.756314040463711,
        "eleven_choice_interaction_mcse": 0.16033320162375686,
        "eleven_choice_positive_share_mcse": 0.016082107188274488,
    }.items():
        require_close(f"AI {key}", ai_values[key], expected)

    audit = json.loads(AUDIT_LOCAL.read_text(encoding="utf-8"))
    audit_pointers = {
        "literal_single_pass": "/arm_summary/mean_A/delivered_recall/literal_all_terms/macro/mean",
        "literal_four_pass": "/arm_summary/mean_B/delivered_recall/literal_all_terms/macro/mean",
        "concept_single_pass": "/arm_summary/mean_A/delivered_recall/macro/mean",
        "concept_four_pass": "/arm_summary/mean_B/delivered_recall/macro/mean",
        "concept_single_pass_claude": "/arm_summary/A_cl/delivered_recall/macro/mean",
        "concept_single_pass_codex": "/arm_summary/A_cx/delivered_recall/macro/mean",
        "concept_four_pass_claude": "/arm_summary/B_cl/delivered_recall/macro/mean",
        "concept_four_pass_codex": "/arm_summary/B_cx/delivered_recall/macro/mean",
        "literal_single_pass_micro_two_family": "/arm_summary/mean_A/delivered_recall/literal_all_terms/micro/fraction",
        "literal_four_pass_micro_two_family": "/arm_summary/mean_B/delivered_recall/literal_all_terms/micro/fraction",
        "literal_single_pass_micro_claude": "/arm_summary/A_cl/delivered_recall/literal_all_terms/micro/fraction",
        "literal_four_pass_micro_claude": "/arm_summary/B_cl/delivered_recall/literal_all_terms/micro/fraction",
    }
    audit_values = {key: float(pointer(audit, ptr)) for key, ptr in audit_pointers.items()}
    for key, expected in {
        "literal_single_pass": 0.5083333333333333,
        "literal_four_pass": 0.6194444444444446,
        "concept_single_pass": 0.9895833333333334,
        "concept_four_pass": 0.9916666666666667,
        "concept_single_pass_claude": 1.0,
        "concept_single_pass_codex": 0.9791666666666666,
        "concept_four_pass_claude": 1.0,
        "concept_four_pass_codex": 0.9833333333333333,
        "literal_single_pass_micro_two_family": 0.49722222222222223,
        "literal_four_pass_micro_two_family": 0.6,
        "literal_single_pass_micro_claude": 0.5333333333333333,
        "literal_four_pass_micro_claude": 0.6444444444444445,
    }.items():
        require_close(f"audit {key}", audit_values[key], expected)

    penalty_pointers = {
        "w0_codex_slices": "/net_audit_value/weights/0.0/verified_arms/C_cx/mean",
        "w0_same_family": "/net_audit_value/weights/0.0/verified_arms/D_same/mean",
        "w0_cross_family": "/net_audit_value/weights/0.0/verified_arms/D_cross/mean",
        "w0_two_family_mean": "/net_audit_value/weights/0.0/verified_arms/mean_C/mean",
        "w0_claude_slices": "/net_audit_value/weights/0.0/verified_arms/C_cl/mean",
        "w1_codex_slices": "/net_audit_value/weights/1.0/verified_arms/C_cx/mean",
        "w1_same_family": "/net_audit_value/weights/1.0/verified_arms/D_same/mean",
        "w1_cross_family": "/net_audit_value/weights/1.0/verified_arms/D_cross/mean",
        "w1_two_family_mean": "/net_audit_value/weights/1.0/verified_arms/mean_C/mean",
        "w1_claude_slices": "/net_audit_value/weights/1.0/verified_arms/C_cl/mean",
        "w2_codex_slices": "/net_audit_value/weights/2.0/verified_arms/C_cx/mean",
        "w2_same_family": "/net_audit_value/weights/2.0/verified_arms/D_same/mean",
        "w2_cross_family": "/net_audit_value/weights/2.0/verified_arms/D_cross/mean",
        "w2_two_family_mean": "/net_audit_value/weights/2.0/verified_arms/mean_C/mean",
        "w2_claude_slices": "/net_audit_value/weights/2.0/verified_arms/C_cl/mean",
        "claude_sliced_fa_discovery_18": "/arm_summary/C_cl/false_alarms_per_packet/discovery/all_18/mean",
        "claude_sliced_fa_delivered_18": "/arm_summary/C_cl/false_alarms_per_packet/delivered/all_18/mean",
        "claude_sliced_nitpicks_discovery_18": "/arm_summary/C_cl/surface_nitpicks_per_packet/discovery/all_18/mean",
        "claude_sliced_nitpicks_delivered_18": "/arm_summary/C_cl/surface_nitpicks_per_packet/delivered/all_18/mean",
    }
    penalty_values = {key: float(pointer(audit, ptr)) for key, ptr in penalty_pointers.items()}
    expected_penalties = {
        "w0_codex_slices": 43.0 / 15.0,
        "w0_same_family": 43.0 / 15.0,
        "w0_cross_family": 42.0 / 15.0,
        "w0_two_family_mean": 43.0 / 15.0,
        "w0_claude_slices": 43.0 / 15.0,
        "w1_codex_slices": 43.0 / 15.0,
        "w1_same_family": 42.0 / 15.0,
        "w1_cross_family": 40.0 / 15.0,
        "w1_two_family_mean": 39.0 / 15.0,
        "w1_claude_slices": 35.0 / 15.0,
        "w2_codex_slices": 43.0 / 15.0,
        "w2_same_family": 41.0 / 15.0,
        "w2_cross_family": 38.0 / 15.0,
        "w2_two_family_mean": 35.0 / 15.0,
        "w2_claude_slices": 27.0 / 15.0,
        "claude_sliced_fa_discovery_18": 64.0 / 18.0,
        "claude_sliced_fa_delivered_18": 8.0 / 18.0,
        "claude_sliced_nitpicks_discovery_18": 195.0 / 18.0,
        "claude_sliced_nitpicks_delivered_18": 5.0 / 18.0,
    }
    for key, expected in expected_penalties.items():
        require_close(f"penalty {key}", penalty_values[key], expected)

    flawed_packet_false_alarms = {
        "codex_slices": 0.0 / 15.0,
        "same_family": 1.0 / 15.0,
        "cross_family": 2.0 / 15.0,
        "two_family_mean": 4.0 / 15.0,
        "claude_slices": 8.0 / 15.0,
    }
    for arm, fa_rate in flawed_packet_false_alarms.items():
        require_close(
            f"flawed-packet FA identity {arm}",
            penalty_values[f"w0_{arm}"] - penalty_values[f"w1_{arm}"],
            fa_rate,
        )

    sources = [
        {
            **verified_records["regime_shifts"],
            "selected": {"selected_rows": {k: {"csv_specification": v["specification"]} for k, v in regime.items()}},
        },
        {
            **verified_records["fraud_triage"],
            "selected": {"twfe": {"pointer": "/twfe_tot_comp"}, "decomposition": {"pointers": ["/decomp_50_all", "/decomp_50_fraud"]}},
        },
        {
            **verified_records["ai_complementarity"],
            "selected": {k: {"pointer": p, "raw_value": ai_values[k]} for k, p in ai_pointers.items()},
        },
        {
            **verified_records["token_scaling_audit"],
            "selected": {
                **{k: {"pointer": p, "raw_value": audit_values[k]} for k, p in audit_pointers.items()},
                **{k: {"pointer": p, "raw_value": penalty_values[k]} for k, p in penalty_pointers.items()},
            },
        },
    ]
    return {
        "regime_shifts": {
            "evidence_status": "PUBLIC_STUDY_SUMMARY_ARTIFACT",
            **regime,
            "scope_context": {
                "county_count": 57,
                "balanced_crosswalk_alpine_exclusion": "57-county California panel; selected pre-pandemic crosswalk excludes debt service",
            },
        },
        "fraud_triage": {
            "evidence_status": "PUBLIC_STUDY_SUMMARY_ARTIFACT",
            "twfe_total_convictions_per_staff": mcrr["twfe_tot_comp"],
            "variance_decomposition_pct": decomp,
            "scope_context": {
                "state_years": mcrr["twfe_tot_comp"]["n"],
                "state_units": mcrr["twfe_tot_comp"]["units"],
                "decomposition_units": 50,
                "period_label": "2016-2024",
            },
        },
        "ai_complementarity": {
            "evidence_status": "PUBLIC_STUDY_SUMMARY_ARTIFACT",
            "values": ai_values,
        },
        "concept_equivalence_audit": {
            "evidence_status": "SOFTWARE_TEST_DEMONSTRATION_NOT_EMPIRICAL_WORKSHOP_DATA",
            "flawed_evaluation_packets": pointer(audit, "/arm_summary/mean_A/delivered_recall/macro/n"),
            "actual_deterministic_mutations": len(audit["diagnostics"]["per_flaw_detection_counts_by_block"]),
            "values": audit_values,
            "literal_apparent_gain_pp": (audit_values["literal_four_pass"] - audit_values["literal_single_pass"]) * 100,
            "concept_difference_pp": (audit_values["concept_four_pass"] - audit_values["concept_single_pass"]) * 100,
        },
        "penalty_separation_audit": {
            "evidence_status": "SOFTWARE_TEST_DEMONSTRATION_NOT_EMPIRICAL_WORKSHOP_DATA",
            "flawed_packets": 15,
            "planted_mutations": 45,
            "all_packets": 18,
            "values": penalty_values,
            "flawed_packet_false_alarms_per_packet": flawed_packet_false_alarms,
        },
    }, sources


def main() -> int:
    verified_records = verify_pinned_manifest()
    upstream, sources = load_upstream(verified_records)
    penalty = upstream["penalty_separation_audit"]["values"]
    output: dict[str, object] = {
        "schema_version": "varian-room-modeling-summary-v3",
        "package_scope": "SUMMARY_AND_FIGURE_REPRODUCTION",
        "evidence_status": "PUBLIC_STUDY_SUMMARIES_CHECKS_1_TO_3_AND_SOFTWARE_TEST_DEMONSTRATIONS_CHECKS_4_TO_5",
        "upstream_manifest": rel_path(MANIFEST_PATH),
        "upstream": upstream,
        "sources": sources,
        "plotted": [],
    }
    plotted_specs = [
        ("Zero-penalty net value Codex slices", penalty["w0_codex_slices"]),
        ("Zero-penalty net value 2+2 same-family", penalty["w0_same_family"]),
        ("Zero-penalty net value 2+2 cross-family", penalty["w0_cross_family"]),
        ("Zero-penalty net value two-family slice mean", penalty["w0_two_family_mean"]),
        ("Zero-penalty net value Claude slices", penalty["w0_claude_slices"]),
        ("Penalized net value (w=2) Codex slices", penalty["w2_codex_slices"]),
        ("Penalized net value (w=2) 2+2 same-family", penalty["w2_same_family"]),
        ("Penalized net value (w=2) 2+2 cross-family", penalty["w2_cross_family"]),
        ("Penalized net value (w=2) two-family slice mean", penalty["w2_two_family_mean"]),
        ("Penalized net value (w=2) Claude slices", penalty["w2_claude_slices"]),
        ("Regime pooled slope (negative magnitude)", upstream["regime_shifts"]["pooled"]["ols_coef"]),
        ("Regime pre-pandemic slope (negative magnitude)", upstream["regime_shifts"]["pre_pandemic"]["ols_coef"]),
        ("Regime emergency slope", upstream["regime_shifts"]["emergency_era"]["ols_coef"]),
        ("Selection population interaction (negative magnitude)", upstream["ai_complementarity"]["values"]["population_interaction"]),
        ("Selection bundle-buyer interaction", upstream["ai_complementarity"]["values"]["four_choice_interaction"]),
        ("Literal single-pass recall", upstream["concept_equivalence_audit"]["values"]["literal_single_pass"]),
        ("Literal four-pass recall", upstream["concept_equivalence_audit"]["values"]["literal_four_pass"]),
        ("Concept single-pass recall", upstream["concept_equivalence_audit"]["values"]["concept_single_pass"]),
        ("Concept four-pass recall", upstream["concept_equivalence_audit"]["values"]["concept_four_pass"]),
        ("Triage Stage 1", upstream["fraud_triage"]["variance_decomposition_pct"]["all"]["stage1"]),
        ("Triage Stage 2", upstream["fraud_triage"]["variance_decomposition_pct"]["all"]["stage2"]),
        ("Triage Stage 3", upstream["fraud_triage"]["variance_decomposition_pct"]["all"]["stage3"]),
    ]
    for i, (label, value) in enumerate(plotted_specs):
        val = float(value)
        stored_value, signed_value = (abs(val), val) if val < 0 else (val, val)
        output[f"plotted_{i:03d}"] = stored_value
        output["plotted"].append({"label": label, "value": stored_value, "signed_value": signed_value})

    target = ROOT / "data" / "results.json"
    target.write_text(json.dumps(output, indent=2, sort_keys=True) + "\n", encoding="utf-8")

    public_env = os.environ.get("TETS_PUBLIC_IMAGE_DIR")
    default_public = ROOT.parents[1] / "tooearlytosay-work" / "public" / "images" / "methodology" / "varian-room-modeling"
    public_dir = Path(public_env) if public_env else (default_public if default_public.parent.exists() else None)
    if public_dir is not None:
        public_dir.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(target, public_dir / "results.json")

    print(
        f"Verified 4 pinned upstream SHA-256 artifacts via {rel_path(MANIFEST_PATH)} "
        f"and wrote {rel_path(target)} (SUMMARY_AND_FIGURE_REPRODUCTION)."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
