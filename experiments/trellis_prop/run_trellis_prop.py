#!/usr/bin/env python3
"""Serve the OpenCode endpoint or run a standalone TRELLIS prop worker."""

from __future__ import annotations

import argparse
from dataclasses import replace
import json
from pathlib import Path
import signal
import sys
import time

entry_dir = Path(__file__).resolve().parent
repo_root = entry_dir.parent.parent
if entry_dir.parent.name == "experiments" and (repo_root / "blender_orchestration").is_dir():
    sys.path.insert(0, str(repo_root))
sys.path.insert(0, str(entry_dir))
from trellis_prop.jobs import JobStore, STOP_WAITING
from trellis_prop.settings import GPU_UUID, Settings


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project", type=Path, default=Path.cwd())
    commands = parser.add_subparsers(dest="command", required=True)
    mcp = commands.add_parser("mcp", help="Serve the stdio MCP tools without loading GPU models")
    mcp.add_argument("--auto-workers", nargs="+", choices=("control", "gpu"), default=(),
                     help="Start these local roles on demand and drain active jobs after OpenCode disconnects")
    worker_args = commands.add_parser("worker", help="Process queued jobs independently of OpenCode")
    worker_args.add_argument("role", choices=("control", "gpu"))
    worker_args.add_argument("--gpu-uuid", help="Use this NVIDIA GPU instead of the project's assigned GPU")
    worker_args.add_argument("--once", action="store_true", help="Attempt one queued phase and exit")
    worker_args.add_argument("--poll-sec", type=float, default=3.0)
    worker_args.add_argument("--managed-fd", type=int, help=argparse.SUPPRESS)
    worker_args.add_argument("--managed-queue", type=Path, help=argparse.SUPPRESS)
    status = commands.add_parser("status", help="Read a durable job status")
    status.add_argument("job_id")
    status.add_argument("--watch", action="store_true", help="Print each changed job status until it finishes or needs help")
    benchmark = commands.add_parser("compare", help="Compare a job with a measured Blender-only baseline")
    benchmark.add_argument("job_id")
    benchmark.add_argument("--baseline", type=Path, required=True)
    benchmark.add_argument("--trellis-opencode-calls", type=int)
    args = parser.parse_args(argv)
    try:
        settings = Settings.load(args.project)
        if args.command == "worker" and args.gpu_uuid is not None:
            if args.role != "gpu" or not GPU_UUID.fullmatch(args.gpu_uuid):
                parser.error("--gpu-uuid requires the gpu worker role and an NVIDIA GPU UUID")
            settings = replace(settings, trellis=replace(settings.trellis, gpu_uuid=args.gpu_uuid, fallback_gpu_uuids=()))
        if args.command == "worker" and args.managed_queue is not None:
            settings = replace(settings, queue=args.managed_queue.resolve())
        store = JobStore(settings)
        if args.command == "mcp":
            if not Path(__file__).with_name("trellis_prop").joinpath("mcp.py").is_file():
                parser.error("Install the control project to serve the OpenCode MCP")
            from trellis_prop.mcp import serve

            serve(store, tuple(dict.fromkeys(args.auto_workers)))
        elif args.command == "worker":
            from trellis_prop.worker import Worker

            if not 0.25 <= args.poll_sec <= 60:
                parser.error("--poll-sec must be between 0.25 and 60")
            blender_wrapper = store.settings.project / ".opencode" / "mcp" / "blender" / "mcp_wrapper.py"
            if args.role == "control" and not blender_wrapper.is_file():
                parser.error("Install the control project with Blender MCP before running its worker")

            def interrupt(signum, frame):
                raise KeyboardInterrupt

            signal.signal(signal.SIGTERM, interrupt)
            worker = Worker(store)
            if args.managed_fd is not None:
                print(f"Starting managed {args.role} worker for {store.root}", flush=True)
                worker.drain(args.role, args.managed_fd, args.poll_sec)
                print(f"Finished processing {store.root}", flush=True)
            elif args.once:
                print(json.dumps({"role": args.role, "processed": worker.tick(args.role)}))
            else:
                print(f"{args.role} worker watching {store.root}", flush=True)
                while True:
                    if not worker.tick(args.role):
                        time.sleep(args.poll_sec)
        elif args.command == "compare":
            from trellis_prop.benchmark import compare

            if args.trellis_opencode_calls is not None and args.trellis_opencode_calls < 0:
                parser.error("--trellis-opencode-calls must be nonnegative")
            result = compare(store.directory(args.job_id) / "job.json", args.baseline, args.trellis_opencode_calls)
            print(json.dumps(result, ensure_ascii=False, indent=2))
        elif args.watch:
            result = store.status(args.job_id)
            print(json.dumps(result, ensure_ascii=False), flush=True)
            while result["status"] not in STOP_WAITING:
                result = store.wait(args.job_id, after=result["revision"])
                if result["changed"]:
                    print(json.dumps(result, ensure_ascii=False), flush=True)
            return 0 if result["status"] == "COMPLETED" else 1
        else:
            print(json.dumps(store.status(args.job_id), ensure_ascii=False, indent=2))
    except KeyboardInterrupt:
        return 130
    except (OSError, ValueError, KeyError) as exc:
        parser.exit(2, f"{exc}\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
