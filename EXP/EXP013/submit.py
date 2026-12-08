"""Submit the verified CPU notebook output once, without downloading LoRA weights."""
from datetime import datetime
import importlib.util
import json
import os
from pathlib import Path

from kaggle.api.kaggle_api_extended import KaggleApi

HERE = Path(__file__).resolve().parent
REF = "laicxm/exp013-v2-31b-exp011-lora"
COMPETITION = "gemma-4-developer-agent"


def main():
    os.environ.update(HTTP_PROXY="http://127.0.0.1:7897", HTTPS_PROXY="http://127.0.0.1:7897",
                      NO_PROXY="api.kaggle.com,www.kaggle.com,kaggle.com,localhost,127.0.0.1")
    output = HERE / "outputs"

    def save(name, value):
        (output / name).write_text(json.dumps(value, indent=2, default=str) + "\n", encoding="utf-8")

    # An uncertain previous write must be inspected, never retried automatically.
    if (output / "submission-attempt.json").exists():
        raise RuntimeError("Prior submission attempt exists; inspect API submissions before retrying")
    spec = importlib.util.spec_from_file_location("candidate", HERE / "kernel/package_candidate.py")
    candidate = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(candidate)
    report = json.loads((output / "package-v1/package-validation.json").read_text(encoding="utf-8"))
    source_check = json.loads((output / "source-verification.json").read_text(encoding="utf-8"))
    source = (HERE / "kernel/package_candidate.py").read_text(encoding="utf-8")
    import hashlib
    if not source_check["remote_source_matches"] or hashlib.sha256(source.encode()).hexdigest() != source_check["source_lf_sha256"]:
        raise RuntimeError("Packaging source no longer matches verified remote version")
    expected = {n: hashlib.sha256(v).hexdigest() for n, v in candidate.with_adapter(candidate.baseline_files()).items()}
    expected.update({f"adapters/{candidate.ADAPTER}/adapter_config.json": candidate.CONFIG_SHA256,
                     f"adapters/{candidate.ADAPTER}/adapter_model.safetensors": candidate.WEIGHTS_SHA256})
    if report["status"] != "PASS" or report["file_sha256"] != expected or report["finite_tensors"] != 820:
        raise RuntimeError("Cloud archive manifest does not match frozen V2 + final adapter")
    api = KaggleApi()
    api.authenticate()
    status = api.kernels_status(REF).to_dict()
    save("packaging-final-status.json", status)
    if str(status.get("status", "")).upper() != "COMPLETE":
        raise RuntimeError(f"Packaging is not COMPLETE: {status}")
    limits = api.competition_get_submission_limits(COMPETITION).to_dict()
    save("submission-limits.json", limits)
    if limits.get("numAllowedNow", 0) < 1:
        raise RuntimeError("No scoring submission available")
    # Re-pull the exact source immediately before submitting the pinned version.
    remote = output / "remote-source-before-submit"
    api.kernels_pull(REF, str(remote), metadata=True)
    scripts = list(remote.glob("*.py"))
    if len(scripts) != 1 or scripts[0].read_text(encoding="utf-8") != source:
        raise RuntimeError("Remote packaging source drift")
    save("submission-attempt.json", {"kernel": REF, "version": 1, "file_name": "submission.zip",
                                    "archive_sha256": report["archive_sha256"],
                                    "at": datetime.now().astimezone().isoformat()})
    response = api.competition_submit_code(
        "submission.zip", "EXP013 original 0.17 V2, 10m/40 tools/100 turns; EXP011 EASY13 5ep LoRA on root and analyzer",
        competition=COMPETITION, kernel=REF, kernel_version=1, quiet=True).to_dict()
    save("submission-response.json", response)
    print("SUBMITTED", json.dumps(response, default=str), flush=True)
    submissions = [item.to_dict() for item in api.competition_submissions(COMPETITION, page_size=10)]
    save("submissions-after.json", submissions)
    matching = [item for item in submissions if item["ref"] == response["ref"]]
    save("submission-detail.json", matching)
    print("DETAIL", json.dumps(matching, default=str), flush=True)


if __name__ == "__main__":
    main()
