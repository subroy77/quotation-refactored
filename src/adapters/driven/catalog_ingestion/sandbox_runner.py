"""Ephemeral Zero-Env `python -I`, `seccomp-BPF` & `RLIMIT` Subprocess Quarantine Jail (`Q-S1P-13`).

Coordinates (`RULE-03`):
- [Row 5: System of Compliance + Row 6: Ephemeral Scratchpad x Col 3B-Intra: Per-Batch Fresh-`execve` Subprocess Bulkhead]
- Is It a Sidecar?: HYBRID (`0` standing sidecar containers; spawns fresh `python -I` process per `N = 5` batch with
  `SCRUBBED_CHILD_ENV`, Linux `x86_64` `PR_SET_NO_NEW_PRIVS` + `seccomp-BPF` network/exec block, and `RLIMIT` quotas).
"""

from __future__ import annotations

import asyncio
import ctypes
from dataclasses import asdict
import importlib
import json
import logging
import os
from pathlib import Path
import platform
import shutil
import signal
import sys
import tempfile

from src.core.contexts.catalog_stewardship.ingestion.pdf_pathology_policy import (
    EnvelopeVerdictKind,
    MAX_EMBEDDED_IMAGE_PIXELS,
    PdfEnvelopeVerdict,
)
from src.core.ports.driven.pdf_sandbox_ports import (
    AirlockAdvisoryCode,
    CarvedEmbeddedImageArtifact,
    ExtractedEmailAttachmentRef,
    NativePdfTextSpanWitness,
    NormalizedDocumentFragment,
    SandboxFailureKind,
    SandboxedMediaParserPort,
    SandboxedPdfBatchRenderOutput,
    SandboxedPdfEnvelopeOutput,
    SandboxedRenderedPageUnit,
    SandboxedStructuredDocumentOutput,
    StructuredMediaKind,
    VectorGridHintsBps,
)
from src.core.shared_kernel.pdf_visual_signals import PdfAnnotationWitness
from src.core.shared_kernel.spatial import NormalizedBBoxBps
from src.core.shared_kernel.text_normalization import TextNormalizationReceipt

_LOGGER = logging.getLogger(__name__)

# Linux x86_64 prctl + seccomp-BPF constants (linux/prctl.h, linux/seccomp.h, linux/filter.h, asm/unistd_64.h)
PR_SET_NO_NEW_PRIVS: int = 38
PR_SET_SECCOMP: int = 22
SECCOMP_MODE_FILTER: int = 2

BPF_LD_W_ABS: int = 0x20
BPF_JMP_JEQ_K: int = 0x15
BPF_RET_K: int = 0x06

AUDIT_ARCH_X86_64: int = 0xC000003E
SECCOMP_RET_ALLOW: int = 0x7FFF0000
SECCOMP_RET_ERRNO_EPERM: int = 0x00050001
SECCOMP_RET_KILL_PROCESS: int = 0x80000000

# Linux x86_64 syscall numbers blocked inside the untrusted media parser child
SYS_X86_64_SOCKET: int = 41
SYS_X86_64_CONNECT: int = 42
SYS_X86_64_SENDTO: int = 44
SYS_X86_64_BIND: int = 49
SYS_X86_64_LISTEN: int = 50
SYS_X86_64_EXECVE: int = 59
SYS_X86_64_PTRACE: int = 101
SYS_X86_64_MOUNT: int = 165
SYS_X86_64_UNSHARE: int = 272
SYS_X86_64_EXECVEAT: int = 322

ERRNO_BLOCKED_SYSCALLS_X86_64: tuple[int, ...] = (
    SYS_X86_64_SOCKET,
    SYS_X86_64_CONNECT,
    SYS_X86_64_SENDTO,
    SYS_X86_64_BIND,
    SYS_X86_64_LISTEN,
)
KILL_BLOCKED_SYSCALLS_X86_64: tuple[int, ...] = (
    SYS_X86_64_EXECVE,
    SYS_X86_64_EXECVEAT,
    SYS_X86_64_PTRACE,
    SYS_X86_64_MOUNT,
    SYS_X86_64_UNSHARE,
)

REPO_ROOT = Path(__file__).resolve().parents[4]

SCRUBBED_CHILD_ENV_POSIX: dict[str, str] = {
    "PATH": "/app/.venv/bin:/usr/local/bin:/usr/bin:/bin",
    "PYTHONPATH": str(REPO_ROOT),
    "PYTHONIOENCODING": "utf-8",
    "PYTHONDONTWRITEBYTECODE": "1",
    "MALLOC_ARENA_MAX": "2",
}


class _SockFilter(ctypes.Structure):
    _fields_ = [
        ("code", ctypes.c_uint16),
        ("jt", ctypes.c_uint8),
        ("jf", ctypes.c_uint8),
        ("k", ctypes.c_uint32),
    ]


class _SockFprog(ctypes.Structure):
    _fields_ = [
        ("len", ctypes.c_uint16),
        ("filter", ctypes.POINTER(_SockFilter)),
    ]


def build_scrubbed_child_env() -> dict[str, str]:
    """Builds a zero-credential child environment (`0` `AZURE_*`, `DATABASE_*`, `IDENTITY_HEADER`, `ENTRA_*`)."""
    if os.name != "nt":
        posix_env = dict(SCRUBBED_CHILD_ENV_POSIX)
        # The one setting the child inherits: the operator's explicit opt-out of the syscall filter.
        if os.environ.get(ALLOW_UNFILTERED_SANDBOX_ENV_VAR, "").strip() == "1":
            posix_env[ALLOW_UNFILTERED_SANDBOX_ENV_VAR] = "1"
        return posix_env

    # On Windows Stage-1 local dev, Python C-runtime initialization requires SystemRoot/SystemDrive only.
    win_env: dict[str, str] = {
        "PYTHONPATH": str(REPO_ROOT),
        "PYTHONIOENCODING": "utf-8",
        "PYTHONDONTWRITEBYTECODE": "1",
        "EZDXF_DISABLE_C_EXT": "1",
    }
    for safe_os_key in ("SystemRoot", "SystemDrive", "WINDIR", "TEMP", "TMP"):
        val = os.environ.get(safe_os_key)
        if val:
            win_env[safe_os_key] = val
    return win_env


def build_x86_64_seccomp_bpf_instructions() -> tuple[tuple[int, int, int, int], ...]:
    """Constructs deterministic Linux `x86_64` `seccomp-BPF` bytecode blocking network sockets & `execve`."""
    insns: list[tuple[int, int, int, int]] = [
        # 0: Load seccomp_data.arch (offset 4) -> kill if not AUDIT_ARCH_X86_64
        (BPF_LD_W_ABS, 0, 0, 4),
        (BPF_JMP_JEQ_K, 1, 0, AUDIT_ARCH_X86_64),
        (BPF_RET_K, 0, 0, SECCOMP_RET_KILL_PROCESS),
        # 3: Load seccomp_data.nr (offset 0)
        (BPF_LD_W_ABS, 0, 0, 0),
    ]

    n_errno = len(ERRNO_BLOCKED_SYSCALLS_X86_64)
    n_kill = len(KILL_BLOCKED_SYSCALLS_X86_64)

    # Jump to EPERM return block (located at end - 2) if syscall is in ERRNO_BLOCKED_SYSCALLS_X86_64
    for idx, sys_nr in enumerate(ERRNO_BLOCKED_SYSCALLS_X86_64):
        remaining_checks = (n_errno - 1 - idx) + n_kill
        jt_to_eperm = remaining_checks + 1
        insns.append((BPF_JMP_JEQ_K, jt_to_eperm, 0, sys_nr))

    # Jump to KILL return block (located at end - 1) if syscall is in KILL_BLOCKED_SYSCALLS_X86_64
    for idx, sys_nr in enumerate(KILL_BLOCKED_SYSCALLS_X86_64):
        remaining_kill_checks = n_kill - 1 - idx
        jt_to_kill = remaining_kill_checks + 2
        insns.append((BPF_JMP_JEQ_K, jt_to_kill, 0, sys_nr))

    insns.append((BPF_RET_K, 0, 0, SECCOMP_RET_ALLOW))
    insns.append((BPF_RET_K, 0, 0, SECCOMP_RET_ERRNO_EPERM))
    insns.append((BPF_RET_K, 0, 0, SECCOMP_RET_KILL_PROCESS))
    return tuple(insns)


def _apply_posix_rlimits_if_available(
    *,
    nofile_limit: int = 64,
    address_space_bytes: int = 768 * 1024 * 1024,
) -> None:
    if os.name == "nt":
        return
    try:
        import resource
    except ImportError:
        return

    limits: tuple[tuple[str, int], ...] = (
        ("RLIMIT_CORE", 0),
        ("RLIMIT_CPU", 20),
        ("RLIMIT_FSIZE", 64 * 1024 * 1024),
        ("RLIMIT_NOFILE", int(nofile_limit)),
        ("RLIMIT_AS", int(address_space_bytes)),
    )
    for attr_name, soft_target in limits:
        res_const = getattr(resource, attr_name, None)
        if res_const is None:
            continue
        try:
            _cur_soft, cur_hard = resource.getrlimit(res_const)
            new_hard = soft_target if (cur_hard < 0 or cur_hard > soft_target) else cur_hard
            new_soft = min(soft_target, new_hard) if new_hard >= 0 else soft_target
            resource.setrlimit(res_const, (new_soft, new_hard))
        except (ValueError, OSError) as exc:
            _LOGGER.warning("Skipping POSIX rlimit %s: %s", attr_name, exc)


def install_unprivileged_seccomp_no_net_no_exec_filter() -> bool:
    """Attaches unprivileged `PR_SET_NO_NEW_PRIVS` + `seccomp-BPF` on Linux `x86_64` (`0` `CAP_SYS_ADMIN`)."""
    if sys.platform != "linux" or platform.machine().lower() not in ("x86_64", "amd64"):
        return False

    libc_name = "libc.so.6"
    try:
        libc = ctypes.CDLL(libc_name, use_errno=True)
    except OSError:
        return False

    rc_nnp = libc.prctl(PR_SET_NO_NEW_PRIVS, 1, 0, 0, 0)
    if rc_nnp != 0:
        return False

    raw_insns = build_x86_64_seccomp_bpf_instructions()
    arr_type = _SockFilter * len(raw_insns)
    bpf_array = arr_type(*(_SockFilter(c, jt, jf, k) for c, jt, jf, k in raw_insns))
    prog = _SockFprog(len=len(raw_insns), filter=ctypes.cast(bpf_array, ctypes.POINTER(_SockFilter)))
    rc_sec = libc.prctl(PR_SET_SECCOMP, SECCOMP_MODE_FILTER, ctypes.byref(prog), 0, 0)
    return rc_sec == 0


ALLOW_UNFILTERED_SANDBOX_ENV_VAR = "QUOTATION_SANDBOX_ALLOW_NO_SECCOMP"
SECCOMP_NOT_ENFORCED_EXIT_CODE = 98


def seccomp_missing_blocks_child(seccomp_active: bool) -> bool:
    """True when the child must stop: it is on Linux, the syscall filter is off, and nobody opted out.

    On Linux the filter is the sandbox. It fails to install on a CPU other than x86_64, with no
    libc, or when `prctl` is refused; parsing an untrusted file anyway would run it unconfined.
    Hosts that cannot have the filter (for example an ARM development container) set
    `QUOTATION_SANDBOX_ALLOW_NO_SECCOMP=1` to accept that. Other platforms never had it.
    """
    if seccomp_active or sys.platform != "linux":
        return False
    return os.environ.get(ALLOW_UNFILTERED_SANDBOX_ENV_VAR, "").strip() != "1"


def lock_down_untrusted_parser_child() -> bool:
    """Applies PIL pixel bomb fuse, POSIX `RLIMIT`s, and Linux `seccomp-BPF` BEFORE reading untrusted bytes."""
    from PIL import Image

    Image.MAX_IMAGE_PIXELS = MAX_EMBEDDED_IMAGE_PIXELS
    _apply_posix_rlimits_if_available()
    return install_unprivileged_seccomp_no_net_no_exec_filter()


def classify_child_exit_code(exit_code: int, stderr_text: str = "") -> tuple[SandboxFailureKind, str]:
    """Maps non-zero / negative signal return codes to `SandboxFailureKind` (`Q-S1P-13 § 4.1`)."""
    if exit_code == 0:
        return (SandboxFailureKind.NONE, "OK")
    if exit_code == 98 or "FATAL_SECCOMP_NOT_ENFORCED" in stderr_text:
        return (SandboxFailureKind.SECCOMP_SYSCALL_BLOCKED, "SECCOMP_NOT_ENFORCED_CHILD_REFUSED_TO_PARSE")
    if exit_code in (-31, 159):
        return (SandboxFailureKind.SECCOMP_SYSCALL_BLOCKED, f"SECCOMP_SIGSYS_EXIT_{exit_code}")
    if exit_code in (-24, -9, 137, 152) or "MemoryError" in stderr_text or "TIMEOUT_WATCHDOG" in stderr_text:
        return (SandboxFailureKind.RESOURCE_LIMIT_EXCEEDED, f"RESOURCE_OR_TIMEOUT_EXIT_{exit_code}")
    if exit_code < 0 or exit_code in (134, 139):
        return (SandboxFailureKind.PARSER_CRASH_SIGNAL, f"PARSER_SIGNAL_EXIT_{exit_code}")
    if "BOMB" in stderr_text.upper() or "DECOMPRESSION" in stderr_text.upper():
        return (SandboxFailureKind.DECOMPRESSION_OR_ZIP_BOMB, f"BOMB_REJECTED_EXIT_{exit_code}")
    return (SandboxFailureKind.ENCRYPTED_OR_CORRUPT_FILE, f"CHILD_ERROR_EXIT_{exit_code}")


def _deserialize_bbox_bps(raw: dict[str, object] | None) -> NormalizedBBoxBps | None:
    if raw is None:
        return None
    poly8_raw = raw.get("poly8_bps")
    poly8 = tuple(int(v) for v in poly8_raw) if isinstance(poly8_raw, (list, tuple)) else None
    return NormalizedBBoxBps(
        x0_bps=int(raw["x0_bps"]),
        y0_bps=int(raw["y0_bps"]),
        x1_bps=int(raw["x1_bps"]),
        y1_bps=int(raw["y1_bps"]),
        poly8_bps=poly8,
    )


class SandboxOutputEscapeError(RuntimeError):
    """The sandboxed child named an output file outside its own output directory."""


def _contained_output_path(out_dir: Path, child_supplied_name: object) -> Path:
    """Resolves a file name taken from the child's manifest, refusing anything outside `out_dir`.

    The manifest is written by the process that parsed the untrusted file, so its file names are
    untrusted too. Absolute paths, `..` and symlinks are refused before the parent reads anything.
    """
    name = str(child_supplied_name)
    rel = Path(name)
    if not name or rel.is_absolute() or ".." in rel.parts or "\\" in name or ":" in name:
        raise SandboxOutputEscapeError(f"SANDBOX_OUTPUT_PATH_REJECTED:{name[:80]!r}")
    candidate = out_dir / rel
    root = out_dir.resolve()
    probe = candidate
    while probe != out_dir and probe != probe.parent:
        if probe.is_symlink():
            raise SandboxOutputEscapeError(f"SANDBOX_OUTPUT_SYMLINK_REJECTED:{name[:80]!r}")
        probe = probe.parent
    resolved = candidate.resolve()
    if root != resolved and root not in resolved.parents:
        raise SandboxOutputEscapeError(f"SANDBOX_OUTPUT_PATH_REJECTED:{name[:80]!r}")
    return resolved


def _cleanup_scratch_dir(scratch_dir: Path | None) -> None:
    if scratch_dir is None:
        return
    try:
        all_paths = list(scratch_dir.rglob("*"))
        for p in all_paths:
            if p.is_dir():
                try:
                    p.chmod(0o700)
                except OSError as chmod_exc:
                    _LOGGER.warning("Failed chmod during sandbox scratch cleanup for %s: %s", p, chmod_exc)
        for p in all_paths:
            if not p.is_dir():
                try:
                    p.chmod(0o600)
                except OSError as chmod_exc:
                    _LOGGER.warning("Failed chmod during sandbox scratch cleanup for %s: %s", p, chmod_exc)
        shutil.rmtree(scratch_dir, ignore_errors=True)
    except Exception as rm_exc:
        _LOGGER.warning("Failed removing sandbox scratch dir %s: %s", scratch_dir, rm_exc)


class SandboxedSubprocessParserAdapter(SandboxedMediaParserPort):
    """Production per-batch `python -I` `execve` subprocess adapter (`0` `fork()`, `0` secret inheritance)."""

    def __init__(self, *, wall_timeout_seconds: float = 25.0) -> None:
        self._wall_timeout_seconds = wall_timeout_seconds

    async def _spawn_child_command(
        self,
        *,
        input_pdf_bytes: bytes,
        stdin_payload: dict[str, object],
        input_filename: str = "input_ro.pdf",
    ) -> tuple[int, Path | None, str, Path]:
        def _prepare_workspace() -> tuple[Path, Path, Path, list[str]]:
            s_dir = Path(tempfile.mkdtemp(prefix="qbox_"))
            safe_name = Path(input_filename or "input_ro.bin").name
            in_path = s_dir / safe_name
            in_path.write_bytes(input_pdf_bytes)
            try:
                in_path.chmod(0o444)
            except OSError as chmod_exc:
                _LOGGER.warning("Failed setting read-only mode on sandbox input %s: %s", in_path, chmod_exc)
            o_dir = s_dir / "out"
            o_dir.mkdir(parents=True, exist_ok=True)
            extra_paths = [str(REPO_ROOT)]
            win_site = REPO_ROOT / ".venv" / "Lib" / "site-packages"
            if win_site.is_dir():
                extra_paths.append(str(win_site))
            posix_lib = REPO_ROOT / ".venv" / "lib"
            if posix_lib.is_dir():
                for cand_site in sorted(posix_lib.glob("python*/site-packages")):
                    if cand_site.is_dir():
                        extra_paths.append(str(cand_site))
            return s_dir, in_path, o_dir, extra_paths

        scratch_dir, input_pdf_path, out_dir, extra_paths = await asyncio.to_thread(_prepare_workspace)
        # The callers remove the scratch directory in their `finally`, but they only learn its
        # path from this function's return value. If it does not return (cancellation, a spawn
        # error), the directory holding the customer's document is removed here.
        try:
            bootstrap_code = (
                f"import sys; sys.path[:0] = {extra_paths!r}; "
                "from src.adapters.driven.catalog_ingestion.sandbox_runner import _child_entrypoint; "
                "raise SystemExit(_child_entrypoint())"
            )
            cmd_args = [
                sys.executable,
                "-I",
                "-c",
                bootstrap_code,
                str(input_pdf_path),
                str(out_dir),
            ]
            child_env = build_scrubbed_child_env()
            stdin_bytes = json.dumps(stdin_payload, separators=(",", ":")).encode("utf-8")

            async def _exec_async_child(
                args_seq: list[str],
                stdin_data: bytes,
                env_vars: dict[str, str],
                timeout_sec: float,
            ) -> tuple[int, str]:
                spawn_kwargs: dict[str, object] = {
                    "stdin": asyncio.subprocess.PIPE,
                    "stdout": asyncio.subprocess.PIPE,
                    "stderr": asyncio.subprocess.PIPE,
                    "env": env_vars,
                }
                if os.name != "nt":
                    spawn_kwargs["close_fds"] = True
                    spawn_kwargs["start_new_session"] = True
                proc = await asyncio.create_subprocess_exec(*args_seq, **spawn_kwargs)
                try:
                    _stdout_b, stderr_b = await asyncio.wait_for(
                        proc.communicate(input=stdin_data),
                        timeout=timeout_sec,
                    )
                    rc_val = proc.returncode if proc.returncode is not None else -1
                    if os.name == "nt" and rc_val > 0x7FFFFFFF:
                        rc_val = rc_val - 0x100000000
                    return (rc_val, stderr_b.decode("utf-8", errors="replace")[:800])
                except TimeoutError:
                    try:
                        proc.kill()
                        await proc.wait()
                    except Exception as kill_exc:
                        _LOGGER.warning("Sandbox timeout child kill/wait warning: %s", kill_exc)
                    return (-9, "TIMEOUT_WATCHDOG_KILLED")
                except BaseException:
                    # Cancelled (or any other exit): the child must not keep running with the document.
                    try:
                        if proc.returncode is None:
                            proc.kill()
                    except Exception as kill_exc:  # noqa: BLE001
                        _LOGGER.warning("Sandbox cancel child kill warning: %s", kill_exc)
                    raise

            try:
                rc, stderr_txt = await _exec_async_child(
                    cmd_args, stdin_bytes, child_env, self._wall_timeout_seconds
                )
            except NotImplementedError:
                # Fallback if caller bound a Windows SelectorEventLoop instead of ProactorEventLoop
                def _run_on_proactor() -> tuple[int, str]:
                    proactor_loop = asyncio.ProactorEventLoop()  # type: ignore[attr-defined]
                    try:
                        return proactor_loop.run_until_complete(
                            _exec_async_child(
                                cmd_args, stdin_bytes, child_env, self._wall_timeout_seconds
                            )
                        )
                    finally:
                        proactor_loop.close()

                rc, stderr_txt = await asyncio.to_thread(_run_on_proactor)

            if rc == -9 and stderr_txt == "TIMEOUT_WATCHDOG_KILLED":
                return (-9, None, "TIMEOUT_WATCHDOG_KILLED", scratch_dir)

            manifest_path = out_dir / "manifest.json"
            has_manifest = await asyncio.to_thread(manifest_path.is_file)
            return (rc, manifest_path if has_manifest else None, stderr_txt, scratch_dir)
        except BaseException:
            _cleanup_scratch_dir(scratch_dir)
            raise

    async def inspect_or_unlock_pdf_isolated(
        self,
        *,
        pdf_bytes: bytes,
        ephemeral_passphrase: str | None = None,
    ) -> SandboxedPdfEnvelopeOutput:
        scratch_dir: Path | None = None
        try:
            rc, manifest_path, stderr_txt, scratch_dir = await self._spawn_child_command(
                input_pdf_bytes=pdf_bytes,
                stdin_payload={
                    "op": "INSPECT_ENVELOPE",
                    "ephemeral_passphrase": ephemeral_passphrase,
                },
            )
            if rc != 0 or manifest_path is None:
                f_kind, diag = classify_child_exit_code(rc, stderr_txt)
                return SandboxedPdfEnvelopeOutput(
                    ok=False,
                    failure_kind=f_kind,
                    exit_code=rc,
                    diagnostic_code=diag,
                    envelope=PdfEnvelopeVerdict(
                        verdict=EnvelopeVerdictKind.REJECTED_CORRUPT_OR_SECURITY,
                        page_count=0,
                        retryable=False,
                        detail_code=diag,
                    ),
                )

            def _read_envelope_outputs() -> tuple[dict[str, object], bytes | None]:
                parsed_data = json.loads(manifest_path.read_text(encoding="utf-8"))
                u_bytes: bytes | None = None
                u_rel = parsed_data.get("unlocked_pdf_file")
                if u_rel:
                    u_path = _contained_output_path(manifest_path.parent, u_rel)
                    if u_path.is_file():
                        u_bytes = u_path.read_bytes()
                return parsed_data, u_bytes

            data, unlocked_b = await asyncio.to_thread(_read_envelope_outputs)
            env_raw = data["envelope"]
            verdict_enum = EnvelopeVerdictKind(str(env_raw["verdict"]))
            env_obj = PdfEnvelopeVerdict(
                verdict=verdict_enum,
                page_count=int(env_raw["page_count"]),
                retryable=bool(env_raw.get("retryable", False)),
                detail_code=str(env_raw["detail_code"]),
                has_javascript_or_launch=bool(env_raw.get("has_javascript_or_launch", False)),
                max_form_depth_seen=int(env_raw.get("max_form_depth_seen", 0)),
                max_image_pixels_seen=int(env_raw.get("max_image_pixels_seen", 0)),
            )

            is_bomb = "BOMB" in env_obj.detail_code or "DEPTH" in env_obj.detail_code or "CYCLE" in env_obj.detail_code
            fail_k = (
                SandboxFailureKind.NONE
                if verdict_enum in (EnvelopeVerdictKind.UNENCRYPTED, EnvelopeVerdictKind.OWNER_DRM_CLEARED)
                else (
                    SandboxFailureKind.DECOMPRESSION_OR_ZIP_BOMB
                    if is_bomb
                    else SandboxFailureKind.ENCRYPTED_OR_CORRUPT_FILE
                )
            )
            return SandboxedPdfEnvelopeOutput(
                ok=(fail_k == SandboxFailureKind.NONE),
                failure_kind=fail_k,
                exit_code=0,
                diagnostic_code=env_obj.detail_code,
                envelope=env_obj,
                unlocked_pdf_bytes=unlocked_b,
                seccomp_enforced=bool(data.get("seccomp_enforced", False)),
            )
        finally:
            await asyncio.to_thread(_cleanup_scratch_dir, scratch_dir)

    async def render_pdf_units_isolated(
        self,
        *,
        pdf_bytes: bytes,
        unit_indices: tuple[int, ...],
        simulate_crash_signal: int | None = None,
        input_ro_path_hint: Path | None = None,
    ) -> SandboxedPdfBatchRenderOutput:
        del input_ro_path_hint
        scratch_dir: Path | None = None
        try:
            rc, manifest_path, stderr_txt, scratch_dir = await self._spawn_child_command(
                input_pdf_bytes=pdf_bytes,
                stdin_payload={
                    "op": "RENDER_BATCH",
                    "unit_indices": list(unit_indices),
                    "simulate_crash_signal": simulate_crash_signal,
                },
            )
            if rc != 0 or manifest_path is None:
                f_kind, diag = classify_child_exit_code(rc, stderr_txt)
                return SandboxedPdfBatchRenderOutput(
                    ok=False,
                    failure_kind=f_kind,
                    exit_code=rc,
                    diagnostic_code=diag,
                )

            def _read_render_outputs() -> tuple[dict[str, object], list[bytes], bytes | None]:
                parsed = json.loads(manifest_path.read_text(encoding="utf-8"))
                if not parsed.get("ok", False):
                    return parsed, [], None
                o_dir = manifest_path.parent
                unit_pngs = [
                    _contained_output_path(o_dir, u_d["png_file"]).read_bytes() for u_d in parsed["units"]
                ]
                r_bytes: bytes | None = None
                r_name = parsed.get("fontless_raster_pdf_file")
                if r_name:
                    r_p = _contained_output_path(o_dir, r_name)
                    if r_p.is_file():
                        r_bytes = r_p.read_bytes()
                return parsed, unit_pngs, r_bytes

            data, unit_png_list, raster_pdf_b = await asyncio.to_thread(_read_render_outputs)
            if not data.get("ok", False):
                diag_err = str(data.get("diagnostic_code") or "RENDER_FAILED")
                is_bomb = "BOMB" in diag_err.upper()
                return SandboxedPdfBatchRenderOutput(
                    ok=False,
                    failure_kind=(
                        SandboxFailureKind.DECOMPRESSION_OR_ZIP_BOMB
                        if is_bomb
                        else SandboxFailureKind.ENCRYPTED_OR_CORRUPT_FILE
                    ),
                    exit_code=0,
                    diagnostic_code=diag_err,
                    seccomp_enforced=bool(data.get("seccomp_enforced", False)),
                )

            units_out: list[SandboxedRenderedPageUnit] = []
            for u_dict, png_b in zip(data["units"], unit_png_list, strict=True):
                spans = tuple(
                    NativePdfTextSpanWitness(
                        text=str(sp["text"]),
                        bbox_bps=NormalizedBBoxBps(**sp["bbox_bps"]),
                        font_name=str(sp.get("font_name", "")),
                        render_mode=int(sp.get("render_mode", 0)),
                        is_annotation=bool(sp.get("is_annotation", False)),
                    )
                    for sp in u_dict.get("native_spans", [])
                )
                vh_raw = u_dict.get("vector_grid_hints", {})
                vh = VectorGridHintsBps(
                    horizontal_rules_y_bps=tuple(int(v) for v in vh_raw.get("horizontal_rules_y_bps", [])),
                    vertical_rules_x_bps=tuple(int(v) for v in vh_raw.get("vertical_rules_x_bps", [])),
                    horizontal_rule_spans_bps=tuple(
                        (int(sp[0]), int(sp[1]), int(sp[2]))
                        for sp in vh_raw.get("horizontal_rule_spans_bps", [])
                        if isinstance(sp, (list, tuple)) and len(sp) == 3
                    ),
                    vertical_rule_spans_bps=tuple(
                        (int(sp[0]), int(sp[1]), int(sp[2]))
                        for sp in vh_raw.get("vertical_rule_spans_bps", [])
                        if isinstance(sp, (list, tuple)) and len(sp) == 3
                    ),
                    cell_rects_bps=tuple(
                        NormalizedBBoxBps(**cb) for cb in vh_raw.get("cell_rects_bps", [])
                    ),
                    image_rects_bps=tuple(
                        NormalizedBBoxBps(**ib) for ib in vh_raw.get("image_rects_bps", [])
                    ),
                    cad_drawing_rects_bps=tuple(
                        NormalizedBBoxBps(**db) for db in vh_raw.get("cad_drawing_rects_bps", [])
                    ),
                    banner_rects_bps=tuple(
                        NormalizedBBoxBps(**bb) for bb in vh_raw.get("banner_rects_bps", [])
                    ),
                    graphic_ink_runs=tuple(
                        (int(rn[0]), int(rn[1]), int(rn[2]), int(rn[3]))
                        for rn in vh_raw.get("graphic_ink_runs", [])
                        if isinstance(rn, (list, tuple)) and len(rn) == 4
                    ),
                )
                annots_out: list[PdfAnnotationWitness] = []
                for aw in u_dict.get("annotation_witnesses", []):
                    rgb_raw = aw.get("rgb_color_bps")
                    rgb_tup = (
                        (int(rgb_raw[0]), int(rgb_raw[1]), int(rgb_raw[2]))
                        if isinstance(rgb_raw, (list, tuple)) and len(rgb_raw) == 3
                        else None
                    )
                    q_boxes = tuple(
                        b
                        for b in (_deserialize_bbox_bps(qb) for qb in aw.get("quad_bboxes_bps", []))
                        if b is not None
                    )
                    annots_out.append(
                        PdfAnnotationWitness(
                            subtype=str(aw.get("subtype", "")),
                            contents_text=str(aw.get("contents_text", "")),
                            author_name=str(aw.get("author_name", "")),
                            subject_label=str(aw.get("subject_label", "")),
                            rgb_color_bps=rgb_tup,
                            quad_bboxes_bps=q_boxes,
                            malformed_geometry_reason=(
                                str(aw["malformed_geometry_reason"])
                                if aw.get("malformed_geometry_reason") is not None
                                else None
                            ),
                        )
                    )
                units_out.append(
                    SandboxedRenderedPageUnit(
                        unit_index=int(u_dict["unit_index"]),
                        unit_sha256=str(u_dict["unit_sha256"]),
                        png_300dpi_bytes=png_b,
                        width_px=int(u_dict["width_px"]),
                        height_px=int(u_dict["height_px"]),
                        effective_dpi=int(u_dict["effective_dpi"]),
                        page_rotation_deg=int(u_dict["page_rotation_deg"]),
                        text_layer_corrupt=bool(u_dict["text_layer_corrupt"]),
                        gibberish_ratio_bps=int(u_dict["gibberish_ratio_bps"]),
                        triggered_signals=tuple(str(s) for s in u_dict.get("triggered_signals", [])),
                        has_invisible_tr3_ghost=bool(u_dict.get("has_invisible_tr3_ghost", False)),
                        shielded_native_text=str(u_dict.get("shielded_native_text", "")),
                        native_spans=spans,
                        vector_grid_hints=vh,
                        annotation_witnesses=tuple(annots_out),
                        raw_annotation_count=int(u_dict.get("raw_annotation_count", len(annots_out))),
                        annotations_truncated=bool(u_dict.get("annotations_truncated", False)),
                    )
                )

            return SandboxedPdfBatchRenderOutput(
                ok=True,
                failure_kind=SandboxFailureKind.NONE,
                exit_code=0,
                diagnostic_code="OK",
                rendered_units=tuple(units_out),
                fontless_raster_pdf_bytes=raster_pdf_b,
                seccomp_enforced=bool(data.get("seccomp_enforced", False)),
            )
        finally:
            await asyncio.to_thread(_cleanup_scratch_dir, scratch_dir)

    async def parse_structured_document_isolated(
        self,
        *,
        raw_bytes: bytes,
        filename_hint: str,
        attachment_depth: int = 0,
        simulate_crash_signal: int | None = None,
    ) -> SandboxedStructuredDocumentOutput:
        scratch_dir: Path | None = None
        try:
            rc, manifest_path, stderr_txt, scratch_dir = await self._spawn_child_command(
                input_pdf_bytes=raw_bytes,
                stdin_payload={
                    "op": "PARSE_STRUCTURED_DOCUMENT",
                    "filename_hint": filename_hint,
                    "attachment_depth": int(attachment_depth),
                    "simulate_crash_signal": simulate_crash_signal,
                },
                input_filename="input_ro.bin",
            )
            if rc != 0 or manifest_path is None:
                f_kind, diag = classify_child_exit_code(rc, stderr_txt)
                return SandboxedStructuredDocumentOutput(
                    ok=False,
                    failure_kind=f_kind,
                    exit_code=rc,
                    diagnostic_code=diag,
                    detected_media_kind=StructuredMediaKind.CSV_TEXT,
                )

            def _read_structured_outputs() -> tuple[dict[str, object], list[bytes], list[bytes]]:
                o_dir = manifest_path.parent
                parsed = json.loads(manifest_path.read_text(encoding="utf-8"))
                imgs = [
                    _contained_output_path(o_dir, img_o["file"]).read_bytes()
                    for img_o in parsed.get("carved_images", [])
                ]
                atts = [
                    _contained_output_path(o_dir, att_o["file"]).read_bytes()
                    for att_o in parsed.get("email_attachments", [])
                ]
                return parsed, imgs, atts

            data, carved_bytes_list, att_bytes_list = await asyncio.to_thread(_read_structured_outputs)
            media_kind = StructuredMediaKind(str(data.get("detected_media_kind", StructuredMediaKind.CSV_TEXT.value)))
            failure_kind = SandboxFailureKind(str(data.get("failure_kind", SandboxFailureKind.NONE.value)))
            advisories = tuple(AirlockAdvisoryCode(str(a)) for a in data.get("advisories", []))
            fragments: list[NormalizedDocumentFragment] = []
            for f_obj in data.get("fragments", []):
                r_obj = f_obj["receipt"]
                fragments.append(
                    NormalizedDocumentFragment(
                        fragment_index=int(f_obj["fragment_index"]),
                        source_locator=str(f_obj["source_locator"]),
                        normalized_text=str(f_obj["normalized_text"]),
                        bbox_bps=_deserialize_bbox_bps(f_obj.get("bbox_bps")),
                        confidence_bps=int(f_obj["confidence_bps"]),
                        receipt=TextNormalizationReceipt(
                            codec_detected=str(r_obj["codec_detected"]),
                            pre_nfkc_degree_fixes=int(r_obj["pre_nfkc_degree_fixes"]),
                            pre_nfkc_minus_fixes=int(r_obj["pre_nfkc_minus_fixes"]),
                            mojibake_repairs=int(r_obj["mojibake_repairs"]),
                            soft_hyphen_fixes=int(r_obj["soft_hyphen_fixes"]),
                            original_sha256=str(r_obj["original_sha256"]),
                        ),
                    )
                )

            carved: list[CarvedEmbeddedImageArtifact] = []
            for img_obj, img_bytes in zip(data.get("carved_images", []), carved_bytes_list, strict=True):
                carved.append(
                    CarvedEmbeddedImageArtifact(
                        source_stream_label=str(img_obj["source_stream_label"]),
                        media_type=str(img_obj["media_type"]),
                        content_sha256=str(img_obj["content_sha256"]),
                        raw_bytes=img_bytes,
                        origin_sheet_or_page=str(img_obj["origin_sheet_or_page"]),
                    )
                )

            attachments: list[ExtractedEmailAttachmentRef] = []
            for att_obj, att_bytes in zip(data.get("email_attachments", []), att_bytes_list, strict=True):
                attachments.append(
                    ExtractedEmailAttachmentRef(
                        filename=str(att_obj["filename"]),
                        content_sha256=str(att_obj["content_sha256"]),
                        byte_size=int(att_obj["byte_size"]),
                        attachment_depth=int(att_obj["attachment_depth"]),
                        raw_bytes=att_bytes,
                    )
                )

            return SandboxedStructuredDocumentOutput(
                ok=bool(data.get("ok", False)),
                failure_kind=failure_kind,
                exit_code=int(data.get("exit_code", 0)),
                diagnostic_code=str(data.get("diagnostic_code", "OK")),
                detected_media_kind=media_kind,
                advisories=advisories,
                fragments=tuple(fragments),
                carved_images=tuple(carved),
                email_attachments=tuple(attachments),
                opaque_sidecar_sheet_names=tuple(str(s) for s in data.get("opaque_sidecar_sheet_names", [])),
                seccomp_enforced=bool(data.get("seccomp_enforced", False)),
            )
        finally:
            await asyncio.to_thread(_cleanup_scratch_dir, scratch_dir)


def _child_entrypoint() -> int:
    """Executed inside the isolated `python -I` child process BEFORE reading byte `0` of untrusted input."""
    # Pre-import C/Python parser modules BEFORE locking `seccomp-BPF` (`openat` on `.pyc` already done)
    from src.adapters.driven.catalog_ingestion.optical_policy_loader import (
        _get_neutral_stratum_alpha_optical_policy,
    )
    from src.adapters.driven.catalog_ingestion.pdfium_rasterizer import (
        inspect_or_unlock_pdf_bytes,
        render_pdf_units_lifo,
    )
    from src.core.shared_kernel.text_normalization import (
        CANONICAL_MOJIBAKE_REPAIR_PAIRS,
        ScientificTextNormalizationRules,
    )

    structured_parser_mod = importlib.import_module(
        "src.adapters.driven.document_intake.legacy_office_and_mail_parser"
    )
    # Pre-warm clean-license structured parser libraries before seccomp-BPF restricts syscalls
    for _preload_name in ("docx", "openpyxl", "xlrd", "olefile", "oxmsg", "ezdxf", "defusedxml.ElementTree", "PIL.Image"):
        try:
            importlib.import_module(_preload_name)
        except Exception as preload_exc:
            _LOGGER.warning("Optional parser preload skipped for %s: %s", _preload_name, preload_exc)

    seccomp_active = lock_down_untrusted_parser_child()
    if seccomp_missing_blocks_child(seccomp_active):
        sys.stderr.write("FATAL_SECCOMP_NOT_ENFORCED\n")
        return SECCOMP_NOT_ENFORCED_EXIT_CODE

    if len(sys.argv) < 3:
        sys.stderr.write("Missing input_ro_path and out_dir arguments.\n")
        return 2

    input_path = Path(sys.argv[1])
    out_dir = Path(sys.argv[2])
    spec = json.loads(sys.stdin.buffer.read().decode("utf-8"))

    # Verify zero secret inheritance inside child process (`Q-S1P-13` defense-in-depth self-check)
    for forbidden_prefix in ("AZURE_", "DATABASE_", "ENTRA_", "OPENAI_", "IDENTITY_HEADER", "MSI_SECRET"):
        if any(k.upper().startswith(forbidden_prefix) for k in os.environ):
            sys.stderr.write(f"FATAL_CHILD_ENV_LEAK:{forbidden_prefix}\n")
            return 99

    sim_sig = spec.get("simulate_crash_signal")
    if sim_sig is not None:
        sig_num = abs(int(sim_sig))
        if os.name != "nt":
            os.kill(os.getpid(), sig_num if sig_num in (signal.SIGSEGV, signal.SIGABRT) else signal.SIGSEGV)
        return -sig_num

    raw_pdf = input_path.read_bytes()
    op = str(spec.get("op") or "INSPECT_ENVELOPE")

    if op == "INSPECT_ENVELOPE":
        pw = spec.get("ephemeral_passphrase")
        env_verdict, unlocked_b = inspect_or_unlock_pdf_bytes(
            raw_pdf,
            ephemeral_passphrase=str(pw) if pw is not None else None,
        )
        unlocked_fname: str | None = None
        if unlocked_b is not None:
            unlocked_fname = "unlocked.pdf"
            (out_dir / unlocked_fname).write_bytes(unlocked_b)
        manifest = {
            "ok": env_verdict.verdict in (EnvelopeVerdictKind.UNENCRYPTED, EnvelopeVerdictKind.OWNER_DRM_CLEARED),
            "seccomp_enforced": seccomp_active,
            "envelope": {
                "verdict": env_verdict.verdict.value,
                "page_count": env_verdict.page_count,
                "retryable": env_verdict.retryable,
                "detail_code": env_verdict.detail_code,
                "has_javascript_or_launch": env_verdict.has_javascript_or_launch,
                "max_form_depth_seen": env_verdict.max_form_depth_seen,
                "max_image_pixels_seen": env_verdict.max_image_pixels_seen,
            },
            "unlocked_pdf_file": unlocked_fname,
        }
        (out_dir / "manifest.json").write_text(json.dumps(manifest, separators=(",", ":")), encoding="utf-8")
        return 0

    if op == "RENDER_BATCH":
        env_verdict, unlocked_b = inspect_or_unlock_pdf_bytes(raw_pdf)
        if env_verdict.verdict not in (EnvelopeVerdictKind.UNENCRYPTED, EnvelopeVerdictKind.OWNER_DRM_CLEARED):
            (out_dir / "manifest.json").write_text(
                json.dumps(
                    {
                        "ok": False,
                        "seccomp_enforced": seccomp_active,
                        "diagnostic_code": env_verdict.detail_code,
                    },
                    separators=(",", ":"),
                ),
                encoding="utf-8",
            )
            return 0

        eff_bytes = unlocked_b if unlocked_b is not None else raw_pdf
        unit_indices = tuple(int(i) for i in spec.get("unit_indices", []))
        neutral_pol = _get_neutral_stratum_alpha_optical_policy()
        units, fontless_pdf = render_pdf_units_lifo(
            eff_bytes,
            unit_indices,
            build_fontless_raster_pdf=True,
            policy=neutral_pol,
        )

        units_json: list[dict[str, object]] = []
        for u in units:
            png_fname = f"page_{u.unit_index:04d}.png"
            (out_dir / png_fname).write_bytes(u.png_300dpi_bytes)
            units_json.append(
                {
                    "unit_index": u.unit_index,
                    "unit_sha256": u.unit_sha256,
                    "png_file": png_fname,
                    "width_px": u.width_px,
                    "height_px": u.height_px,
                    "effective_dpi": u.effective_dpi,
                    "page_rotation_deg": u.page_rotation_deg,
                    "text_layer_corrupt": u.text_layer_corrupt,
                    "gibberish_ratio_bps": u.gibberish_ratio_bps,
                    "triggered_signals": list(u.triggered_signals),
                    "has_invisible_tr3_ghost": u.has_invisible_tr3_ghost,
                    "shielded_native_text": u.shielded_native_text,
                    "native_spans": [asdict(sp) for sp in u.native_spans],
                    "vector_grid_hints": asdict(u.vector_grid_hints),
                    "annotation_witnesses": [asdict(aw) for aw in u.annotation_witnesses],
                    "raw_annotation_count": u.raw_annotation_count,
                    "annotations_truncated": u.annotations_truncated,
                }
            )

        rpdf_fname: str | None = None
        if fontless_pdf is not None:
            rpdf_fname = "batch_raster_300dpi.pdf"
            (out_dir / rpdf_fname).write_bytes(fontless_pdf)

        (out_dir / "manifest.json").write_text(
            json.dumps(
                {
                    "ok": True,
                    "seccomp_enforced": seccomp_active,
                    "units": units_json,
                    "fontless_raster_pdf_file": rpdf_fname,
                },
                separators=(",", ":"),
            ),
            encoding="utf-8",
        )
        return 0

    if op == "PARSE_STRUCTURED_DOCUMENT":
        filename_hint = str(spec.get("filename_hint") or "document.bin")
        attachment_depth = int(spec.get("attachment_depth") or 0)
        neutral_pol = _get_neutral_stratum_alpha_optical_policy()
        neutral_rules = ScientificTextNormalizationRules(
            fake_degree_before_temp_regex=neutral_pol.fake_degree_before_temp_regex,
            header_temp_fake_degree_regex=neutral_pol.header_temp_fake_degree_regex,
            angular_fake_degree_regex=neutral_pol.angular_fake_degree_regex,
            cryo_minus_before_digit_regex=neutral_pol.cryo_minus_before_digit_regex,
            mojibake_repair_pairs=CANONICAL_MOJIBAKE_REPAIR_PAIRS,
        )
        parsed = structured_parser_mod.parse_structured_document_bytes(
            raw_pdf,
            filename_hint=filename_hint,
            attachment_depth=attachment_depth,
            rules=neutral_rules,
        )
        carved_json: list[dict[str, object]] = []
        for idx, img in enumerate(parsed.carved_images):
            img_fname = f"carved_{idx:04d}.bin"
            (out_dir / img_fname).write_bytes(img.raw_bytes)
            carved_json.append(
                {
                    "source_stream_label": img.source_stream_label,
                    "media_type": img.media_type,
                    "content_sha256": img.content_sha256,
                    "origin_sheet_or_page": img.origin_sheet_or_page,
                    "file": img_fname,
                }
            )
        att_json: list[dict[str, object]] = []
        for idx, att in enumerate(parsed.email_attachments):
            att_fname = f"att_{idx:04d}.bin"
            (out_dir / att_fname).write_bytes(att.raw_bytes)
            att_json.append(
                {
                    "filename": att.filename,
                    "content_sha256": att.content_sha256,
                    "byte_size": att.byte_size,
                    "attachment_depth": att.attachment_depth,
                    "file": att_fname,
                }
            )
        manifest_payload = {
            "ok": parsed.ok,
            "failure_kind": parsed.failure_kind.value,
            "exit_code": parsed.exit_code,
            "diagnostic_code": parsed.diagnostic_code,
            "detected_media_kind": parsed.detected_media_kind.value,
            "advisories": [a.value for a in parsed.advisories],
            "fragments": [asdict(f) for f in parsed.fragments],
            "carved_images": carved_json,
            "email_attachments": att_json,
            "opaque_sidecar_sheet_names": list(parsed.opaque_sidecar_sheet_names),
            "seccomp_enforced": seccomp_active,
        }
        (out_dir / "manifest.json").write_text(
            json.dumps(manifest_payload, separators=(",", ":"), ensure_ascii=False),
            encoding="utf-8",
        )
        return 0

    if op == "RENDER_WEASYPRINT_HTML":
        max_pdf_pages = max(1, int(spec.get("max_pdf_pages") or 80))
        sim_sleep_s = float(spec.get("simulate_sleep_seconds") or 0.0)
        if sim_sleep_s > 0.0:
            import time as _time

            _time.sleep(sim_sleep_s)

        html_text = raw_pdf.decode("utf-8", errors="replace")
        os.environ["XDG_CACHE_HOME"] = str(out_dir)
        from src.adapters.driven.security.weasyprint_ssrf_guard import (
            WeasyPrintSsrfBlockedError,
            build_weasyprint_url_fetcher,
        )

        try:
            import weasyprint  # noqa: PLC0415
            from weasyprint.urls import FatalURLFetchingError  # noqa: PLC0415
        except Exception as imp_exc:
            (out_dir / "manifest.json").write_text(
                json.dumps(
                    {
                        "ok": False,
                        "seccomp_enforced": seccomp_active,
                        "error_code": "WEASYPRINT_NATIVE_LIB_UNAVAILABLE",
                        "message": f"{type(imp_exc).__name__}: {imp_exc}",
                    },
                    separators=(",", ":"),
                ),
                encoding="utf-8",
            )
            return 0

        try:
            doc = weasyprint.HTML(
                string=html_text,
                url_fetcher=build_weasyprint_url_fetcher(),
            ).render()
            page_count = len(doc.pages)
            if page_count > max_pdf_pages:
                (out_dir / "manifest.json").write_text(
                    json.dumps(
                        {
                            "ok": False,
                            "seccomp_enforced": seccomp_active,
                            "error_code": "WEASYPRINT_PAGE_CAP_EXCEEDED",
                            "page_count": page_count,
                            "max_pdf_pages": max_pdf_pages,
                            "message": f"Rendered page count ({page_count}) exceeds MAX_PDF_PAGES ({max_pdf_pages}).",
                        },
                        separators=(",", ":"),
                    ),
                    encoding="utf-8",
                )
                return 0
            pdf_out = doc.write_pdf()
            assert pdf_out is not None
            pdf_fname = "rendered.pdf"
            (out_dir / pdf_fname).write_bytes(bytes(pdf_out))
            (out_dir / "manifest.json").write_text(
                json.dumps(
                    {
                        "ok": True,
                        "seccomp_enforced": seccomp_active,
                        "page_count": page_count,
                        "pdf_file": pdf_fname,
                    },
                    separators=(",", ":"),
                ),
                encoding="utf-8",
            )
            return 0
        except (WeasyPrintSsrfBlockedError, FatalURLFetchingError) as ssrf_exc:
            inner = getattr(ssrf_exc, "inner", ssrf_exc)
            (out_dir / "manifest.json").write_text(
                json.dumps(
                    {
                        "ok": False,
                        "seccomp_enforced": seccomp_active,
                        "error_code": "WEASYPRINT_SSRF_BLOCKED",
                        "message": str(inner),
                    },
                    separators=(",", ":"),
                ),
                encoding="utf-8",
            )
            return 0
        except Exception as ren_exc:
            (out_dir / "manifest.json").write_text(
                json.dumps(
                    {
                        "ok": False,
                        "seccomp_enforced": seccomp_active,
                        "error_code": "WEASYPRINT_RENDER_ERROR",
                        "message": f"{type(ren_exc).__name__}: {ren_exc}",
                    },
                    separators=(",", ":"),
                ),
                encoding="utf-8",
            )
            return 0

    sys.stderr.write(f"Unsupported sandbox op: {op}\n")
    return 3


def _weasyprint_child_entrypoint() -> int:
    """Dedicated isolated `python -I` WeasyPrint child: preloads Pango/WeasyPrint BEFORE locking seccomp-BPF."""
    if len(sys.argv) < 3:
        sys.stderr.write("Missing input_ro_path and out_dir arguments.\n")
        return 2

    input_path = Path(sys.argv[1])
    out_dir = Path(sys.argv[2])

    # Verify zero secret inheritance before loading any native libraries
    for forbidden_prefix in ("AZURE_", "DATABASE_", "ENTRA_", "OPENAI_", "IDENTITY_HEADER", "MSI_SECRET"):
        if any(k.upper().startswith(forbidden_prefix) for k in os.environ):
            sys.stderr.write(f"FATAL_CHILD_ENV_LEAK:{forbidden_prefix}\n")
            return 99

    # Keep Fontconfig cache warm across renders instead of rescanning all system fonts into an empty temp dir
    fc_cache_dir = Path(tempfile.gettempdir()) / "qwp_fc_cache"
    try:
        fc_cache_dir.mkdir(parents=True, exist_ok=True)
        os.environ["XDG_CACHE_HOME"] = str(fc_cache_dir)
    except OSError:
        os.environ["XDG_CACHE_HOME"] = str(out_dir)

    from src.adapters.driven.security.weasyprint_ssrf_guard import (
        WeasyPrintSsrfBlockedError,
        build_weasyprint_url_fetcher,
    )

    weasyprint_mod: object | None = None
    fatal_url_err_cls: type[Exception] | None = None
    import_err_msg: str | None = None
    try:
        import weasyprint as _wp  # noqa: PLC0415
        from weasyprint.urls import FatalURLFetchingError as _FatalUrlErr  # noqa: PLC0415

        weasyprint_mod = _wp
        fatal_url_err_cls = _FatalUrlErr
    except Exception as imp_exc:
        import_err_msg = f"{type(imp_exc).__name__}: {imp_exc}"

    from PIL import Image

    Image.MAX_IMAGE_PIXELS = MAX_EMBEDDED_IMAGE_PIXELS
    _apply_posix_rlimits_if_available(nofile_limit=256, address_space_bytes=1024 * 1024 * 1024)
    seccomp_active = install_unprivileged_seccomp_no_net_no_exec_filter()
    if seccomp_missing_blocks_child(seccomp_active):
        sys.stderr.write("FATAL_SECCOMP_NOT_ENFORCED\n")
        return SECCOMP_NOT_ENFORCED_EXIT_CODE

    spec = json.loads(sys.stdin.buffer.read().decode("utf-8"))
    max_pdf_pages = max(1, int(spec.get("max_pdf_pages") or 80))
    sim_sleep_s = float(spec.get("simulate_sleep_seconds") or 0.0)
    if sim_sleep_s > 0.0:
        import time as _time

        _time.sleep(sim_sleep_s)

    if weasyprint_mod is None or fatal_url_err_cls is None:
        (out_dir / "manifest.json").write_text(
            json.dumps(
                {
                    "ok": False,
                    "seccomp_enforced": seccomp_active,
                    "error_code": "WEASYPRINT_NATIVE_LIB_UNAVAILABLE",
                    "message": import_err_msg or "WeasyPrint unavailable",
                },
                separators=(",", ":"),
            ),
            encoding="utf-8",
        )
        return 0

    html_text = input_path.read_bytes().decode("utf-8", errors="replace")
    try:
        doc = weasyprint_mod.HTML(  # type: ignore[attr-defined]
            string=html_text,
            url_fetcher=build_weasyprint_url_fetcher(),
        ).render()
        page_count = len(doc.pages)
        if page_count > max_pdf_pages:
            (out_dir / "manifest.json").write_text(
                json.dumps(
                    {
                        "ok": False,
                        "seccomp_enforced": seccomp_active,
                        "error_code": "WEASYPRINT_PAGE_CAP_EXCEEDED",
                        "page_count": page_count,
                        "max_pdf_pages": max_pdf_pages,
                        "message": f"Rendered page count ({page_count}) exceeds MAX_PDF_PAGES ({max_pdf_pages}).",
                    },
                    separators=(",", ":"),
                ),
                encoding="utf-8",
            )
            return 0
        pdf_out = doc.write_pdf()
        assert pdf_out is not None
        pdf_fname = "rendered.pdf"
        (out_dir / pdf_fname).write_bytes(bytes(pdf_out))
        (out_dir / "manifest.json").write_text(
            json.dumps(
                {
                    "ok": True,
                    "seccomp_enforced": seccomp_active,
                    "page_count": page_count,
                    "pdf_file": pdf_fname,
                },
                separators=(",", ":"),
            ),
            encoding="utf-8",
        )
        return 0
    except (WeasyPrintSsrfBlockedError, fatal_url_err_cls) as ssrf_exc:
        inner = getattr(ssrf_exc, "inner", ssrf_exc)
        (out_dir / "manifest.json").write_text(
            json.dumps(
                {
                    "ok": False,
                    "seccomp_enforced": seccomp_active,
                    "error_code": "WEASYPRINT_SSRF_BLOCKED",
                    "message": str(inner),
                },
                separators=(",", ":"),
            ),
            encoding="utf-8",
        )
        return 0
    except Exception as ren_exc:
        (out_dir / "manifest.json").write_text(
            json.dumps(
                {
                    "ok": False,
                    "seccomp_enforced": seccomp_active,
                    "error_code": "WEASYPRINT_RENDER_ERROR",
                    "message": f"{type(ren_exc).__name__}: {ren_exc}",
                },
                separators=(",", ":"),
            ),
            encoding="utf-8",
        )
        return 0


def run_isolated_weasyprint_render_subprocess(
    *,
    html_text: str,
    max_pdf_pages: int = 80,
    wall_timeout_seconds: float = 15.0,
    simulate_sleep_seconds: float = 0.0,
) -> dict[str, object]:
    """Executes `WeasyPrint` `.render()` + page-cap + `.write_pdf()` inside a killable `python -I` bulkhead.

    Reuses `M1-05`'s exact `SCRUBBED_CHILD_ENV`, Linux `seccomp-BPF`, `RLIMIT`s, read-only input mount,
    and hard `proc.kill()` wall-clock timeout so hostile CSS/HTML can never hang the FastAPI gateway.
    """
    import subprocess

    scratch_dir = Path(tempfile.mkdtemp(prefix="qwp_"))
    try:
        input_html_path = scratch_dir / "input_ro.html"
        input_html_path.write_bytes(html_text.encode("utf-8"))
        try:
            input_html_path.chmod(0o444)
        except OSError as chmod_exc:
            _LOGGER.warning("Failed setting read-only mode on WeasyPrint input %s: %s", input_html_path, chmod_exc)
        out_dir = scratch_dir / "out"
        out_dir.mkdir(parents=True, exist_ok=True)

        extra_paths = [str(REPO_ROOT)]
        win_site = REPO_ROOT / ".venv" / "Lib" / "site-packages"
        if win_site.is_dir():
            extra_paths.append(str(win_site))
        posix_lib = REPO_ROOT / ".venv" / "lib"
        if posix_lib.is_dir():
            for cand_site in sorted(posix_lib.glob("python*/site-packages")):
                if cand_site.is_dir():
                    extra_paths.append(str(cand_site))
        bootstrap_code = (
            f"import sys; sys.path[:0] = {extra_paths!r}; "
            "from src.adapters.driven.catalog_ingestion.sandbox_runner import _weasyprint_child_entrypoint; "
            "raise SystemExit(_weasyprint_child_entrypoint())"
        )
        cmd_args = [
            sys.executable,
            "-I",
            "-c",
            bootstrap_code,
            str(input_html_path),
            str(out_dir),
        ]
        stdin_bytes = json.dumps(
            {
                "op": "RENDER_WEASYPRINT_HTML",
                "max_pdf_pages": int(max_pdf_pages),
                "simulate_sleep_seconds": float(simulate_sleep_seconds),
            },
            separators=(",", ":"),
        ).encode("utf-8")
        child_env = build_scrubbed_child_env()

        popen_kwargs: dict[str, object] = {
            "stdin": subprocess.PIPE,
            "stdout": subprocess.PIPE,
            "stderr": subprocess.PIPE,
            "env": child_env,
        }
        if os.name != "nt":
            popen_kwargs["close_fds"] = True
            popen_kwargs["start_new_session"] = True

        proc = subprocess.Popen(cmd_args, **popen_kwargs)
        try:
            _stdout_b, stderr_b = proc.communicate(
                input=stdin_bytes,
                timeout=max(0.1, float(wall_timeout_seconds)),
            )
        except subprocess.TimeoutExpired:
            try:
                proc.kill()
            except Exception as kill_exc:
                _LOGGER.warning("WeasyPrint timeout kill warning: %s", kill_exc)
            stderr_tail = ""
            try:
                _to_out, to_err = proc.communicate(timeout=5.0)
                stderr_tail = (to_err or b"").decode("utf-8", errors="replace").strip()[:400]
            except Exception as wait_exc:
                _LOGGER.warning("WeasyPrint timeout drain warning: %s", wait_exc)
            msg = f"WeasyPrint sandbox subprocess exceeded {wall_timeout_seconds:.1f}s wall-clock timeout and was killed."
            if stderr_tail:
                msg = f"{msg} stderr={stderr_tail}"
            return {
                "ok": False,
                "error_code": "WEASYPRINT_RENDER_TIMEOUT",
                "message": msg,
            }

        manifest_path = out_dir / "manifest.json"
        if proc.returncode != 0 or not manifest_path.is_file():
            stderr_txt = (stderr_b or b"").decode("utf-8", errors="replace")[:800]
            return {
                "ok": False,
                "error_code": "WEASYPRINT_SANDBOX_EXIT_ERROR",
                "exit_code": proc.returncode,
                "message": f"WeasyPrint sandbox exited rc={proc.returncode}: {stderr_txt}",
            }

        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        if manifest.get("ok") and manifest.get("pdf_file"):
            pdf_path = _contained_output_path(out_dir, manifest["pdf_file"])
            if pdf_path.is_file():
                manifest["pdf_bytes"] = pdf_path.read_bytes()
        return manifest
    finally:
        _cleanup_scratch_dir(scratch_dir)


if __name__ == "__main__":
    raise SystemExit(_child_entrypoint())
