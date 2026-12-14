"""Bounded local Python evaluator. No Docker, network, SaaS, or host exec/eval API."""
from dataclasses import dataclass
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import shutil

RUNTIME = Path(__file__).with_name("sandbox_runtime.py")
SUPPORTED = {"python"}
RUNTIME_COMMANDS = {"cpp": "g++", "java": "javac", "javascript": "node"}

def runtime_status() -> dict[str, dict[str, str | bool]]:
    status = {"python": {"available": True, "diagnostic": "Enabled: restricted local Python runtime."}}
    for language, command in RUNTIME_COMMANDS.items():
        installed = shutil.which(command)
        status[language] = {
            "available": False,
            "diagnostic": (f"{command} is installed, but execution remains disabled until an OS-level sandbox is configured."
                           if installed else f"{command} was not found; install the local runtime to make it detectable. Execution also requires an OS-level sandbox."),
        }
    return status

@dataclass
class CaseResult:
    status: str
    runtime_ms: int
    output: str = ""
    memory_kb: int | None = None
    stdout: str = ""


def run_case(language: str, source: str, input_data: str, expected: str, timeout_ms: int) -> CaseResult:
    if language not in SUPPORTED:
        diagnostic = runtime_status().get(language, {"diagnostic": f"Unsupported language: {language}."})["diagnostic"]
        return CaseResult("CE", 0, str(diagnostic))
    with tempfile.TemporaryDirectory(prefix="campusprep-local-judge-") as tmp:
        env = {"PYTHONIOENCODING": "utf-8", "PYTHONHASHSEED": "0"}
        for key in ("SYSTEMROOT", "WINDIR", "TEMP", "TMP"):
            if os.environ.get(key): env[key] = os.environ[key]
        command = [sys.executable, "-I", "-S", str(RUNTIME)]
        kwargs = {"cwd": tmp, "env": env, "stdin": subprocess.PIPE, "stdout": subprocess.PIPE, "stderr": subprocess.PIPE, "text": True, "encoding": "utf-8", "errors": "replace", "close_fds": True}
        if os.name != "nt":
            import resource
            def limits():
                resource.setrlimit(resource.RLIMIT_CPU, (max(1, timeout_ms // 1000 + 1), max(2, timeout_ms // 1000 + 2)))
                resource.setrlimit(resource.RLIMIT_AS, (128 * 1024 * 1024, 128 * 1024 * 1024))
                resource.setrlimit(resource.RLIMIT_FSIZE, (1024 * 1024, 1024 * 1024))
                resource.setrlimit(resource.RLIMIT_NOFILE, (16, 16))
            kwargs["preexec_fn"] = limits
        else:
            # The runtime waits for its JSON payload. Assign the suspended workload
            # to a Windows Job Object before releasing user code.
            kwargs["creationflags"] = subprocess.CREATE_NEW_PROCESS_GROUP | getattr(subprocess, "CREATE_BREAKAWAY_FROM_JOB", 0x01000000)
        started = time.monotonic()
        process = subprocess.Popen(command, **kwargs)
        job = None
        memory_kb = None
        if os.name == "nt":
            try: job = _assign_windows_job(process)
            except OSError:
                # Some managed Windows hosts place the API in a non-breakaway
                # job. Keep the restricted AST runtime and enforce a hard kill
                # threshold by polling the child process memory.
                job = None
        payload = json.dumps({"source": source, "input": input_data}).replace("\n", "\\n")
        try:
            if os.name == "nt":
                stdout, stderr, timed_out, memory_exceeded, memory_kb = _monitor_windows_process(process, payload, timeout_ms)
                if timed_out or memory_exceeded:
                    process.kill(); process.communicate(); _close_job(job)
                    return CaseResult("MLE" if memory_exceeded else "TLE", timeout_ms, "Memory limit exceeded" if memory_exceeded else "Time limit exceeded",memory_kb)
            else:
                stdout, stderr = process.communicate(payload, timeout=timeout_ms / 1000)
        except subprocess.TimeoutExpired:
            process.kill(); process.communicate(); _close_job(job)
            return CaseResult("TLE", timeout_ms, "Time limit exceeded")
        _close_job(job)
        elapsed = round((time.monotonic() - started) * 1000)
        if process.returncode == 124: return CaseResult("MLE", elapsed, "Memory limit exceeded")
        if process.returncode == 125: return CaseResult("CE", elapsed, stderr[-3000:] or "Rejected unsafe Python syntax")
        stderr,measured_memory_kb=_extract_memory(stderr)
        memory_kb=measured_memory_kb or memory_kb
        if process.returncode != 0: return CaseResult("RE", elapsed, stderr[-3000:] or f"Runtime error (exit code {process.returncode})",memory_kb,stdout)
        if stdout.strip() != expected.strip(): return CaseResult("WA", elapsed, "Output did not match expected output",memory_kb,stdout)
        return CaseResult("AC", elapsed, "Accepted",memory_kb,stdout)


def _assign_windows_job(process):
    import ctypes
    from ctypes import wintypes
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.CreateJobObjectW.argtypes = (ctypes.c_void_p, wintypes.LPCWSTR)
    kernel.CreateJobObjectW.restype = wintypes.HANDLE
    kernel.SetInformationJobObject.argtypes = (wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD)
    kernel.SetInformationJobObject.restype = wintypes.BOOL
    kernel.AssignProcessToJobObject.argtypes = (wintypes.HANDLE, wintypes.HANDLE)
    kernel.AssignProcessToJobObject.restype = wintypes.BOOL
    kernel.CloseHandle.argtypes = (wintypes.HANDLE,)
    kernel.CloseHandle.restype = wintypes.BOOL
    class IO_COUNTERS(ctypes.Structure):
        _fields_ = [(name, ctypes.c_ulonglong) for name in ("ReadOperationCount", "WriteOperationCount", "OtherOperationCount", "ReadTransferCount", "WriteTransferCount", "OtherTransferCount")]
    class BASIC(ctypes.Structure):
        _fields_ = [("PerProcessUserTimeLimit", ctypes.c_longlong), ("PerJobUserTimeLimit", ctypes.c_longlong), ("LimitFlags", wintypes.DWORD), ("MinimumWorkingSetSize", ctypes.c_size_t), ("MaximumWorkingSetSize", ctypes.c_size_t), ("ActiveProcessLimit", wintypes.DWORD), ("Affinity", ctypes.c_size_t), ("PriorityClass", wintypes.DWORD), ("SchedulingClass", wintypes.DWORD)]
    class EXTENDED(ctypes.Structure):
        _fields_ = [("BasicLimitInformation", BASIC), ("IoInfo", IO_COUNTERS), ("ProcessMemoryLimit", ctypes.c_size_t), ("JobMemoryLimit", ctypes.c_size_t), ("PeakProcessMemoryUsed", ctypes.c_size_t), ("PeakJobMemoryUsed", ctypes.c_size_t)]
    job = kernel.CreateJobObjectW(None, None)
    if not job: raise OSError(ctypes.get_last_error(), "CreateJobObject failed")
    limits = EXTENDED(); limits.BasicLimitInformation.LimitFlags = 0x00000100 | 0x00002000 | 0x00000008
    limits.ProcessMemoryLimit = 128 * 1024 * 1024
    if not kernel.SetInformationJobObject(job, 9, ctypes.byref(limits), ctypes.sizeof(limits)):
        error=ctypes.get_last_error();kernel.CloseHandle(job);raise OSError(error,"Could not set Windows sandbox resource limits")
    if not kernel.AssignProcessToJobObject(job, wintypes.HANDLE(int(process._handle))):
        error=ctypes.get_last_error();kernel.CloseHandle(job);raise OSError(error,"Could not assign process to Windows sandbox job")
    return job


def _close_job(job):
    if job:
        import ctypes
        ctypes.WinDLL("kernel32", use_last_error=True).CloseHandle(job)

def _monitor_windows_process(process, payload, timeout_ms):
    import ctypes
    from ctypes import wintypes
    class COUNTERS(ctypes.Structure):
        _fields_ = [("cb", wintypes.DWORD), ("PageFaultCount", wintypes.DWORD), ("PeakWorkingSetSize", ctypes.c_size_t), ("WorkingSetSize", ctypes.c_size_t), ("QuotaPeakPagedPoolUsage", ctypes.c_size_t), ("QuotaPagedPoolUsage", ctypes.c_size_t), ("QuotaPeakNonPagedPoolUsage", ctypes.c_size_t), ("QuotaNonPagedPoolUsage", ctypes.c_size_t), ("PagefileUsage", ctypes.c_size_t), ("PeakPagefileUsage", ctypes.c_size_t)]
    psapi=ctypes.WinDLL("psapi",use_last_error=True); counters=COUNTERS();counters.cb=ctypes.sizeof(counters)
    deadline=time.monotonic()+timeout_ms/1000;peak_kb=0
    first=True
    while True:
        try:
            out,err=process.communicate(input=payload if first else None,timeout=.01)
            if psapi.GetProcessMemoryInfo(wintypes.HANDLE(int(process._handle)),ctypes.byref(counters),counters.cb):
                peak_kb=max(peak_kb,counters.PeakPagefileUsage//1024)
            return out,err,False,False,peak_kb
        except subprocess.TimeoutExpired:
            first=False
        if process.poll() is None:
            if time.monotonic()>=deadline:return "", "", True, False,peak_kb
            if psapi.GetProcessMemoryInfo(wintypes.HANDLE(int(process._handle)),ctypes.byref(counters),counters.cb):
                peak_kb=max(peak_kb,counters.PeakPagefileUsage//1024)
                if max(counters.WorkingSetSize,counters.PagefileUsage)>128*1024*1024:return "", "", False, True,peak_kb
        time.sleep(.01)

def _extract_memory(stderr):
    marker="\n__JUDGE_MEMORY_KB__="
    if marker not in stderr:return stderr,None
    message,value=stderr.rsplit(marker,1)
    try:return message,int(value.strip().splitlines()[0])
    except (ValueError,IndexError):return message,None
