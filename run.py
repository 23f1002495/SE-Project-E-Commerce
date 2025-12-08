

import os
import platform
import shutil
import signal
import socket
import subprocess
import sys
import time
from pathlib import Path
from typing import List, Optional


ROOT_DIR = Path(__file__).resolve().parent
VENV_DIR = ROOT_DIR / ".venv"
if os.name == "nt":
    VENV_PYTHON = VENV_DIR / "Scripts" / "python.exe"
    VENV_PIP = VENV_DIR / "Scripts" / "pip.exe"
else:
    VENV_PYTHON = VENV_DIR / "bin" / "python"
    VENV_PIP = VENV_DIR / "bin" / "pip"
REQUIREMENTS_FILE = ROOT_DIR / "requirements.txt"

BACKEND_DIR = ROOT_DIR / "Backend"
FRONTEND_DIR = ROOT_DIR / "Frontend" / "SE"
DB_CANDIDATES = [
    BACKEND_DIR / "app.db",
    BACKEND_DIR / "instance" / "app.db",
    ROOT_DIR / "instance" / "app.db",
    ROOT_DIR / "app.db",
]
PREFERRED_BACKEND_PORTS = [5050]
FRONTEND_PORT = 8000


def log(message: str) -> None:
    print(f"[run.py] {message}", flush=True)


def create_venv() -> None:
    """Create virtual environment if it doesn't exist."""
    if VENV_DIR.exists():
        log(f"Virtual environment already exists at {VENV_DIR}")
        return
    
    log(f"Creating virtual environment at {VENV_DIR}...")
    try:
        subprocess.run(
            [sys.executable, "-m", "venv", str(VENV_DIR)],
            check=True,
            cwd=str(ROOT_DIR),
        )
        log("Virtual environment created successfully.")
    except subprocess.CalledProcessError as exc:
        raise RuntimeError(f"Failed to create virtual environment: {exc}")


def _pip_works() -> bool:
    """Return True if `python -m pip --version` succeeds inside the venv."""
    try:
        subprocess.run(
            [str(VENV_PYTHON), "-m", "pip", "--version"],
            check=True,
            cwd=str(ROOT_DIR),
            capture_output=True,
        )
        return True
    except subprocess.CalledProcessError:
        return False


def ensure_venv_tools() -> None:
    """Ensure the virtual environment has a working pip installation."""
    if _pip_works():
        return

    log("pip module missing inside virtual environment. Attempting to bootstrap via ensurepip...")
    try:
        subprocess.run(
            [str(VENV_PYTHON), "-m", "ensurepip", "--upgrade"],
            check=True,
            cwd=str(ROOT_DIR),
        )
    except subprocess.CalledProcessError:
        log("ensurepip failed or is unavailable in this Python build.")

    if _pip_works():
        return

    # Fallback: download get-pip.py and run it inside the venv
    log("Attempting fallback bootstrap by downloading get-pip.py...")
    try:
        import urllib.request
        import tempfile

        with tempfile.TemporaryDirectory() as td:
            gp_path = Path(td) / "get-pip.py"
            url = "https://bootstrap.pypa.io/get-pip.py"
            try:
                urllib.request.urlretrieve(url, str(gp_path))
            except Exception as exc:  # pragma: no cover - network dependent
                raise RuntimeError(f"Failed to download get-pip.py: {exc}")

            try:
                subprocess.run(
                    [str(VENV_PYTHON), str(gp_path)],
                    check=True,
                    cwd=str(ROOT_DIR),
                )
            except subprocess.CalledProcessError as exc:
                raise RuntimeError(f"get-pip.py failed to install pip: {exc}")

    except Exception as exc:  # pragma: no cover - network or platform dependent
        raise RuntimeError(f"Unable to bootstrap pip in the virtual environment: {exc}")

    if not _pip_works():
        raise RuntimeError("pip is still missing from the virtual environment after fallback bootstrapping.")


def install_requirements() -> None:
    """Install Python requirements in the virtual environment."""
    ensure_venv_tools()

    if not REQUIREMENTS_FILE.exists():
        log(f"Warning: requirements.txt not found at {REQUIREMENTS_FILE}")
        return
    
    # Upgrade pip first
    log("Upgrading pip...")
    try:
        subprocess.run(
            [str(VENV_PYTHON), "-m", "pip", "install", "--upgrade", "pip"],
            check=True,
            cwd=str(ROOT_DIR),
            capture_output=True,
        )
    except subprocess.CalledProcessError:
        log("Warning: Failed to upgrade pip, continuing anyway...")
    
    log(f"Installing Python requirements from {REQUIREMENTS_FILE}...")
    try:
        subprocess.run(
            [str(VENV_PYTHON), "-m", "pip", "install", "-r", str(REQUIREMENTS_FILE)],
            check=True,
            cwd=str(ROOT_DIR),
        )
        log("Python requirements installed successfully.")
    except subprocess.CalledProcessError as exc:
        log(f"Warning: Failed to install some Python requirements: {exc}\nContinuing bootstrap without all Python dependencies installed.")
        # Try to at least install python-dotenv (used by Backend/app.py) as a fallback
        if _pip_works():
            try:
                log("Attempting to install 'python-dotenv' as a minimal fallback dependency...")
                subprocess.run(
                    [str(VENV_PYTHON), "-m", "pip", "install", "python-dotenv"],
                    check=True,
                    cwd=str(ROOT_DIR),
                )
                log("'python-dotenv' installed successfully.")
            except subprocess.CalledProcessError:
                log("Warning: Failed to install 'python-dotenv' fallback dependency.")
        else:
            log("pip is not available in the venv; cannot install fallback packages.")
        # Do not abort the entire bootstrap; allow later steps to continue.
        return


def install_frontend_dependencies() -> None:
    """Install npm dependencies for the frontend if node_modules doesn't exist or is incomplete."""
    node_modules = FRONTEND_DIR / "node_modules"
    local_vite_cmd = FRONTEND_DIR / "node_modules" / ".bin" / "vite"
    local_vite_cmd_cmd = FRONTEND_DIR / "node_modules" / ".bin" / "vite.cmd"
    package_lock = FRONTEND_DIR / "package-lock.json"

    # Check if vite exists
    vite_exists = local_vite_cmd_cmd.exists() or local_vite_cmd.exists()
    
    # Check for incomplete dependencies (missing platform-specific rollup binary)
    needs_reinstall = False
    if vite_exists and os.name != "nt":
        # On Unix-like systems, check if rollup native module exists
        system = platform.system().lower()
        machine = platform.machine().lower()
        
        # Map platform to rollup package name
        rollup_package_map = {
            ("darwin", "arm64"): "@rollup/rollup-darwin-arm64",
            ("darwin", "x86_64"): "@rollup/rollup-darwin-x64",
            ("linux", "x86_64"): "@rollup/rollup-linux-x64-gnu",
            ("linux", "aarch64"): "@rollup/rollup-linux-arm64-gnu",
        }
        
        rollup_package = rollup_package_map.get((system, machine))
        if rollup_package:
            # Scoped packages are in node_modules/@scope/package-name/
            # e.g., @rollup/rollup-darwin-arm64 -> node_modules/@rollup/rollup-darwin-arm64/
            rollup_path = node_modules / rollup_package
            if not rollup_path.exists():
                log(f"Missing platform-specific dependency {rollup_package}, will reinstall.")
                needs_reinstall = True

    # If vite exists and dependencies are complete, skip install
    if vite_exists and not needs_reinstall:
        log("Frontend local vite found, skipping npm install.")
        return

    # If we need to reinstall, remove node_modules and package-lock.json first
    if needs_reinstall:
        log("Incomplete dependencies detected. Cleaning and reinstalling...")
        try:
            if node_modules.exists():
                shutil.rmtree(node_modules)
                log("Removed node_modules directory.")
            if package_lock.exists():
                package_lock.unlink()
                log("Removed package-lock.json.")
        except Exception as e:
            log(f"Warning: Could not clean old dependencies: {e}. Continuing with npm install anyway...")

    # If node_modules exists but vite is missing, attempt to install to ensure dev deps are present.
    if node_modules.exists() and not vite_exists:
        log("node_modules present but local vite not found; attempting to (re)install frontend dependencies...")
    else:
        log("Installing frontend npm dependencies...")

    try:
        npm_path = shutil.which("npm")
        if not npm_path:
            log("npm not found. Skipping frontend dependency installation. Install Node.js and npm to enable the frontend.")
            return

        subprocess.run(
            [npm_path, "install"],
            check=True,
            cwd=str(FRONTEND_DIR),
        )
        log("Frontend dependencies installed successfully.")
    except subprocess.CalledProcessError as exc:
        log(f"Warning: Failed to install frontend dependencies: {exc}\nContinuing bootstrap without frontend dependencies.")
        return
    except FileNotFoundError:
        log("npm not found. Skipping frontend dependency installation. Install Node.js and npm to enable the frontend.")
        return


def stop_port(port: int) -> None:
    """Terminate any process currently listening on the given TCP port."""
    lsof_path = shutil.which("lsof")
    if not lsof_path:
        log("`lsof` not found; skipping port cleanup.")
        return

    try:
        result = subprocess.run(
            [lsof_path, "-ti", f"tcp:{port}"],
            capture_output=True,
            text=True,
            check=False,
        )
    except Exception as exc:  # pragma: no cover - defensive
        log(f"Failed to inspect port {port}: {exc}")
        return

    pids = [line.strip() for line in result.stdout.splitlines() if line.strip()]
    if not pids:
        log(f"No process detected on port {port}.")
        return

    for pid in pids:
        try:
            os.kill(int(pid), signal.SIGTERM)
            log(f"Sent SIGTERM to PID {pid} on port {port}.")
        except ProcessLookupError:
            continue
        except PermissionError:
            log(f"Permission denied when terminating PID {pid}; trying SIGKILL.")
            try:
                os.kill(int(pid), signal.SIGKILL)
                log(f"Sent SIGKILL to PID {pid}.")
            except Exception as kill_exc:
                log(f"Unable to terminate PID {pid}: {kill_exc}")


def remove_databases() -> None:
    """Delete all known SQLite database files."""
    for db_path in DB_CANDIDATES:
        try:
            if db_path.exists():
                db_path.unlink()
                log(f"Deleted database: {db_path}")
        except Exception as exc:
            log(f"Failed to delete {db_path}: {exc}")


def recreate_database() -> None:
    """Import the backend app and run initialize_defaults() in an app context using venv Python."""
    if not VENV_PYTHON.exists():
        raise RuntimeError(f"Virtual environment Python not found at {VENV_PYTHON}")
    
    # Ensure instance folder exists
    instance_dir = BACKEND_DIR / "instance"
    instance_dir.mkdir(parents=True, exist_ok=True)
    
    # Run database initialization in a subprocess using venv Python
    log("Recreating database...")
    backend_dir_str = repr(str(BACKEND_DIR))
    init_script = f"""import sys
sys.path.insert(0, {backend_dir_str})
from app import app as flask_app, initialize_defaults

with flask_app.app_context():
    initialize_defaults()
"""
    try:
        result = subprocess.run(
            [str(VENV_PYTHON), "-c", init_script],
            check=True,
            cwd=str(BACKEND_DIR),
            capture_output=True,
            text=True,
        )
        log("Database recreated and seeded with admin account.")
    except subprocess.CalledProcessError as exc:
        log(f"Error output: {exc.stderr}")
        log("Skipping database recreation due to import/install errors; you can run it manually once dependencies are installed.")
        return


def is_port_available(port: int) -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            sock.bind(("127.0.0.1", port))
        except OSError:
            return False
    return True


def choose_backend_port() -> int:
    port = 5050
    attempts = 0
    while attempts < 3:
        if is_port_available(port):
            if attempts > 0:
                log("Port 5050 released successfully.")
            return port
        log("Port 5050 is busy; attempting to free it.")
        stop_port(port)
        time.sleep(1)
        attempts += 1
    return port


def start_backend(port: int) -> subprocess.Popen:
    """Launch the Flask development server."""
    env = os.environ.copy()
    env.setdefault("FLASK_ENV", "development")
    env.setdefault("FLASK_APP", "app.py")
    env["PORT"] = str(port)
    log(f"Starting backend on http://127.0.0.1:{port} ...")
    return subprocess.Popen(
        [str(VENV_PYTHON), "app.py"],
        cwd=str(BACKEND_DIR),
        env=env,
    )


def start_frontend(api_base: str) -> Optional[subprocess.Popen]:
    """Launch the Vite dev server."""
    env = os.environ.copy()
    env["VITE_API_BASE"] = api_base
    log("Starting frontend dev server (npm run dev) ...")
    npm_path = shutil.which("npm")
    if not npm_path:
        log("npm not found; skipping frontend start. Install Node.js and npm to run the frontend dev server.")
        return None

    # Prefer local project vite binary to avoid issues where npm scripts can't find it on Windows.
    local_vite_cmd = FRONTEND_DIR / "node_modules" / ".bin" / "vite"
    local_vite_cmd_cmd = FRONTEND_DIR / "node_modules" / ".bin" / "vite.cmd"

    # On Windows, prefer vite.cmd; on Unix-like systems (macOS, Linux), prefer vite
    if os.name == "nt":
        # Windows: check for vite.cmd first
        if local_vite_cmd_cmd.exists():
            log(f"Found local vite at {local_vite_cmd_cmd}; launching directly.")
            return subprocess.Popen(
                [str(local_vite_cmd_cmd), "--host", "localhost", "--port", str(FRONTEND_PORT)],
                cwd=str(FRONTEND_DIR),
                env=env,
            )
        if local_vite_cmd.exists():
            log(f"Found local vite at {local_vite_cmd}; launching directly.")
            return subprocess.Popen(
                [str(local_vite_cmd), "--host", "localhost", "--port", str(FRONTEND_PORT)],
                cwd=str(FRONTEND_DIR),
                env=env,
            )
    else:
        # Unix-like (macOS, Linux): check for vite first
        if local_vite_cmd.exists():
            # Check if the file is executable, and make it executable if needed
            vite_executable = False
            if not os.access(local_vite_cmd, os.X_OK):
                # Try to make it executable
                try:
                    os.chmod(local_vite_cmd, 0o755)
                    log(f"Made vite executable: {local_vite_cmd}")
                    vite_executable = os.access(local_vite_cmd, os.X_OK)
                except OSError as e:
                    log(f"Warning: Could not make vite executable: {e}. Falling back to npm run dev.")
                    # vite_executable remains False, will fall through to npm
            else:
                vite_executable = True
            
            # If file is executable, launch it
            if vite_executable:
                log(f"Found local vite at {local_vite_cmd}; launching directly.")
                return subprocess.Popen(
                    [str(local_vite_cmd), "--host", "localhost", "--port", str(FRONTEND_PORT)],
                    cwd=str(FRONTEND_DIR),
                    env=env,
                )
            # If file exists but still not executable after chmod attempt, fall through to npm
        # On Unix-like systems, vite.cmd shouldn't exist, but if it does, ignore it

    # Fall back to npm if local vite not present
    return subprocess.Popen(
        [npm_path, "run", "dev"],
        cwd=str(FRONTEND_DIR),
        env=env,
    )


def monitor_processes(processes: List[subprocess.Popen]) -> None:
    """Keep the script alive while child processes run."""
    try:
        while True:
            time.sleep(1)
            for proc in processes:
                if proc.poll() is not None:
                    raise RuntimeError(
                        f"Process {proc.args} exited with code {proc.returncode}"
                    )
    except KeyboardInterrupt:
        log("Received keyboard interrupt, shutting down...")
    except RuntimeError as err:
        log(str(err))
    finally:
        for proc in processes:
            if proc.poll() is None:
                proc.terminate()
                try:
                    proc.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    proc.kill()
        log("All processes stopped.")


def main() -> None:
    log("Bootstrapping project...")
    
    # Step 1: Create virtual environment
    create_venv()
    
    # Step 2: Install Python requirements
    install_requirements()
    
    # Step 3: Install frontend dependencies
    install_frontend_dependencies()
    
    # Step 4: Prepare runtime environment
    log("Preparing runtime environment...")
    selected_port = choose_backend_port()
    stop_port(selected_port)
    stop_port(FRONTEND_PORT)
    # remove_databases()
    # recreate_database()

    # Step 5: Start services
    backend_proc = start_backend(selected_port)
    time.sleep(2)  # brief delay to avoid race on port reuse
    frontend_proc = start_frontend(f"http://localhost:{selected_port}")

    processes = [p for p in (backend_proc, frontend_proc) if p is not None]

    if processes:
        log("Backend and frontend are running (if started). Press Ctrl+C to stop.")
        monitor_processes(processes)
    else:
        log("No child processes were started. Ensure dependencies and npm are installed, then run services manually.")


if __name__ == "__main__":
    main()

