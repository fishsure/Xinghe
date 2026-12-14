"""Translate the AI4AI SFT environment contract to veRL's Hydra CLI.

No dependency source or upstream training script is vendored. The public
release keeps the process-replacing entry point and selected training defaults.
"""
from __future__ import annotations
import json
import os
from pathlib import Path
import re
import sys


def positive(env, name, default):
    value = env.get(name, str(default))
    if not re.fullmatch(r"[1-9][0-9]*", value):
        raise ValueError(f"{name} must be a positive integer")
    return int(value)


def command(env):
    visible = env.get("ASCEND_RT_VISIBLE_DEVICES", "")
    if not re.fullmatch(r"[0-9]+(,[0-9]+)*", visible):
        raise ValueError("Select comma-separated ASCEND_RT_VISIBLE_DEVICES")
    devices = visible.split(",")
    if len(devices) != len(set(devices)):
        raise ValueError("Visible device IDs must be unique")
    workers = positive(env, "NPROC", len(devices))
    if workers != len(devices):
        raise ValueError("NPROC must match the number of visible devices")
    required = {}
    for name in ["MODEL_PATH", "TRAIN_FILE", "OUTPUT_DIR"]:
        if not env.get(name):
            raise ValueError(f"{name} must be supplied by the control service")
        required[name] = env[name]
    strategy = env.get("FSDP_STRATEGY", "fsdp")
    if strategy not in {"fsdp", "fsdp2"}:
        raise ValueError("FSDP_STRATEGY must be fsdp or fsdp2")
    learning_rate = float(env.get("LEARNING_RATE", "1e-5"))
    if not 0 < learning_rate <= 1e-2:
        raise ValueError("Invalid LEARNING_RATE")
    options = {
        "hydra.run.dir": str(Path(required["OUTPUT_DIR"]) / "hydra"),
        "model.path": required["MODEL_PATH"],
        "model.use_remove_padding": False,
        "model.enable_gradient_checkpointing": True,
        "data.train_files": required["TRAIN_FILE"],
        "data.val_files": env.get("VAL_FILE", required["TRAIN_FILE"]),
        "data.train_batch_size": positive(env, "TRAIN_BATCH_SIZE", workers),
        "data.micro_batch_size_per_gpu": 1,
        "data.messages_key": "messages",
        "data.use_dynamic_bsz": False,
        "data.pad_mode": "no_padding",
        "data.max_length": positive(env, "MAX_LENGTH", 1024),
        "data.truncation": "error",
        "data.ignore_input_ids_mismatch": True,
        "data.num_workers": 1,
        "optim.lr": learning_rate,
        "optim.lr_warmup_steps_ratio": 0.03,
        "optim.lr_scheduler_type": "cosine",
        "engine": "fsdp",
        "engine.strategy": strategy,
        "engine.fsdp_size": workers,
        "engine.ulysses_sequence_parallel_size": 1,
        "engine.use_torch_compile": False,
        "engine.offload_policy": True,
        "trainer.default_local_dir": required["OUTPUT_DIR"],
        "trainer.project_name": "ai4ai",
        "trainer.experiment_name": "sft",
        "trainer.logger": ["console"],
        "trainer.total_epochs": positive(env, "TOTAL_EPOCHS", 1),
        "trainer.total_training_steps": positive(env, "TOTAL_STEPS", 1),
        "trainer.save_freq": positive(env, "SAVE_FREQ", 1),
        "trainer.test_freq": -1,
        "trainer.resume_mode": "disable",
        "trainer.n_gpus_per_node": workers,
    }
    return ["torchrun", "--standalone", "--nnodes=1", f"--nproc_per_node={workers}",
            "-m", "verl.trainer.sft_trainer", *[
                key + "=" + json.dumps(value, ensure_ascii=False, separators=(",", ":"))
                for key, value in options.items()]]


def main():
    env = dict(os.environ)
    try:
        argv = command(env)
    except (ValueError, TypeError) as error:
        raise SystemExit(str(error)) from error
    if sys.argv[1:] == ["--print-command"]:
        print(json.dumps(argv, ensure_ascii=False))
        return
    if sys.argv[1:]:
        raise SystemExit("Only --print-command is supported")
    Path(env["OUTPUT_DIR"]).mkdir(parents=True, exist_ok=True)
    env.setdefault("HCCL_CONNECT_TIMEOUT", "1500")
    env.setdefault("HCCL_HOST_SOCKET_PORT_RANGE", "64000-64050")
    env.setdefault("HCCL_NPU_SOCKET_PORT_RANGE", "65000-65050")
    env["TRANSFORMERS_VERBOSITY"] = "error"
    os.execvpe(argv[0], argv, env)


if __name__ == "__main__":
    main()
