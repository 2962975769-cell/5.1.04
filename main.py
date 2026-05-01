import tkinter as tk
import logging
import sys
from typing import Optional

from core import register_global_exception_handlers
from ui import create_app_controller, AppController

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)


class SmartPomodoroApp:
    def __init__(self):
        self._root: Optional[tk.Tk] = None
        self._controller: Optional[AppController] = None
        self._is_initialized = False
    
    def _setup_exception_handling(self) -> None:
        register_global_exception_handlers()
        
        def tkinter_exception_handler(exc_type, exc_value, exc_traceback):
            logger.error(
                "Uncaught exception",
                exc_info=(exc_type, exc_value, exc_traceback)
            )
            
            if issubclass(exc_type, KeyboardInterrupt):
                sys.__excepthook__(exc_type, exc_value, exc_traceback)
                return
        
        sys.excepthook = tkinter_exception_handler
    
    def _create_root_window(self) -> tk.Tk:
        root = tk.Tk()
        
        def on_closing():
            self.shutdown()
            root.destroy()
        
        root.protocol("WM_DELETE_WINDOW", on_closing)
        return root
    
    def initialize(self) -> bool:
        if self._is_initialized:
            return True
        
        try:
            logger.info("Initializing Smart Pomodoro Application...")
            
            self._setup_exception_handling()
            
            self._root = self._create_root_window()
            
            self._controller = create_app_controller(self._root)
            
            self._is_initialized = True
            logger.info("Application initialized successfully")
            return True
            
        except Exception as e:
            logger.error(f"Failed to initialize application: {e}", exc_info=True)
            return False
    
    def run(self) -> int:
        if not self._is_initialized:
            if not self.initialize():
                logger.error("Cannot run: initialization failed")
                return 1
        
        logger.info("Starting main event loop...")
        
        try:
            if self._root:
                self._root.mainloop()
            return 0
            
        except KeyboardInterrupt:
            logger.info("Keyboard interrupt received")
            self.shutdown()
            return 0
            
        except Exception as e:
            logger.error(f"Error in main loop: {e}", exc_info=True)
            self.shutdown()
            return 1
    
    def shutdown(self) -> None:
        logger.info("Application shutdown initiated")
        
        if self._controller:
            try:
                self._controller.shutdown()
            except Exception as e:
                logger.error(f"Error during controller shutdown: {e}")
        
        logger.info("Application shutdown complete")


def main() -> int:
    app = SmartPomodoroApp()
    
    if not app.initialize():
        logger.error("Application initialization failed")
        return 1
    
    return app.run()


if __name__ == "__main__":
    sys.exit(main())
