"""
KioskMode System - Entry Point

A system for automatically displaying dashboards/reports (any HTML page or URL)
on TVs and monitors in kiosk mode, with an optional native camera viewer.

Usage:
    python main.py              # Normal mode (kiosk)
    python main.py --no-kiosk   # Do not kill explorer (for testing)
    python main.py --debug      # Debug mode (verbose logging)
    python main.py --validate   # Validate the configuration only
"""

import sys
import os
import argparse
import traceback
from pathlib import Path

# Make sure the project directory is on sys.path
project_dir = Path(__file__).parent
if str(project_dir) not in sys.path:
    sys.path.insert(0, str(project_dir))


def parse_args():
    """Parse command-line arguments."""
    parser = argparse.ArgumentParser(
        description="KioskMode System - Reports & Camera Kiosk Manager"
    )
    parser.add_argument(
        "--no-kiosk",
        action="store_true",
        help="Do not kill explorer.exe (testing mode)"
    )
    parser.add_argument(
        "--debug",
        action="store_true",
        help="Debug mode (verbose logging)"
    )
    parser.add_argument(
        "--validate",
        action="store_true",
        help="Validate the configuration and exit"
    )
    return parser.parse_args()


def ensure_directories():
    """Create the required directories."""
    try:
        from SoftwareConfiguration import GlobalSettings
        GlobalSettings.ensure_directories()
    except Exception:
        # Fallback - create the basic directories
        for dir_name in ["data/config", "data/logs", "bin"]:
            (project_dir / dir_name).mkdir(parents=True, exist_ok=True)


def validate_config():
    """Validate the configuration and print the result."""
    print("Validating configuration...")

    try:
        from src.config.ConfigLoader import ConfigLoader
        from src.config.ConfigValidator import ConfigValidator

        loader = ConfigLoader()
        config = loader.load_config()

        validator = ConfigValidator()
        is_valid, errors, warnings = validator.validate_config(config)

        if warnings:
            print(f"\nConfiguration WARNINGS ({len(warnings)}):")
            for warning in warnings:
                print(f"  - {warning}")

        if not is_valid:
            print(f"\nConfiguration ERRORS ({len(errors)}):")
            for error in errors:
                print(f"  - {error}")
            return False

        print("\nConfiguration OK!")
        print(f"  Hostname: {loader.hostname}")
        monitors = loader.get_monitors_config()
        print(f"  Monitors configured: {len(monitors)}")
        for mon in monitors:
            print(f"    Monitor {mon.get('monitor_index', '?')}: "
                  f"{mon.get('app_type', 'unknown')}")
        return True

    except Exception as e:
        print(f"\nValidation FAILED: {e}")
        traceback.print_exc()
        return False


def main():
    """Main entry point."""
    args = parse_args()

    # Create the directories
    ensure_directories()

    # Validation mode
    if args.validate:
        success = validate_config()
        sys.exit(0 if success else 1)

    # Adjust the kiosk configuration at runtime if --no-kiosk is set
    if args.no_kiosk:
        os.environ["KIOSK_NO_EXPLORER_KILL"] = "1"

    # Import and run the orchestrator.
    # Note: --no-kiosk works through the KIOSK_NO_EXPLORER_KILL env var set above,
    # which is read in KioskOrchestrator._init_kiosk_mode().
    try:
        from src.core.KioskOrchestrator import KioskOrchestrator
        from src.services.KioskStartupManager import KioskStartupManager

        startup_manager = KioskStartupManager()
        startup_manager.start_required_services()

        orchestrator = KioskOrchestrator()
        orchestrator.run()

    except KeyboardInterrupt:
        print("\nShutdown requested by user (Ctrl+C)")

    except Exception as e:
        print(f"\nFATAL ERROR: {e}")
        traceback.print_exc()

        # Emergency restore of explorer.exe
        try:
            import subprocess
            subprocess.Popen(["explorer.exe"],
                           stdout=subprocess.DEVNULL,
                           stderr=subprocess.DEVNULL)
        except Exception:
            pass

        sys.exit(1)


if __name__ == "__main__":
    main()
