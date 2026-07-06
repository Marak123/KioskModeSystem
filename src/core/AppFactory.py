"""
AppFactory - Builds application instances from configuration.

Creates the appropriate BaseApp subclass based on the "app_type" field of a
monitor configuration. Easy to extend: add a class and register it in _APP_MAP
(or via AppFactory.register()).
"""

from typing import Dict, Any, Optional, Type, List

from src.core.BaseApp import BaseApp

try:
    from src.utils.Logger import Logger
except ImportError:
    class Logger:
        def __init__(self, *args, **kwargs):
            self.module = kwargs.get("module", "AppFactory")
        def info(self, msg): print(f"[INFO] {self.module}: {msg}")
        def error(self, msg): print(f"[ERROR] {self.module}: {msg}")
        def warning(self, msg): print(f"[WARNING] {self.module}: {msg}")
        def debug(self, msg): print(f"[DEBUG] {self.module}: {msg}")


class AppFactory:
    """
    Factory that builds application instances from monitor configuration.

    Maps app-type names (from the config JSON) to Python classes.
    To add a new application type:
        1. Create a class deriving from BaseApp (or BrowserApp/NativeApp).
        2. Register it: AppFactory.register("MyApp", MyAppClass)

    Usage:
        app = AppFactory.create(monitor_config, logger)
    """

    # Map: type name -> application class path.
    # Lazy import - classes are imported on first use.
    _APP_MAP: Dict[str, str] = {
        # Browsers
        "Firefox": "src.core.Firefox.FirefoxApp",
        "Chrome": "src.core.Chrome.ChromeApp",
        "Edge": "src.core.Edge.EdgeApp",
        # Native camera viewers (external application, see README)
        "HikViewer": "src.core.HikvisionViewer.HikViewerApp",
        "HikvisionViewer": "src.core.HikvisionViewer.HikViewerApp",  # alias
        "iVMS": "src.core.IvmsApp.IvmsApp",
        "iVMS-4200": "src.core.IvmsApp.IvmsApp",  # alias
    }

    # Cache of loaded classes
    _CLASS_CACHE: Dict[str, Type[BaseApp]] = {}

    # Custom registrations (added dynamically)
    _CUSTOM_REGISTRATIONS: Dict[str, Type[BaseApp]] = {}

    @classmethod
    def create(cls, monitor_config: Dict[str, Any], logger=None) -> BaseApp:
        """
        Create an application instance from a monitor configuration.

        Args:
            monitor_config: Monitor configuration from the JSON file, e.g.:
                {
                    "monitor_index": 0,
                    "app_type": "Firefox",
                    "report_name": "ExampleDashboard",
                    "refresh_interval_minutes": 15,
                    ...
                }
            logger: Optional logger.

        Returns:
            A BaseApp (or subclass) instance.

        Raises:
            ValueError: If app_type is not recognized.
            ImportError: If the class cannot be loaded.
        """
        app_type = monitor_config.get("app_type")
        monitor_index = monitor_config.get("monitor_index", 0)

        if not app_type:
            raise ValueError("Monitor config must have 'app_type' field")

        # Resolve the class
        app_class = cls._resolve_class(app_type)

        if app_class is None:
            supported = cls.get_supported_types()
            raise ValueError(
                f"Unknown app type: '{app_type}'. "
                f"Supported types: {', '.join(supported)}"
            )

        # Build the instance
        if logger is None:
            try:
                logger = Logger(module=f"App-{app_type}")
            except Exception:
                pass

        app = app_class(
            config=monitor_config,
            monitor_index=monitor_index,
            logger=logger,
        )

        if logger:
            logger.info(
                f"Created {app_type} app for monitor {monitor_index}"
            )

        return app

    @classmethod
    def create_all(cls, monitors_config: List[Dict[str, Any]], logger=None) -> List[BaseApp]:
        """
        Create application instances for every configured monitor.

        Args:
            monitors_config: List of monitor configurations.
            logger: Optional logger.

        Returns:
            List of BaseApp instances.
        """
        apps = []

        for monitor_conf in monitors_config:
            try:
                app = cls.create(monitor_conf, logger)
                apps.append(app)
            except Exception as e:
                monitor_idx = monitor_conf.get("monitor_index", "?")
                app_type = monitor_conf.get("app_type", "unknown")
                if logger:
                    logger.error(
                        f"Failed to create {app_type} for monitor {monitor_idx}: {e}"
                    )

        return apps

    @classmethod
    def register(cls, app_type_name: str, app_class: Type[BaseApp]):
        """
        Register a new application type.

        Args:
            app_type_name: Type name (used in the config JSON).
            app_class: Class deriving from BaseApp.

        Example:
            class MyApp(BaseApp):
                ...
            AppFactory.register("MyApp", MyApp)
        """
        if not issubclass(app_class, BaseApp):
            raise TypeError(f"{app_class.__name__} must inherit from BaseApp")

        cls._CUSTOM_REGISTRATIONS[app_type_name] = app_class
        cls._CLASS_CACHE[app_type_name] = app_class

    @classmethod
    def get_supported_types(cls) -> List[str]:
        """
        Return the list of supported application types (aliases removed).

        Returns:
            List of type names.
        """
        # Deduplicate (different names may point to the same class)
        seen_classes = set()
        types = []

        for name, class_path in cls._APP_MAP.items():
            if class_path not in seen_classes:
                seen_classes.add(class_path)
                types.append(name)

        for name in cls._CUSTOM_REGISTRATIONS:
            if name not in types:
                types.append(name)

        return sorted(types)

    @classmethod
    def is_supported(cls, app_type: str) -> bool:
        """
        Return whether an application type is supported.

        Args:
            app_type: Application type name.

        Returns:
            True if the type is supported.
        """
        return app_type in cls._APP_MAP or app_type in cls._CUSTOM_REGISTRATIONS

    @classmethod
    def _resolve_class(cls, app_type: str) -> Optional[Type[BaseApp]]:
        """
        Resolve a type name to a class (with lazy import).

        Args:
            app_type: Application type name.

        Returns:
            The application class or None.
        """
        # Check custom registrations
        if app_type in cls._CUSTOM_REGISTRATIONS:
            return cls._CUSTOM_REGISTRATIONS[app_type]

        # Check the cache
        if app_type in cls._CLASS_CACHE:
            return cls._CLASS_CACHE[app_type]

        # Lazy import from _APP_MAP
        class_path = cls._APP_MAP.get(app_type)
        if not class_path:
            return None

        try:
            # Split the path into module and class
            module_path, class_name = class_path.rsplit(".", 1)

            # Import the module
            import importlib
            module = importlib.import_module(module_path)

            # Fetch the class
            app_class = getattr(module, class_name)

            # Cache it
            cls._CLASS_CACHE[app_type] = app_class

            return app_class

        except (ImportError, AttributeError) as e:
            raise ImportError(
                f"Cannot load app class for '{app_type}' from '{class_path}': {e}"
            )
