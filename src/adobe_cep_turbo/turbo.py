#!/usr/bin/env python3
"""
Adobe MCP Turbo CLI v3.0 — High-speed local pre-computation, GPU Voiceover Audit,
1-Turn Contact-Sheet Visual QA, and <200ms Live CEP Execution for Adobe Premiere Pro
& Adobe After Effects (2025/2026/2027+) on Windows.

100% Multi-PC Portable across Home PC & Work PC (zero hardcoded usernames).
"""

from __future__ import annotations

import argparse
import concurrent.futures
import csv
import io
import json
import math
import os
import platform
import re
import shutil
import subprocess
import sys
import tempfile
import time
import uuid
from pathlib import Path
from typing import Any

MEDIA_EXTENSIONS = {
    ".mp4", ".mov", ".mxf", ".mkv", ".avi", ".webm", ".m4v", ".mts",
    ".wav", ".mp3", ".aac", ".m4a", ".flac", ".aiff", ".ogg",
    ".png", ".jpg", ".jpeg", ".webp", ".tif", ".tiff", ".psd", ".ai",
}

_DLL_HANDLES: list[Any] = []


def _emit(payload: dict[str, Any], exit_code: int = 0) -> None:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    print(json.dumps(payload, ensure_ascii=False, indent=2))
    sys.exit(exit_code)


def _skills_venv_python() -> Path | None:
    cand = Path.home() / ".gemini" / "skills-venv" / "Scripts" / "python.exe"
    return cand if cand.is_file() else None


def _reexec_in_skills_venv_if_needed() -> None:
    """Seamlessly hop into $HOME/.gemini/skills-venv if current python lacks ML/imaging libs."""
    if os.environ.get("_ADOBE_TURBO_REEXEC") == "1":
        return
    venv_py = _skills_venv_python()
    if not venv_py:
        return
    try:
        if Path(sys.executable).resolve() == venv_py.resolve():
            return
    except Exception:
        return
    env = os.environ.copy()
    env["_ADOBE_TURBO_REEXEC"] = "1"
    proc = subprocess.run([str(venv_py), *sys.argv], env=env, check=False)
    sys.exit(proc.returncode)


def _bind_nvidia_cuda_dlls() -> list[str]:
    """Locate nvidia/*/bin in site-packages & register DLL paths before importing ctranslate2."""
    bound: list[str] = []
    search_roots = [Path(p) for p in sys.path if p]
    venv_py = _skills_venv_python()
    if venv_py:
        sp = venv_py.parent.parent / "Lib" / "site-packages"
        if sp.is_dir() and sp not in search_roots:
            search_roots.insert(0, sp)

    seen: set[str] = set()
    for root in search_roots:
        nv_dir = root / "nvidia"
        if not nv_dir.is_dir():
            continue
        try:
            for sub in os.listdir(nv_dir):
                bin_dir = nv_dir / sub / "bin"
                if bin_dir.is_dir():
                    b_str = str(bin_dir.resolve())
                    if b_str not in seen:
                        seen.add(b_str)
                        bound.append(b_str)
                        if hasattr(os, "add_dll_directory"):
                            try:
                                _DLL_HANDLES.append(os.add_dll_directory(b_str))
                            except OSError:
                                pass
        except OSError:
            continue

    if bound:
        cur_path = os.environ.get("PATH", "")
        os.environ["PATH"] = os.pathsep.join(bound) + os.pathsep + cur_path
    return bound


def _detect_nvidia_gpu() -> str | None:
    nvidia_smi = shutil.which("nvidia-smi")
    if not nvidia_smi:
        return None
    try:
        proc = subprocess.run(
            [nvidia_smi, "--query-gpu=name", "--format=csv,noheader"],
            capture_output=True,
            text=True,
            timeout=3,
            check=False,
        )
        name = (proc.stdout or "").strip().splitlines()
        return name[0].strip() if proc.returncode == 0 and name else None
    except Exception:
        return None


def _install_packages_into_python(py_exe: Path, packages: list[str]) -> tuple[bool, str]:
    """Portable package installer supporting uv-managed skills-venv (no pip) and standard pip."""
    uv_bin = shutil.which("uv")
    if uv_bin:
        proc = subprocess.run(
            [uv_bin, "pip", "install", "--python", str(py_exe), *packages],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            check=False,
        )
        if proc.returncode == 0:
            return True, "uv"

    # Fallback: ensurepip -> pip
    subprocess.run([str(py_exe), "-m", "ensurepip", "--upgrade"], capture_output=True, check=False)
    proc2 = subprocess.run(
        [str(py_exe), "-m", "pip", "install", *packages],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=False,
    )
    return (proc2.returncode == 0), (proc2.stderr[-400:] if proc2.returncode != 0 else "pip")


def _ensure_local_pc_env(force: bool = False) -> dict[str, Any]:
    """Multi-PC self-healing bootstrapper (runs on both Home PC & Work PC)."""
    pc_name = platform.node() or os.environ.get("COMPUTERNAME", "PC")
    local_cache = Path(os.environ.get("LOCALAPPDATA", tempfile.gettempdir())) / "adobe-turbo"
    local_cache.mkdir(parents=True, exist_ok=True)
    stamp_file = local_cache / f"env_ready_{pc_name}.json"

    target_py = _skills_venv_python() or Path(sys.executable)
    gpu_name = _detect_nvidia_gpu()
    bound_dlls = _bind_nvidia_cuda_dlls()

    if stamp_file.is_file() and not force:
        try:
            cached = json.loads(stamp_file.read_text(encoding="utf-8"))
            if cached.get("ok") and (not gpu_name or bound_dlls):
                cached["from_cache"] = True
                cached["bound_dll_dirs"] = bound_dlls
                return cached
        except Exception:
            pass

    needed: list[str] = []
    import importlib.util
    for mod, pkg in [
        ("faster_whisper", "faster-whisper"),
        ("PIL", "Pillow"),
        ("cv2", "opencv-python-headless"),
        ("numpy", "numpy"),
    ]:
        if importlib.util.find_spec(mod) is None:
            needed.append(pkg)

    has_cublas = any("cublas" in d.lower() for d in bound_dlls)
    has_cudnn = any("cudnn" in d.lower() for d in bound_dlls)
    if gpu_name and (not has_cublas or not has_cudnn):
        needed.extend(["nvidia-cublas-cu12", "nvidia-cudnn-cu12"])

    installed_now: list[str] = []
    installer_note = "already-installed"
    if needed:
        ok_inst, installer_note = _install_packages_into_python(target_py, needed)
        if ok_inst:
            installed_now = needed
            bound_dlls = _bind_nvidia_cuda_dlls()

    cuda_count = 0
    try:
        import ctranslate2
        cuda_count = ctranslate2.get_cuda_device_count()
    except Exception:
        pass

    info = {
        "ok": True,
        "pc_name": pc_name,
        "python": str(target_py),
        "gpu_detected": gpu_name,
        "cuda_device_count": cuda_count,
        "bound_dll_dirs": bound_dlls,
        "installed_now": installed_now,
        "installer": installer_note,
        "timestamp": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
    }
    try:
        stamp_file.write_text(json.dumps(info, ensure_ascii=False, indent=2), encoding="utf-8")
    except OSError:
        pass
    return info


def _get_running_processes() -> dict[str, list[int]]:
    """Fast (<60ms) process check on Windows via tasklist."""
    targets = {"AfterFX.exe": [], "Adobe Premiere Pro.exe": []}
    if os.name != "nt":
        return targets
    for exe in list(targets.keys()):
        try:
            proc = subprocess.run(
                ["tasklist", "/FI", f"IMAGENAME eq {exe}", "/FO", "CSV", "/NH"],
                capture_output=True,
                text=True,
                timeout=3,
                check=False,
            )
            for row in csv.reader(io.StringIO(proc.stdout.strip())):
                if len(row) >= 2 and row[0].lower() == exe.lower():
                    try:
                        targets[exe].append(int(row[1]))
                    except ValueError:
                        pass
        except Exception:
            pass
    return targets


def _get_running_exe_path(exe_name: str) -> str | None:
    if os.name != "nt":
        return None
    proc_stem = Path(exe_name).stem
    try:
        proc = subprocess.run(
            [
                "powershell",
                "-NoProfile",
                "-Command",
                f"(Get-Process -Name '{proc_stem}' -ErrorAction SilentlyContinue | Select-Object -First 1).Path",
            ],
            capture_output=True,
            text=True,
            timeout=3,
            check=False,
        )
        candidate = proc.stdout.strip()
        if candidate and Path(candidate).is_file():
            return candidate
    except Exception:
        pass
    return None


def _discover_adobe_binaries() -> dict[str, Any]:
    adobe_root = Path(os.environ.get("ProgramFiles", r"C:\Program Files")) / "Adobe"
    ae_versions: list[dict[str, str]] = []
    pr_versions: list[dict[str, str]] = []

    if adobe_root.is_dir():
        dirs = sorted(adobe_root.iterdir(), key=lambda p: p.name, reverse=True)
        for d in dirs:
            if not d.is_dir():
                continue
            if d.name.startswith("Adobe After Effects"):
                fx = d / "Support Files" / "AfterFX.exe"
                aer = d / "Support Files" / "aerender.exe"
                if fx.is_file() or aer.is_file():
                    ae_versions.append({
                        "version_dir": d.name,
                        "afterfx_exe": str(fx) if fx.is_file() else "",
                        "aerender_exe": str(aer) if aer.is_file() else "",
                    })
            elif d.name.startswith("Adobe Premiere Pro"):
                pr = d / "Adobe Premiere Pro.exe"
                if pr.is_file():
                    pr_versions.append({
                        "version_dir": d.name,
                        "premiere_exe": str(pr),
                    })

    return {"after_effects": ae_versions, "premiere_pro": pr_versions}


def _inspect_ae_windows(ae_pids: list[int]) -> bool:
    if os.name != "nt" or not ae_pids:
        return False
    try:
        import ctypes
        u32 = ctypes.windll.user32
        pid_set = set(ae_pids)
        found = [False]
        WNDENUMPROC = ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p)

        def _cb(hwnd: int, _lparam: int) -> bool:
            pid = ctypes.c_ulong()
            u32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
            if pid.value in pid_set and u32.IsWindowVisible(hwnd):
                buf = ctypes.create_unicode_buffer(256)
                u32.GetWindowTextW(hwnd, buf, 256)
                if buf.value.strip():
                    found[0] = True
                    return False
            return True

        u32.EnumWindows(WNDENUMPROC(_cb), 0)
        return found[0]
    except Exception:
        return False


def _ae_cep_bridge_status() -> dict[str, Any]:
    bridge_dir = Path(os.environ.get("AFTER_EFFECTS_MCP_TEMP_DIR", str(Path(tempfile.gettempdir()) / "after-effects-mcp-bridge")))
    hb_file = bridge_dir / "bridge-heartbeat.json"
    info: dict[str, Any] = {
        "bridge_dir": str(bridge_dir),
        "heartbeat_file": str(hb_file),
        "running": False,
        "age_sec": None,
    }
    if hb_file.is_file():
        try:
            age = round(max(0.0, time.time() - hb_file.stat().st_mtime), 2)
            hb = json.loads(hb_file.read_text(encoding="utf-8", errors="replace"))
            info["age_sec"] = age
            info["running"] = (hb.get("state") == "running" and age < 6.0)
        except Exception:
            pass
    return info


def cmd_doctor(_args: argparse.Namespace) -> None:
    t0 = time.perf_counter()
    running = _get_running_processes()
    binaries = _discover_adobe_binaries()
    ae_has_ui = _inspect_ae_windows(running["AfterFX.exe"])
    ae_cep = _ae_cep_bridge_status()
    gpu_name = _detect_nvidia_gpu()
    bound_dlls = _bind_nvidia_cuda_dlls()

    appdata = Path(os.environ.get("APPDATA", str(Path.home() / "AppData" / "Roaming")))
    localappdata = Path(os.environ.get("LOCALAPPDATA", str(Path.home() / "AppData" / "Local")))
    temp_dir = Path(tempfile.gettempdir())

    pr_cep = appdata / "Adobe" / "CEP" / "extensions" / "MCPBridgeCEP"
    pr_temp = Path(os.environ.get("PREMIERE_TEMP_DIR", str(temp_dir / "premiere-mcp-bridge")))
    ae_doc_bridge = Path.home() / "Documents" / "ae-mcp-bridge"
    ae_local_bridge = localappdata / "ae-mcp-bridge"

    elapsed_ms = round((time.perf_counter() - t0) * 1000, 1)
    _emit({
        "ok": True,
        "version": "3.0",
        "elapsed_ms": elapsed_ms,
        "running_processes": {
            "premiere_pro_running": bool(running["Adobe Premiere Pro.exe"]),
            "premiere_pro_pids": running["Adobe Premiere Pro.exe"],
            "after_effects_running": bool(running["AfterFX.exe"]),
            "after_effects_pids": running["AfterFX.exe"],
            "after_effects_has_visible_ui": ae_has_ui or ae_cep["running"],
        },
        "gpu_acceleration": {
            "gpu_name": gpu_name,
            "cuda_dlls_ready": bool(bound_dlls),
            "skills_venv_python": str(_skills_venv_python() or ""),
        },
        "installed_binaries": binaries,
        "bridges": {
            "premiere_cep_installed": pr_cep.is_dir(),
            "premiere_temp_dir": str(pr_temp),
            "premiere_temp_exists": pr_temp.is_dir(),
            "ae_cep_live_bridge": ae_cep,
            "ae_documents_bridge_dir": str(ae_doc_bridge),
            "ae_documents_bridge_exists": ae_doc_bridge.is_dir(),
            "ae_localappdata_bridge_exists": ae_local_bridge.is_dir(),
        },
        "media_cli": {
            "ffmpeg": shutil.which("ffmpeg"),
            "ffprobe": shutil.which("ffprobe"),
        },
    })


def cmd_ensure_env(args: argparse.Namespace) -> None:
    _reexec_in_skills_venv_if_needed()
    res = _ensure_local_pc_env(force=bool(args.force))
    if args.quiet:
        sys.exit(0 if res.get("ok") else 1)
    _emit(res, 0 if res.get("ok") else 1)


def _parse_fps(rate_str: str) -> float:
    if not rate_str or rate_str == "0/0":
        return 0.0
    if "/" in rate_str:
        num, den = rate_str.split("/", 1)
        try:
            d = float(den)
            return round(float(num) / d, 4) if d else 0.0
        except ValueError:
            return 0.0
    try:
        return round(float(rate_str), 4)
    except ValueError:
        return 0.0


def _probe_single_file(file_path: Path, ffprobe_bin: str) -> dict[str, Any]:
    try:
        proc = subprocess.run(
            [
                ffprobe_bin,
                "-v", "quiet",
                "-print_format", "json",
                "-show_format",
                "-show_streams",
                str(file_path),
            ],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=15,
            check=False,
        )
        data = json.loads(proc.stdout or "{}")
        fmt = data.get("format", {})
        streams = data.get("streams", [])
        v_stream = next((s for s in streams if s.get("codec_type") == "video"), None)
        a_stream = next((s for s in streams if s.get("codec_type") == "audio"), None)

        duration = float(fmt.get("duration") or (v_stream or {}).get("duration") or (a_stream or {}).get("duration") or 0.0)
        return {
            "ok": True,
            "name": file_path.name,
            "path": str(file_path.resolve()),
            "duration_seconds": round(duration, 4),
            "width": int(v_stream["width"]) if v_stream and "width" in v_stream else None,
            "height": int(v_stream["height"]) if v_stream and "height" in v_stream else None,
            "fps": _parse_fps(v_stream.get("avg_frame_rate") or v_stream.get("r_frame_rate", "")) if v_stream else None,
            "video_codec": v_stream.get("codec_name") if v_stream else None,
            "has_audio": a_stream is not None,
            "audio_codec": a_stream.get("codec_name") if a_stream else None,
            "sample_rate": int(a_stream["sample_rate"]) if a_stream and "sample_rate" in a_stream else None,
        }
    except Exception as exc:
        return {
            "ok": False,
            "name": file_path.name,
            "path": str(file_path),
            "error": str(exc),
        }


def cmd_probe_batch(args: argparse.Namespace) -> None:
    ffprobe_bin = shutil.which("ffprobe")
    if not ffprobe_bin:
        _emit({"ok": False, "error": "ffprobe not found on PATH"}, 1)

    t0 = time.perf_counter()
    files: list[Path] = []
    for raw in args.paths:
        p = Path(raw).expanduser()
        if p.is_file():
            files.append(p)
        elif p.is_dir():
            for child in sorted(p.iterdir()):
                if child.is_file() and child.suffix.lower() in MEDIA_EXTENSIONS:
                    files.append(child)

    if not files:
        _emit({"ok": False, "error": "No matching media files found in given paths."}, 1)

    with concurrent.futures.ThreadPoolExecutor(max_workers=min(8, len(files))) as pool:
        results = list(pool.map(lambda f: _probe_single_file(f, ffprobe_bin), files))

    cursor = float(args.start_seconds)
    placements: list[dict[str, Any]] = []
    for item in results:
        if not item.get("ok"):
            continue
        dur = item.get("duration_seconds") or args.still_duration
        if dur <= 0:
            dur = args.still_duration
        placements.append({
            "item_id": item["name"],
            "track_index": args.video_track,
            "audio_track_index": args.audio_track,
            "start_seconds": round(cursor, 4),
        })
        cursor += dur

    batch_chunks = [
        {"clips": placements[i : i + 32]}
        for i in range(0, len(placements), 32)
    ]

    _emit({
        "ok": True,
        "elapsed_ms": round((time.perf_counter() - t0) * 1000, 1),
        "file_count": len(results),
        "total_duration_seconds": round(cursor - float(args.start_seconds), 4),
        "files": results,
        "premiere_add_to_timeline_batch_chunks": batch_chunks,
    })


def cmd_silence_ranges(args: argparse.Namespace) -> None:
    ffmpeg_bin = shutil.which("ffmpeg")
    if not ffmpeg_bin:
        _emit({"ok": False, "error": "ffmpeg not found on PATH"}, 1)

    media_path = Path(args.input).expanduser()
    if not media_path.is_file():
        _emit({"ok": False, "error": f"File not found: {media_path}"}, 1)

    t0 = time.perf_counter()
    filter_expr = f"silencedetect=noise={args.noise_db}dB:d={args.min_dur}"
    proc = subprocess.run(
        [
            ffmpeg_bin,
            "-hide_banner",
            "-nostats",
            "-i", str(media_path),
            "-af", filter_expr,
            "-f", "null",
            "-",
        ],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=False,
    )

    starts = [float(m) for m in re.findall(r"silence_start:\s*([0-9.]+)", proc.stderr)]
    ends = [float(m) for m in re.findall(r"silence_end:\s*([0-9.]+)", proc.stderr)]

    fps = int(round(args.fps))
    pad = float(args.pad)
    offset = float(args.timeline_offset)

    ranges: list[dict[str, float]] = []
    for s_raw, e_raw in zip(starts, ends):
        s_padded = s_raw + pad + offset
        e_padded = e_raw - pad + offset
        s_snapped = math.ceil(s_padded * fps) / fps
        e_snapped = math.floor(e_padded * fps) / fps
        if e_snapped - s_snapped >= (2.0 / fps):
            if ranges and s_snapped <= ranges[-1]["end"]:
                s_snapped = round(ranges[-1]["end"] + (1.0 / fps), 6)
            if e_snapped > s_snapped:
                ranges.append({
                    "start": round(s_snapped, 6),
                    "end": round(e_snapped, 6),
                })

    total_removed = sum(r["end"] - r["start"] for r in ranges)

    chunks_latest_first: list[dict[str, Any]] = []
    for i in range(len(ranges), 0, -50):
        chunk = ranges[max(0, i - 50) : i]
        chunks_latest_first.append({
            "ranges": chunk,
            "scope": "sync_locked",
            "range_content": "delete",
            "batch_size": 32,
            "dry_run": True,
        })

    _emit({
        "ok": True,
        "elapsed_ms": round((time.perf_counter() - t0) * 1000, 1),
        "input": str(media_path.resolve()),
        "fps_snapped": fps,
        "silence_count": len(ranges),
        "estimated_seconds_removed": round(total_removed, 3),
        "execution_note": "Run chunks in the emitted order (latest-to-earliest if >50 ranges): first with dry_run=true to obtain confirmation_token, then with dry_run=false and confirmation_token.",
        "premiere_ripple_remove_payloads": chunks_latest_first,
    })


def cmd_ae_bridge_call(args: argparse.Namespace) -> None:
    bridge_dir = Path(os.environ.get("AE_MCP_BRIDGE_DIR", str(Path.home() / "Documents" / "ae-mcp-bridge")))
    bridge_dir.mkdir(parents=True, exist_ok=True)
    cmd_file = bridge_dir / "ae_command.json"
    res_file = bridge_dir / "ae_mcp_result.json"

    try:
        parsed_args = json.loads(args.args_json) if args.args_json else {}
    except json.JSONDecodeError as exc:
        _emit({"ok": False, "error": f"Invalid --args-json: {exc}"}, 1)

    t0 = time.perf_counter()
    res_file.write_text(json.dumps({"status": "waiting", "timestamp": time.time()}), encoding="utf-8")
    baseline_mtime = res_file.stat().st_mtime_ns

    cmd_payload = {
        "command": args.command,
        "args": parsed_args,
        "timestamp": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "status": "pending",
    }
    cmd_file.write_text(json.dumps(cmd_payload, ensure_ascii=False, indent=2), encoding="utf-8")

    deadline = time.perf_counter() + float(args.timeout)
    while time.perf_counter() < deadline:
        time.sleep(0.04)
        if not res_file.exists():
            continue
        try:
            stat = res_file.stat()
            if stat.st_mtime_ns <= baseline_mtime or stat.st_size == 0:
                continue
            raw = res_file.read_text(encoding="utf-8", errors="replace").strip()
            if not raw:
                continue
            parsed = json.loads(raw)
            if parsed.get("status") == "waiting":
                continue
            _emit({
                "ok": parsed.get("status") != "error",
                "elapsed_ms": round((time.perf_counter() - t0) * 1000, 1),
                "command": args.command,
                "result": parsed,
            }, 0 if parsed.get("status") != "error" else 1)
        except (OSError, json.JSONDecodeError):
            continue

    _emit({
        "ok": False,
        "error": f"Timed out after {args.timeout}s waiting for After Effects MCP Bridge Auto panel.",
        "hint": "Ensure After Effects is open and Window > mcp-bridge-auto.jsx has Auto-run checked (or use `ae-jsx`).",
    }, 1)


def _resolve_afterfx_exe() -> str | None:
    live = _get_running_exe_path("AfterFX.exe")
    if live:
        return live
    bins = _discover_adobe_binaries()["after_effects"]
    for entry in bins:
        if entry.get("afterfx_exe"):
            return entry["afterfx_exe"]
    return None


def _resolve_aerender_exe() -> str | None:
    live = _get_running_exe_path("AfterFX.exe")
    if live:
        sibling = Path(live).parent / "aerender.exe"
        if sibling.is_file():
            return str(sibling)
    bins = _discover_adobe_binaries()["after_effects"]
    for entry in bins:
        if entry.get("aerender_exe"):
            return entry["aerender_exe"]
    return None


def _execute_ae_jsx_internal(user_code: str, undo_label: str = "Antigravity Turbo Batch", use_undo: bool = True, timeout_sec: float = 45.0) -> dict[str, Any]:
    """Core v3 ES3 ExtendScript executor with full-timeout CEP tracking (no false 8s cutoff)."""
    afterfx_exe = _resolve_afterfx_exe()
    if not afterfx_exe:
        return {"ok": False, "error": "Could not locate AfterFX.exe in Program Files/Adobe."}

    running_before = _get_running_processes()["AfterFX.exe"]
    cep_info = _ae_cep_bridge_status()
    ae_has_ui = _inspect_ae_windows(running_before) or cep_info["running"]
    ae_has_ui_js = "true" if ae_has_ui else "false"

    if not ae_has_ui and ".openInViewer()" in user_code:
        user_code = re.sub(
            r"([A-Za-z0-9_$.]+)\.openInViewer\(\s*\)",
            r"(__AE_HAS_UI ? \1.openInViewer() : null)",
            user_code,
        )

    work_dir = Path(tempfile.gettempdir()) / "adobe-turbo"
    work_dir.mkdir(parents=True, exist_ok=True)
    run_id = uuid.uuid4().hex[:12]
    jsx_path = work_dir / f"ae_shot_{run_id}.jsx"
    receipt_path = work_dir / f"ae_receipt_{run_id}.json"

    escaped_receipt = str(receipt_path).replace("\\", "/")
    safe_undo = (undo_label or "Antigravity Turbo Batch").replace('"', '\\"')
    # Prevent AE "Undo group mismatch, will attempt to fix" when user script manages
    # its own undo group or calls app.project.save() / app.open() inside CEP bridge.
    if any(tok in user_code for tok in ("beginUndoGroup", "endUndoGroup", "app.project.save(", "app.open(")):
        use_undo = False
    use_undo_js = "true" if use_undo else "false"

    wrapper_jsx = f"""// Auto-generated by adobe_turbo.py v3 (ES3 ExtendScript)
(function() {{
    var __AE_HAS_UI = {ae_has_ui_js};
    function _esc(s) {{
        return String(s)
            .replace(/\\\\/g, "\\\\\\\\")
            .replace(/"/g, '\\\\"')
            .replace(/\\r/g, "\\\\r")
            .replace(/\\n/g, "\\\\n")
            .replace(/\\t/g, "\\\\t");
    }}
    function _toJson(v) {{
        if (typeof JSON !== "undefined" && JSON && JSON.stringify) {{
            return JSON.stringify(v);
        }}
        if (v === null || typeof v === "undefined") return "null";
        var t = typeof v;
        if (t === "number") return isFinite(v) ? String(v) : "null";
        if (t === "boolean") return v ? "true" : "false";
        if (t === "string") return '"' + _esc(v) + '"';
        if (v instanceof Array) {{
            var a = [];
            for (var i = 0; i < v.length; i++) a.push(_toJson(v[i]));
            return "[" + a.join(",") + "]";
        }}
        if (t === "object") {{
            var p = [];
            for (var k in v) {{
                if (v.hasOwnProperty(k) && typeof v[k] !== "function") {{
                    p.push('"' + _esc(k) + '":' + _toJson(v[k]));
                }}
            }}
            return "{{" + p.join(",") + "}}";
        }}
        return '"' + _esc(String(v)) + '"';
    }}
    function _writeReceipt(obj) {{
        var txt = _toJson(obj);
        var f = new File("{escaped_receipt}");
        f.encoding = "UTF-8";
        if (f.open("w")) {{
            f.write(txt);
            f.close();
        }}
        return txt;
    }}
    var _useUndo = {use_undo_js};
    var _undoOpen = false;
    try {{
        if (_useUndo) {{
            app.beginUndoGroup("{safe_undo}");
            _undoOpen = true;
        }}
        var _fn = function() {{
{user_code}
        }};
        var _data = _fn();
        if (_undoOpen) {{
            app.endUndoGroup();
            _undoOpen = false;
        }}
        return _writeReceipt({{ ok: true, data: (typeof _data === "undefined" ? null : _data) }});
    }} catch (err) {{
        if (_undoOpen) {{
            try {{ app.endUndoGroup(); }} catch (_e) {{}}
        }}
        return _writeReceipt({{
            ok: false,
            error: err.toString(),
            line: (err.line || null)
        }});
    }}
}})();
"""
    jsx_path.write_text(wrapper_jsx, encoding="utf-8")
    jsx_posix = str(jsx_path).replace("\\", "/")

    # Tier 1: Live CEP Bridge (%TEMP%/after-effects-mcp-bridge) — honors full timeout once claimed!
    if cep_info["running"]:
        bridge_dir = Path(cep_info["bridge_dir"])
        cmd_tmp = bridge_dir / f"cmd_{run_id}.tmp"
        cmd_jsx = bridge_dir / f"cmd_{run_id}.jsx"
        busy_json = bridge_dir / f"busy_{run_id}.json"
        res_json = bridge_dir / f"res_{run_id}.json"
        expr = f'(function(){{ try {{ return $.evalFile("{jsx_posix}"); }} catch(e) {{ return JSON.stringify({{ok:false,error:e.toString(),line:e.line||0}}); }} }})()'
        t0 = time.perf_counter()
        cmd_tmp.write_text(expr, encoding="utf-8")
        os.replace(cmd_tmp, cmd_jsx)

        full_deadline = time.perf_counter() + float(timeout_sec)
        unclaimed_deadline = time.perf_counter() + 4.5
        claimed = False
        last_pid_check = time.perf_counter()

        while time.perf_counter() < full_deadline:
            time.sleep(0.025)
            if not claimed and (not cmd_jsx.exists() or busy_json.exists()):
                claimed = True

            for candidate_file in (receipt_path, res_json):
                if candidate_file.is_file() and candidate_file.stat().st_size > 0:
                    try:
                        raw = candidate_file.read_text(encoding="utf-8", errors="replace").strip()
                        parsed = json.loads(raw)
                        try:
                            jsx_path.unlink(missing_ok=True)
                            receipt_path.unlink(missing_ok=True)
                            res_json.unlink(missing_ok=True)
                        except OSError:
                            pass
                        parsed["bridge"] = "cep-live-tier1"
                        parsed["ae_has_visible_ui"] = ae_has_ui
                        parsed["elapsed_ms"] = round((time.perf_counter() - t0) * 1000, 1)
                        return parsed
                    except (OSError, json.JSONDecodeError):
                        continue

            if not claimed and time.perf_counter() > unclaimed_deadline:
                break

            if time.perf_counter() - last_pid_check >= 0.7:
                last_pid_check = time.perf_counter()
                now_pids = _get_running_processes()["AfterFX.exe"]
                if running_before and not set(running_before).intersection(now_pids):
                    return {
                        "ok": False,
                        "bridge": "cep-live-tier1",
                        "error": "AfterFX.exe process terminated/crashed during JSX execution (fail-fast abort).",
                        "pids_before": running_before,
                        "pids_now": now_pids,
                        "script_saved_at": str(jsx_path),
                    }

        if claimed:
            return {
                "ok": False,
                "bridge": "cep-live-tier1",
                "error": f"CEP claimed script {run_id} but exceeded --timeout {timeout_sec}s.",
                "receipt_path": str(receipt_path),
                "script_saved_at": str(jsx_path),
            }
        try:
            cmd_jsx.unlink(missing_ok=True)
        except OSError:
            pass

    if running_before and not ae_has_ui:
        return {
            "ok": False,
            "error": "Only windowless Dynamic Link AfterFX.exe is running and CEP bridge is inactive.",
            "script_saved_at": str(jsx_path),
            "hint": "Open After Effects normally or verify MCPAfterEffectsBridgeCEP panel.",
        }

    # Tier 2 Fallback: AfterFX.exe -r IPC
    t0 = time.perf_counter()
    subprocess.Popen(
        [afterfx_exe, "-r", str(jsx_path)],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    deadline = time.perf_counter() + float(timeout_sec)
    while time.perf_counter() < deadline:
        time.sleep(0.03)
        if receipt_path.is_file() and receipt_path.stat().st_size > 0:
            try:
                raw = receipt_path.read_text(encoding="utf-8", errors="replace").strip()
                parsed = json.loads(raw)
                try:
                    jsx_path.unlink(missing_ok=True)
                    receipt_path.unlink(missing_ok=True)
                except OSError:
                    pass
                parsed["bridge"] = "afterfx-cli-tier2"
                parsed["elapsed_ms"] = round((time.perf_counter() - t0) * 1000, 1)
                parsed["afterfx_exe"] = afterfx_exe
                return parsed
            except (OSError, json.JSONDecodeError):
                continue

    return {
        "ok": False,
        "error": f"Timed out after {timeout_sec}s waiting for After Effects JSX receipt.",
        "script_saved_at": str(jsx_path),
    }


def cmd_ae_jsx(args: argparse.Namespace) -> None:
    if args.file:
        src_path = Path(args.file).expanduser()
        if not src_path.is_file():
            _emit({"ok": False, "error": f"JSX file not found: {src_path}"}, 1)
        user_code = src_path.read_text(encoding="utf-8")
    elif args.code:
        user_code = args.code
    else:
        _emit({"ok": False, "error": "Provide either --code or --file."}, 1)

    parsed = _execute_ae_jsx_internal(
        user_code=user_code,
        undo_label=args.undo,
        use_undo=not args.no_undo,
        timeout_sec=float(args.timeout),
    )
    _emit(parsed, 0 if parsed.get("ok", parsed.get("success", False)) else 1)


def cmd_vo_audit(args: argparse.Namespace) -> None:
    """GPU-accelerated Voiceover Transcription + Silence Map + Optional 1-Shot AE Marker Injection."""
    _reexec_in_skills_venv_if_needed()
    _ensure_local_pc_env(force=False)

    ffmpeg_bin = shutil.which("ffmpeg")
    if not ffmpeg_bin:
        _emit({"ok": False, "error": "ffmpeg not found on PATH"}, 1)

    vo_path = Path(args.input).expanduser().resolve()
    if not vo_path.is_file():
        _emit({"ok": False, "error": f"Audio file not found: {vo_path}"}, 1)

    t0 = time.perf_counter()
    import numpy as np

    def _decode_pcm() -> np.ndarray:
        p = subprocess.run(
            [
                ffmpeg_bin, "-v", "quiet", "-i", str(vo_path),
                "-f", "f32le", "-acodec", "pcm_f32le", "-ac", "1", "-ar", "16000", "-",
            ],
            capture_output=True,
            check=False,
        )
        return np.frombuffer(p.stdout, dtype=np.float32)

    def _detect_silences() -> list[dict[str, float]]:
        p = subprocess.run(
            [
                ffmpeg_bin, "-hide_banner", "-nostats", "-i", str(vo_path),
                "-af", f"silencedetect=noise={args.noise_db}dB:d={args.min_silence}",
                "-f", "null", "-",
            ],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            check=False,
        )
        s_list = [float(x) for x in re.findall(r"silence_start:\s*([0-9.]+)", p.stderr)]
        e_list = [float(x) for x in re.findall(r"silence_end:\s*([0-9.]+)", p.stderr)]
        return [{"start": round(s, 3), "end": round(e, 3), "dur": round(e - s, 3)} for s, e in zip(s_list, e_list)]

    with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
        fut_pcm = pool.submit(_decode_pcm)
        fut_sil = pool.submit(_detect_silences)
        audio_np = fut_pcm.result()
        silences = fut_sil.result()

    duration_sec = round(len(audio_np) / 16000.0, 3)

    import ctranslate2
    from faster_whisper import WhisperModel
    try:
        from faster_whisper import BatchedInferencePipeline
    except ImportError:
        BatchedInferencePipeline = None

    device_used = "cpu"
    compute_used = "int8"
    model = None
    if not args.cpu and ctranslate2.get_cuda_device_count() > 0:
        try:
            model = WhisperModel(args.model, device="cuda", compute_type="float16")
            device_used = "cuda"
            compute_used = "float16"
        except Exception:
            model = None

    if model is None:
        model = WhisperModel(args.model, device="cpu", compute_type="int8", cpu_threads=min(8, os.cpu_count() or 4))
        device_used = "cpu"
        compute_used = "int8"

    lang_arg = args.language.strip() or None
    prompt_arg = args.initial_prompt.strip() or None
    if device_used == "cuda" and BatchedInferencePipeline is not None:
        batched = BatchedInferencePipeline(model=model)
        seg_iter, info = batched.transcribe(
            audio_np,
            batch_size=16,
            beam_size=2,
            language=lang_arg,
            initial_prompt=prompt_arg,
            word_timestamps=True,
            vad_filter=True,
            vad_parameters={"min_silence_duration_ms": 260},
        )
    else:
        seg_iter, info = model.transcribe(
            audio_np,
            beam_size=2,
            language=lang_arg,
            initial_prompt=prompt_arg,
            word_timestamps=True,
            vad_filter=True,
            vad_parameters={"min_silence_duration_ms": 260},
        )

    all_words: list[dict[str, Any]] = []
    raw_segments: list[dict[str, Any]] = []
    for s in seg_iter:
        ws = [{"w": w.word.strip(), "s": round(w.start, 2), "e": round(w.end, 2)} for w in (s.words or []) if w.word.strip()]
        all_words.extend(ws)
        raw_segments.append({"start": round(s.start, 2), "end": round(s.end, 2), "text": s.text.strip(), "words": ws})

    # Re-chunk coarse batched windows into natural sentence/clause segments on pauses >= 0.28s or punctuation
    segments_out: list[dict[str, Any]] = []
    if all_words:
        cur_w: list[dict[str, Any]] = []
        for i, wd in enumerate(all_words):
            cur_w.append(wd)
            nxt = all_words[i + 1] if (i + 1) < len(all_words) else None
            gap = (nxt["s"] - wd["e"]) if nxt else 9.9
            ends_punct = wd["w"].endswith((".", "!", "?", "؟", "،", ",", ";", "؛"))
            if nxt is None or gap >= 0.30 or (ends_punct and len(cur_w) >= 4 and gap >= 0.12):
                segments_out.append({
                    "index": len(segments_out) + 1,
                    "start": cur_w[0]["s"],
                    "end": cur_w[-1]["e"],
                    "text": " ".join(x["w"] for x in cur_w),
                    "words": cur_w,
                })
                cur_w = []
    else:
        for idx, rs in enumerate(raw_segments, 1):
            rs["index"] = idx
            segments_out.append(rs)

    speech_end = segments_out[-1]["end"] if segments_out else duration_sec
    rec_comp_dur = round(duration_sec + float(args.outro_buffer), 2)

    ae_injection = None
    if args.inject_comp_id is not None:
        vo_posix = str(vo_path).replace("\\", "/")
        markers_js = ",\n".join(
            f'[{seg["start"]}, "S{seg["index"]:02d} · " + {json.dumps(seg["text"][:64], ensure_ascii=False)}, {(seg["index"] % 3) + 8}]'
            for seg in segments_out
        )
        jsx_inject = f"""
        app.beginSuppressDialogs();
        try {{
            var mc = app.project.itemByID({int(args.inject_comp_id)});
            if (!mc) throw new Error("Comp ID {args.inject_comp_id} not found");
            var fVo = new File("{vo_posix}");
            var voIt = null;
            for (var i = 1; i <= app.project.numItems; i++) {{
                var it = app.project.item(i);
                if ((it instanceof FootageItem) && it.file && it.file.fsName === fVo.fsName) {{ voIt = it; break; }}
            }}
            if (!voIt) voIt = app.project.importFile(new ImportOptions(fVo));
            mc.duration = {rec_comp_dur};
            mc.workAreaStart = 0;
            mc.workAreaDuration = {rec_comp_dur};
            var voLyr = null;
            for (var l = 1; l <= mc.numLayers; l++) {{
                if (mc.layer(l).name.indexOf("AUDIO_01_VO") === 0) {{ voLyr = mc.layer(l); break; }}
            }}
            if (voLyr) {{ voLyr.replaceSource(voIt, false); }}
            else {{ voLyr = mc.layers.add(voIt); voLyr.moveToEnd(); voLyr.name = "AUDIO_01_VO_AutoSync"; }}
            voLyr.startTime = 0; voLyr.inPoint = 0; voLyr.outPoint = voIt.duration; voLyr.audioEnabled = true;
            var mp = mc.markerProperty;
            while (mp.numKeys > 0) mp.removeKey(mp.numKeys);
            var mks = [{markers_js}];
            for (var m = 0; m < mks.length; m++) {{
                var mv = new MarkerValue(mks[m][1]);
                mv.label = mks[m][2];
                mp.setValueAtTime(mks[m][0], mv);
            }}
            app.endSuppressDialogs(false);
            return {{ compName: mc.name, compDuration: mc.duration, markersPlaced: mp.numKeys }};
        }} catch(e) {{
            try {{ app.endSuppressDialogs(false); }} catch(e2) {{}}
            throw e;
        }}
        """
        ae_injection = _execute_ae_jsx_internal(jsx_inject, undo_label="Turbo VO Audit Sync", use_undo=True, timeout_sec=30.0)

    full_payload = {
        "ok": True,
        "elapsed_seconds": round(time.perf_counter() - t0, 2),
        "device": device_used,
        "compute_type": compute_used,
        "detected_language": getattr(info, "language", None),
        "input": str(vo_path),
        "duration_seconds": duration_sec,
        "speech_end_seconds": speech_end,
        "recommended_comp_duration": rec_comp_dur,
        "segment_count": len(segments_out),
        "silence_count": len(silences),
        "ae_injection": ae_injection,
        "silences": silences,
        "segments": segments_out,
    }

    if args.save_json:
        out_j = Path(args.save_json).expanduser().resolve()
        out_j.parent.mkdir(parents=True, exist_ok=True)
        out_j.write_text(json.dumps(full_payload, ensure_ascii=False, indent=2), encoding="utf-8")
        # Keep stdout compact when --save-json is passed
        summary = dict(full_payload)
        summary["saved_full_json"] = str(out_j)
        summary["segments"] = [
            {"index": s["index"], "start": s["start"], "end": s["end"], "text": s["text"]}
            for s in segments_out
        ]
        _emit(summary)

    _emit(full_payload)


def cmd_ae_contact_sheet(args: argparse.Namespace) -> None:
    """1-Turn After Effects Visual QA Grid: exports scene midpoints & stitches a single labeled PNG."""
    _reexec_in_skills_venv_if_needed()
    from PIL import Image, ImageDraw

    t0 = time.perf_counter()
    out_png = Path(args.out).expanduser().resolve() if args.out else (Path(tempfile.gettempdir()) / "adobe-turbo" / "ae_contact_sheet.png")
    out_png.parent.mkdir(parents=True, exist_ok=True)

    tiles_dir = Path(tempfile.gettempdir()) / "adobe-turbo" / f"tiles_{uuid.uuid4().hex[:8]}"
    tiles_dir.mkdir(parents=True, exist_ok=True)
    tiles_posix = str(tiles_dir).replace("\\", "/")

    comp_selector = ""
    if args.comp_id is not None:
        comp_selector = f"var mc = app.project.itemByID({int(args.comp_id)});"
    elif args.comp_name:
        safe_nm = args.comp_name.replace('"', '\\"')
        comp_selector = f"""
        var mc = null;
        for (var i = 1; i <= app.project.numItems; i++) {{
            if ((app.project.item(i) instanceof CompItem) && app.project.item(i).name === "{safe_nm}") {{ mc = app.project.item(i); break; }}
        }}
        """
    else:
        comp_selector = """
        var mc = app.project.activeItem;
        if (!mc || !(mc instanceof CompItem)) {
            var bestDur = -1;
            for (var i = 1; i <= app.project.numItems; i++) {
                var it = app.project.item(i);
                if ((it instanceof CompItem) && it.width === 1920 && it.duration > bestDur) { mc = it; bestDur = it.duration; }
            }
        }
        """

    explicit_times_js = "null"
    if args.times.strip():
        t_vals = [float(x.strip()) for x in args.times.split(",") if x.strip()]
        explicit_times_js = json.dumps(t_vals)

    jsx_snap = f"""
    app.beginSuppressDialogs();
    try {{
        {comp_selector}
        if (!mc || !(mc instanceof CompItem)) throw new Error("Target Composition not found");
        var explicitTimes = {explicit_times_js};
        var targets = [];
        if (explicitTimes && explicitTimes.length > 0) {{
            for (var e = 0; e < explicitTimes.length; e++) {{
                var te = Math.min(Math.max(0.05, explicitTimes[e]), mc.duration - 0.05);
                targets.push([te, "T=" + (Math.round(te * 100) / 100) + "s"]);
            }}
        }} else {{
            var scList = [];
            for (var l = 1; l <= mc.numLayers; l++) {{
                var ly = mc.layer(l);
                if (ly.enabled && ly.name.indexOf("SC_") === 0) {{
                    scList.push([ly.inPoint, ly.outPoint, ly.name]);
                }}
            }}
            scList.sort(function(a, b) {{ return a[0] - b[0]; }});
            if (scList.length > 0) {{
                var want = Math.min(scList.length, {int(args.count)});
                for (var s = 0; s < want; s++) {{
                    var pickIdx = (want === 1) ? 0 : Math.round(s * (scList.length - 1) / (want - 1));
                    var mid = scList[pickIdx][0] + (scList[pickIdx][1] - scList[pickIdx][0]) * 0.58;
                    targets.push([Math.round(mid * 100) / 100, scList[pickIdx][2]]);
                }}
            }} else {{
                var n = {int(args.count)};
                for (var k = 0; k < n; k++) {{
                    var tk = Math.round(((k + 0.5) / n) * mc.duration * 100) / 100;
                    targets.push([tk, "Frame " + (k + 1)]);
                }}
            }}
        }}
        var files = [];
        for (var q = 0; q < targets.length; q++) {{
            var fn = "tile_" + (q < 9 ? "0" : "") + (q + 1) + ".png";
            var fp = "{tiles_posix}/" + fn;
            mc.saveFrameToPng(targets[q][0], new File(fp));
            files.push({{ idx: q + 1, time: targets[q][0], label: targets[q][1], file: fn }});
        }}
        app.endSuppressDialogs(false);
        return {{ compId: mc.id, compName: mc.name, duration: mc.duration, tiles: files }};
    }} catch (err) {{
        try {{ app.endSuppressDialogs(false); }} catch (e2) {{}}
        throw err;
    }}
    """

    res = _execute_ae_jsx_internal(jsx_snap, use_undo=False, timeout_sec=float(args.timeout))
    if not res.get("ok"):
        _emit(res, 1)

    data = res.get("data") or {}
    tiles_meta = data.get("tiles") or []
    expected_n = len(tiles_meta)

    # Wait asynchronously for AE's idle loop to flush all PNG tiles to disk
    flush_deadline = time.perf_counter() + float(args.timeout)
    while time.perf_counter() < flush_deadline:
        ready = [
            m for m in tiles_meta
            if (tiles_dir / m["file"]).is_file() and (tiles_dir / m["file"]).stat().st_size > 1000
        ]
        if len(ready) >= expected_n:
            break
        time.sleep(0.25)

    loaded_tiles: list[tuple[Image.Image, str]] = []
    for m in tiles_meta:
        p = tiles_dir / m["file"]
        if p.is_file() and p.stat().st_size > 500:
            try:
                im = Image.open(p).convert("RGB")
                loaded_tiles.append((im, f"#{m['idx']:02d} · {m['label']} @ {m['time']:.2f}s"))
            except Exception:
                pass

    if not loaded_tiles:
        _emit({"ok": False, "error": "No PNG tiles flushed from After Effects saveFrameToPng."}, 1)

    cols = max(1, min(int(args.cols), len(loaded_tiles)))
    rows = (len(loaded_tiles) + cols - 1) // cols
    tw = int(args.tile_width)
    th = int(round(tw * (loaded_tiles[0][0].height / max(1, loaded_tiles[0][0].width))))
    pad = 14
    hdr_h = 30

    sheet_w = pad + cols * (tw + pad)
    sheet_h = pad + rows * (th + hdr_h + pad)
    sheet = Image.new("RGB", (sheet_w, sheet_h), (16, 18, 22))
    draw = ImageDraw.Draw(sheet)

    for i, (im, lbl) in enumerate(loaded_tiles):
        r, c = divmod(i, cols)
        x = pad + c * (tw + pad)
        y = pad + r * (th + hdr_h + pad)
        resized = im.resize((tw, th), Image.Resampling.LANCZOS)
        sheet.paste(resized, (x, y + hdr_h))
        draw.rectangle([x, y, x + tw, y + hdr_h - 2], fill=(255, 193, 7))
        draw.text((x + 10, y + 8), lbl[:58], fill=(12, 12, 12))

    sheet.save(out_png, format="PNG")

    # Clean temporary tile files
    shutil.rmtree(tiles_dir, ignore_errors=True)

    _emit({
        "ok": True,
        "elapsed_seconds": round(time.perf_counter() - t0, 2),
        "comp_id": data.get("compId"),
        "comp_name": data.get("compName"),
        "comp_duration": data.get("duration"),
        "tile_count": len(loaded_tiles),
        "sheet_resolution": f"{sheet_w}x{sheet_h}",
        "contact_sheet": str(out_png),
        "tiles": tiles_meta,
    })


def cmd_ae_render(args: argparse.Namespace) -> None:
    aerender_exe = _resolve_aerender_exe()
    if not aerender_exe:
        _emit({"ok": False, "error": "Could not locate aerender.exe in Program Files/Adobe."}, 1)

    project_path = Path(args.project).expanduser().resolve()
    if not project_path.is_file():
        _emit({"ok": False, "error": f"Project .aep not found: {project_path}"}, 1)

    output_path = Path(args.output).expanduser().resolve()
    output_path.parent.mkdir(parents=True, exist_ok=True)

    work_dir = Path(tempfile.gettempdir()) / "adobe-turbo"
    work_dir.mkdir(parents=True, exist_ok=True)
    log_path = work_dir / f"aerender_{project_path.stem}_{int(time.time())}.log"

    cmd = [
        aerender_exe,
        "-project", str(project_path),
        "-comp", args.comp,
        "-output", str(output_path),
        "-mfr", "ON", str(args.mfr_cpu),
        "-v", "ERRORS_AND_PROGRESS",
        "-log", str(log_path),
    ]
    if args.reuse:
        cmd.append("-reuse")
    if args.rs_template:
        cmd.extend(["-RStemplate", args.rs_template])
    if args.om_template:
        cmd.extend(["-OMtemplate", args.om_template])
    if args.start_frame is not None:
        cmd.extend(["-s", str(args.start_frame)])
    if args.end_frame is not None:
        cmd.extend(["-e", str(args.end_frame)])

    t0 = time.perf_counter()
    proc = subprocess.run(
        cmd,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=False,
    )
    elapsed_sec = round(time.perf_counter() - t0, 2)

    log_tail = ""
    if log_path.is_file():
        lines = log_path.read_text(encoding="utf-8", errors="replace").splitlines()
        log_tail = "\n".join(lines[-25:])

    out_exists = output_path.is_file() and output_path.stat().st_size > 0
    _emit({
        "ok": out_exists,
        "elapsed_seconds": elapsed_sec,
        "aerender_exe": aerender_exe,
        "output_path": str(output_path),
        "output_bytes": output_path.stat().st_size if output_path.is_file() else 0,
        "exit_code": proc.returncode,
        "log_path": str(log_path),
        "log_tail": log_tail or "\n".join((proc.stdout + "\n" + proc.stderr).splitlines()[-20:]),
    }, 0 if out_exists else 1)


def cmd_ui_events(args: argparse.Namespace) -> None:
    """Ultra-fast (<4s) non-blocking FFmpeg scdet UI/transition detector + contact sheet (zero OpenCV/pipe deadlocks)."""
    in_path = Path(args.input).expanduser()
    if not in_path.is_file():
        _emit({"ok": False, "error": f"Video file not found: {in_path}"}, 1)

    ffmpeg_bin = shutil.which("ffmpeg") or "ffmpeg"
    ffprobe_bin = shutil.which("ffprobe") or "ffprobe"
    t0 = time.perf_counter()

    dur_sec = 0.0
    try:
        pr = subprocess.run(
            [ffprobe_bin, "-v", "error", "-show_entries", "format=duration", "-of", "default=nw=1:nk=1", str(in_path)],
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            timeout=8,
            check=False,
        )
        dur_sec = float((pr.stdout or "0").strip() or 0.0)
    except Exception:
        dur_sec = 0.0

    vf_filter = f"fps={args.fps},scale=160:90,scdet=t={args.threshold}:s=1"
    try:
        proc = subprocess.run(
            [ffmpeg_bin, "-nostdin", "-threads", "0", "-i", str(in_path), "-vf", vf_filter, "-an", "-f", "null", "-"],
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=float(args.timeout),
            check=False,
        )
    except subprocess.TimeoutExpired:
        _emit({"ok": False, "error": f"ffmpeg scdet timed out after {args.timeout}s"}, 1)

    pat = re.compile(r"lavfi\.scd\.score:\s*([0-9.]+),\s*lavfi\.scd\.time:\s*([0-9.]+)")
    raw_hits: list[tuple[float, float]] = []
    for line in (proc.stderr or "").splitlines():
        m = pat.search(line)
        if m:
            raw_hits.append((float(m.group(2)), float(m.group(1))))

    # Cluster nearby frame detections within --merge-gap seconds
    clusters: list[dict[str, Any]] = []
    offset = float(args.timeline_offset)
    merge_gap = float(args.merge_gap)
    for t_vid, score in raw_hits:
        if clusters and (t_vid - clusters[-1]["vid_end"]) <= merge_gap:
            cl = clusters[-1]
            cl["vid_end"] = round(t_vid, 3)
            cl["comp_end"] = round(offset + t_vid, 3)
            cl["hit_count"] += 1
            if score > cl["max_score"]:
                cl["max_score"] = round(score, 3)
                cl["vid_peak"] = round(t_vid, 3)
                cl["comp_peak"] = round(offset + t_vid, 3)
        else:
            clusters.append({
                "vid_start": round(t_vid, 3),
                "vid_peak": round(t_vid, 3),
                "vid_end": round(t_vid, 3),
                "comp_start": round(offset + t_vid, 3),
                "comp_peak": round(offset + t_vid, 3),
                "comp_end": round(offset + t_vid, 3),
                "max_score": round(score, 3),
                "hit_count": 1,
            })

    for cl in clusters:
        s = cl["max_score"]
        cl["kind"] = "transition_or_zoom" if s >= 8.0 else ("panel_dropdown_or_modal" if s >= 2.5 else "micro_click_or_focus")

    sheet_out = ""
    if args.contact_sheet:
        cs_path = Path(args.contact_sheet).expanduser()
        cs_path.parent.mkdir(parents=True, exist_ok=True)
        cols = max(2, int(args.cols))
        rows = max(2, int(args.rows))
        total_tiles = cols * rows
        step_fps = f"{total_tiles}/{max(1.0, dur_sec):.3f}" if dur_sec > 0 else "1/2"
        subprocess.run(
            [
                ffmpeg_bin, "-nostdin", "-y", "-v", "error", "-i", str(in_path),
                "-vf", f"fps={step_fps},scale=384:216,tile={cols}x{rows}",
                "-frames:v", "1", str(cs_path),
            ],
            stdin=subprocess.DEVNULL,
            capture_output=True,
            timeout=20,
            check=False,
        )
        if cs_path.is_file() and cs_path.stat().st_size > 0:
            sheet_out = str(cs_path)

    payload = {
        "ok": True,
        "elapsed_seconds": round(time.perf_counter() - t0, 2),
        "input": str(in_path),
        "duration_seconds": round(dur_sec, 3),
        "timeline_offset": offset,
        "event_count": len(clusters),
        "contact_sheet": sheet_out or None,
        "events": clusters,
    }
    if args.save_json:
        sj = Path(args.save_json).expanduser()
        sj.parent.mkdir(parents=True, exist_ok=True)
        sj.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    _emit(payload, 0)


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description="Adobe MCP Turbo CLI v3.0 (Premiere Pro & After Effects + GPU VO Audit)")
    sub = p.add_subparsers(dest="subcommand", required=True)

    sub.add_parser("doctor", help="Fast health check of running Adobe apps, bridges, GPU CUDA, and media tools")

    p_env = sub.add_parser("ensure-env", help="Multi-PC self-healing installer for GPU CUDA 12 + Whisper + Pillow/OpenCV")
    p_env.add_argument("--force", action="store_true", help="Re-verify even if cached stamp exists")
    p_env.add_argument("--quiet", action="store_true", help="Silent exit code 0/1 for batch sync scripts")

    p_probe = sub.add_parser("probe-batch", help="Parallel ffprobe + pre-chunked add_to_timeline_batch JSON")
    p_probe.add_argument("paths", nargs="+", help="Media files or folders to probe")
    p_probe.add_argument("--video-track", type=int, default=0)
    p_probe.add_argument("--audio-track", type=int, default=0)
    p_probe.add_argument("--start-seconds", type=float, default=0.0)
    p_probe.add_argument("--still-duration", type=float, default=5.0)

    p_sil = sub.add_parser("silence-ranges", help="Local ffmpeg silencedetect -> ripple_remove_timeline_ranges JSON")
    p_sil.add_argument("input", help="Input audio/video file")
    p_sil.add_argument("--fps", type=float, default=30.0)
    p_sil.add_argument("--noise-db", type=float, default=-35.0)
    p_sil.add_argument("--min-dur", type=float, default=0.35)
    p_sil.add_argument("--pad", type=float, default=0.08)
    p_sil.add_argument("--timeline-offset", type=float, default=0.0)

    p_vo = sub.add_parser("vo-audit", help="GPU faster-whisper word-level VO audit + silence map + optional 1-shot AE markers")
    p_vo.add_argument("input", help="Voiceover audio/video file (.wav/.mp3/.m4a/.mp4)")
    p_vo.add_argument("--model", default="deepdml/faster-whisper-large-v3-turbo-ct2")
    p_vo.add_argument("--language", default="", help="Optional ISO code (e.g. 'ar', 'fr') or auto-detect")
    p_vo.add_argument("--initial-prompt", default="", help="Optional domain vocabulary hint")
    p_vo.add_argument("--noise-db", type=float, default=-35.0)
    p_vo.add_argument("--min-silence", type=float, default=0.30)
    p_vo.add_argument("--outro-buffer", type=float, default=1.95)
    p_vo.add_argument("--cpu", action="store_true", help="Force CPU int8 instead of CUDA float16")
    p_vo.add_argument("--save-json", default="", help="Save full word-level JSON to path and emit compact stdout summary")
    p_vo.add_argument("--inject-comp-id", type=int, default=None, help="Directly swap VO + set duration + place markers on AE Comp ID")

    p_cs = sub.add_parser("ae-contact-sheet", help="1-Turn After Effects Visual QA Grid (stitches scene snapshots into 1 PNG)")
    p_cs.add_argument("--comp-id", type=int, default=None, help="Target Composition ID")
    p_cs.add_argument("--comp-name", default="", help="Target Composition name")
    p_cs.add_argument("--count", type=int, default=12, help="Max tiles to sample across SC_* scenes or duration (default 12)")
    p_cs.add_argument("--times", default="", help="Explicit comma-separated timestamps in seconds")
    p_cs.add_argument("--cols", type=int, default=4, help="Grid columns (default 4)")
    p_cs.add_argument("--tile-width", type=int, default=640, help="Tile width in pixels (default 640 -> 2630px wide sheet)")
    p_cs.add_argument("--out", default="", help="Output PNG path")
    p_cs.add_argument("--timeout", type=float, default=45.0)

    p_br = sub.add_parser("ae-bridge-call", help="Synchronous 1-turn call to After Effects MCP Bridge Auto")
    p_br.add_argument("command")
    p_br.add_argument("--args-json", default="")
    p_br.add_argument("--timeout", type=float, default=15.0)

    p_jsx = sub.add_parser("ae-jsx", help="1-shot atomic ES3 ExtendScript runner via <200ms CEP Bridge first")
    p_jsx.add_argument("--code", default="")
    p_jsx.add_argument("--file", default="")
    p_jsx.add_argument("--undo", default="Antigravity Turbo Batch")
    p_jsx.add_argument("--no-undo", action="store_true")
    p_jsx.add_argument("--timeout", type=float, default=45.0)

    p_ren = sub.add_parser("ae-render", help="Headless Multi-Frame Rendering via aerender.exe -mfr ON")
    p_ren.add_argument("--project", required=True)
    p_ren.add_argument("--comp", required=True)
    p_ren.add_argument("--output", required=True)
    p_ren.add_argument("--mfr-cpu", type=int, default=90)
    p_ren.add_argument("--reuse", action="store_true")
    p_ren.add_argument("--rs-template", default="")
    p_ren.add_argument("--om-template", default="")
    p_ren.add_argument("--start-frame", type=int, default=None)
    p_ren.add_argument("--end-frame", type=int, default=None)

    p_ui = sub.add_parser("ui-events", help="Ultra-fast (<4s) FFmpeg scdet UI click/zoom/transition scanner + contact sheet")
    p_ui.add_argument("input", help="Screen recording / UI video file (.mp4/.mov)")
    p_ui.add_argument("--fps", type=float, default=30.0, help="Analysis frame rate (default 30)")
    p_ui.add_argument("--threshold", type=float, default=0.35, help="scdet score threshold (default 0.35 catches micro UI clicks)")
    p_ui.add_argument("--merge-gap", type=float, default=0.25, help="Merge adjacent frame hits within N seconds (default 0.25)")
    p_ui.add_argument("--timeline-offset", type=float, default=0.0, help="Comp startTime offset in After Effects / Premiere")
    p_ui.add_argument("--contact-sheet", default="", help="Optional output JPEG path for 1-turn tiled visual overview")
    p_ui.add_argument("--cols", type=int, default=5)
    p_ui.add_argument("--rows", type=int, default=6)
    p_ui.add_argument("--save-json", default="", help="Optional JSON output file path")
    p_ui.add_argument("--timeout", type=float, default=25.0)

    return p


def main() -> None:
    parser = build_parser()
    args = parser.parse_args()
    dispatch = {
        "doctor": cmd_doctor,
        "ensure-env": cmd_ensure_env,
        "probe-batch": cmd_probe_batch,
        "silence-ranges": cmd_silence_ranges,
        "vo-audit": cmd_vo_audit,
        "ae-contact-sheet": cmd_ae_contact_sheet,
        "ae-bridge-call": cmd_ae_bridge_call,
        "ae-jsx": cmd_ae_jsx,
        "ae-render": cmd_ae_render,
        "ui-events": cmd_ui_events,
    }
    dispatch[args.subcommand](args)


if __name__ == "__main__":
    main()
