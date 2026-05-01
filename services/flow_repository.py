import os
import json
import logging
from abc import ABC, abstractmethod
from typing import List, Dict, Any, Optional, Tuple
from dataclasses import dataclass, asdict
from datetime import datetime

try:
    import pandas as pd
    PANDAS_AVAILABLE = True
except ImportError:
    PANDAS_AVAILABLE = False
    logging.warning("pandas not available, CSV operations will be limited")

from core import (
    IService, FilePaths, DataStorage,
    handle_errors
)
from core.events import SessionType

logger = logging.getLogger(__name__)


@dataclass
class SessionData:
    timestamp: str
    session_type: str
    duration: int
    avg_focus: float
    distraction_count: int


@dataclass
class FlowSettings:
    work_duration: int
    break_duration: int


class IFlowRepository(IService, ABC):
    @abstractmethod
    def load_session_history(self) -> List[SessionData]:
        pass
    
    @abstractmethod
    def save_session(self, session: SessionData) -> bool:
        pass
    
    @abstractmethod
    def load_settings(self, default_work: int, default_break: int) -> FlowSettings:
        pass
    
    @abstractmethod
    def save_settings(self, work_duration: int, break_duration: int) -> bool:
        pass
    
    @abstractmethod
    def ensure_data_directory(self) -> bool:
        pass


class FlowRepository(IFlowRepository):
    def __init__(self, data_dir: Optional[str] = None):
        self._data_dir = data_dir or os.path.join(
            os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
            FilePaths.DATA_DIR_NAME
        )
        self._is_initialized = False
        self._history_file = os.path.join(self._data_dir, FilePaths.HISTORY_FILE_NAME)
        self._settings_file = os.path.join(self._data_dir, FilePaths.SETTINGS_FILE_NAME)
    
    @property
    def data_dir(self) -> str:
        return self._data_dir
    
    @property
    def history_file(self) -> str:
        return self._history_file
    
    @property
    def settings_file(self) -> str:
        return self._settings_file
    
    @property
    def is_initialized(self) -> bool:
        return self._is_initialized
    
    @handle_errors(
        exception_types=(Exception,),
        default_return=False,
        publish_event=False,
        log_error=True
    )
    def initialize(self) -> bool:
        if self._is_initialized:
            return True
        
        self.ensure_data_directory()
        self._is_initialized = True
        
        logger.info(f"FlowRepository initialized at: {self._data_dir}")
        return True
    
    @handle_errors(
        exception_types=(OSError, PermissionError),
        default_return=False,
        publish_event=False,
        log_error=True
    )
    def ensure_data_directory(self) -> bool:
        try:
            os.makedirs(self._data_dir, exist_ok=True)
            return True
        except PermissionError as e:
            logger.error(f"Permission denied when creating data directory: {e}")
            raise
        except OSError as e:
            logger.error(f"OS error when creating data directory: {e}")
            raise
    
    @handle_errors(
        exception_types=(Exception,),
        default_return=[],
        publish_event=False,
        log_error=True
    )
    def load_session_history(self) -> List[SessionData]:
        sessions = []
        
        if not PANDAS_AVAILABLE:
            logger.warning("pandas not available, cannot load session history")
            return sessions
        
        if not os.path.exists(self._history_file):
            logger.debug(f"History file not found: {self._history_file}")
            return sessions
        
        try:
            df = pd.read_csv(self._history_file)
            
            if df.empty:
                logger.debug("History file is empty")
                return sessions
            
            for _, row in df.iterrows():
                try:
                    session = SessionData(
                        timestamp=str(row.get('timestamp', '')),
                        session_type=str(row.get('type', SessionType.WORK.value)),
                        duration=int(row.get('duration', 0)),
                        avg_focus=float(row.get('avg_focus', 0.5)),
                        distraction_count=int(row.get('distraction_count', 0))
                    )
                    sessions.append(session)
                except (ValueError, TypeError, KeyError) as e:
                    logger.warning(f"Skipping invalid session row: {e}")
                    continue
            
            logger.info(f"Loaded {len(sessions)} sessions from history")
            return sessions
            
        except pd.errors.EmptyDataError as e:
            logger.warning(f"Empty CSV file: {e}")
            return sessions
        except pd.errors.ParserError as e:
            logger.error(f"CSV parsing error: {e}")
            raise
        except PermissionError as e:
            logger.error(f"Permission denied reading history file: {e}")
            raise
        except FileNotFoundError as e:
            logger.warning(f"History file not found: {e}")
            return sessions
        except OSError as e:
            logger.error(f"OS error reading history file: {e}")
            raise
    
    @handle_errors(
        exception_types=(Exception,),
        default_return=False,
        publish_event=False,
        log_error=True
    )
    def save_session(self, session: SessionData) -> bool:
        if not PANDAS_AVAILABLE:
            logger.warning("pandas not available, cannot save session")
            return False
        
        self.ensure_data_directory()
        
        try:
            df = pd.DataFrame([asdict(session)])
            
            file_exists = os.path.exists(self._history_file)
            
            if file_exists:
                df.to_csv(self._history_file, index=False, mode='a', header=False)
            else:
                df.to_csv(self._history_file, index=False, mode='w')
            
            logger.info(f"Session saved to: {self._history_file}")
            return True
            
        except PermissionError as e:
            logger.error(f"Permission denied saving session: {e}")
            raise
        except OSError as e:
            logger.error(f"OS error saving session: {e}")
            raise
        except ValueError as e:
            logger.error(f"Value error saving session: {e}")
            raise
    
    @handle_errors(
        exception_types=(Exception,),
        default_return=None,
        publish_event=False,
        log_error=True
    )
    def load_settings(
        self, 
        default_work: int, 
        default_break: int
    ) -> FlowSettings:
        settings = FlowSettings(
            work_duration=default_work,
            break_duration=default_break
        )
        
        if not os.path.exists(self._settings_file):
            logger.debug(f"Settings file not found: {self._settings_file}")
            return settings
        
        try:
            with open(self._settings_file, 'r', encoding=DataStorage.DEFAULT_CSV_ENCODING) as f:
                data = json.load(f)
            
            work_duration = data.get('work_duration', default_work)
            break_duration = data.get('break_duration', default_break)
            
            if not isinstance(work_duration, int) or work_duration <= 0:
                work_duration = default_work
                logger.warning("Invalid work_duration in settings, using default")
            
            if not isinstance(break_duration, int) or break_duration <= 0:
                break_duration = default_break
                logger.warning("Invalid break_duration in settings, using default")
            
            settings = FlowSettings(
                work_duration=work_duration,
                break_duration=break_duration
            )
            
            logger.info(f"Loaded settings: work={work_duration}s, break={break_duration}s")
            return settings
            
        except json.JSONDecodeError as e:
            logger.error(f"JSON decoding error in settings file: {e}")
            return settings
        except PermissionError as e:
            logger.error(f"Permission denied reading settings: {e}")
            raise
        except FileNotFoundError as e:
            logger.warning(f"Settings file not found: {e}")
            return settings
        except OSError as e:
            logger.error(f"OS error reading settings: {e}")
            raise
        except ValueError as e:
            logger.error(f"Value error reading settings: {e}")
            return settings
        except TypeError as e:
            logger.error(f"Type error reading settings: {e}")
            return settings
    
    @handle_errors(
        exception_types=(Exception,),
        default_return=False,
        publish_event=False,
        log_error=True
    )
    def save_settings(self, work_duration: int, break_duration: int) -> bool:
        self.ensure_data_directory()
        
        try:
            settings_data = {
                'work_duration': work_duration,
                'break_duration': break_duration
            }
            
            with open(self._settings_file, 'w', encoding=DataStorage.DEFAULT_CSV_ENCODING) as f:
                json.dump(settings_data, f, indent=DataStorage.JSON_INDENT)
            
            logger.info(f"Settings saved: work={work_duration}s, break={break_duration}s")
            return True
            
        except PermissionError as e:
            logger.error(f"Permission denied saving settings: {e}")
            raise
        except OSError as e:
            logger.error(f"OS error saving settings: {e}")
            raise
        except TypeError as e:
            logger.error(f"Type error saving settings: {e}")
            raise
    
    def shutdown(self) -> None:
        logger.info("FlowRepository shutdown complete")


def create_flow_repository(data_dir: Optional[str] = None) -> FlowRepository:
    repo = FlowRepository(data_dir)
    repo.initialize()
    return repo
