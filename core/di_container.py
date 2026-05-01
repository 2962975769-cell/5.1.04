from typing import Dict, Any, Type, Optional, Callable, Protocol
from dataclasses import dataclass, field
import threading
import logging
from enum import Enum, auto

logger = logging.getLogger(__name__)


class ServiceLifetime(Enum):
    SINGLETON = auto()
    TRANSIENT = auto()
    SCOPED = auto()


@dataclass
class ServiceDescriptor:
    service_type: Type
    implementation: Any
    lifetime: ServiceLifetime
    factory: Optional[Callable[['ServiceContainer'], Any]] = None
    instance: Any = None


class IService(Protocol):
    def initialize(self) -> bool:
        ...
    
    def shutdown(self) -> None:
        ...
    
    @property
    def is_initialized(self) -> bool:
        ...


class ServiceContainer:
    _instance: Optional['ServiceContainer'] = None
    _lock: threading.Lock = threading.Lock()
    
    def __new__(cls) -> 'ServiceContainer':
        if cls._instance is None:
            with cls._lock:
                if cls._instance is None:
                    cls._instance = super().__new__(cls)
                    cls._instance._initialized = False
        return cls._instance
    
    def __init__(self):
        if self._initialized:
            return
        self._services: Dict[Type, ServiceDescriptor] = {}
        self._named_services: Dict[str, ServiceDescriptor] = {}
        self._initialized_services: set = set()
        self._initialized = True
    
    def register_singleton(
        self, 
        service_type: Type, 
        implementation: Optional[Any] = None,
        factory: Optional[Callable] = None
    ) -> 'ServiceContainer':
        descriptor = ServiceDescriptor(
            service_type=service_type,
            implementation=implementation if implementation is not None else service_type,
            lifetime=ServiceLifetime.SINGLETON,
            factory=factory
        )
        self._services[service_type] = descriptor
        logger.debug(f"Registered singleton: {service_type.__name__}")
        return self
    
    def register_transient(
        self, 
        service_type: Type, 
        implementation: Optional[Any] = None,
        factory: Optional[Callable] = None
    ) -> 'ServiceContainer':
        descriptor = ServiceDescriptor(
            service_type=service_type,
            implementation=implementation if implementation is not None else service_type,
            lifetime=ServiceLifetime.TRANSIENT,
            factory=factory
        )
        self._services[service_type] = descriptor
        logger.debug(f"Registered transient: {service_type.__name__}")
        return self
    
    def register_named(
        self,
        name: str,
        service_type: Type,
        implementation: Any,
        lifetime: ServiceLifetime = ServiceLifetime.SINGLETON
    ) -> 'ServiceContainer':
        descriptor = ServiceDescriptor(
            service_type=service_type,
            implementation=implementation,
            lifetime=lifetime
        )
        self._named_services[name] = descriptor
        logger.debug(f"Registered named service '{name}': {service_type.__name__}")
        return self
    
    def resolve(self, service_type: Type) -> Any:
        if service_type not in self._services:
            raise KeyError(f"Service {service_type.__name__} is not registered")
        
        descriptor = self._services[service_type]
        
        if descriptor.lifetime == ServiceLifetime.SINGLETON:
            if descriptor.instance is None:
                descriptor.instance = self._create_instance(descriptor)
            return descriptor.instance
        
        return self._create_instance(descriptor)
    
    def resolve_named(self, name: str) -> Any:
        if name not in self._named_services:
            raise KeyError(f"Named service '{name}' is not registered")
        
        descriptor = self._named_services[name]
        
        if descriptor.lifetime == ServiceLifetime.SINGLETON:
            if descriptor.instance is None:
                descriptor.instance = self._create_instance(descriptor)
            return descriptor.instance
        
        return self._create_instance(descriptor)
    
    def try_resolve(self, service_type: Type, default: Any = None) -> Any:
        try:
            return self.resolve(service_type)
        except KeyError:
            return default
    
    def _create_instance(self, descriptor: ServiceDescriptor) -> Any:
        if descriptor.factory:
            instance = descriptor.factory(self)
        else:
            if isinstance(descriptor.implementation, type):
                instance = descriptor.implementation()
            else:
                instance = descriptor.implementation
        
        self._initialize_instance(instance)
        return instance
    
    def _initialize_instance(self, instance: Any) -> None:
        if isinstance(instance, IService):
            if not instance.is_initialized:
                instance.initialize()
                self._initialized_services.add(instance)
    
    def is_registered(self, service_type: Type) -> bool:
        return service_type in self._services
    
    def is_registered_named(self, name: str) -> bool:
        return name in self._named_services
    
    def shutdown_all(self) -> None:
        logger.info("Shutting down all services...")
        
        for instance in self._initialized_services:
            try:
                if isinstance(instance, IService):
                    instance.shutdown()
                    logger.debug(f"Service {type(instance).__name__} shut down")
            except Exception as e:
                logger.error(f"Error shutting down service {type(instance).__name__}: {e}")
        
        self._initialized_services.clear()
        
        for descriptor in self._services.values():
            descriptor.instance = None
        
        for descriptor in self._named_services.values():
            descriptor.instance = None
    
    def clear(self) -> None:
        self.shutdown_all()
        self._services.clear()
        self._named_services.clear()
        logger.debug("Service container cleared")


def get_container() -> ServiceContainer:
    return ServiceContainer()


def register_singleton(service_type: Type, implementation: Optional[Any] = None) -> None:
    get_container().register_singleton(service_type, implementation)


def register_transient(service_type: Type, implementation: Optional[Any] = None) -> None:
    get_container().register_transient(service_type, implementation)


def resolve(service_type: Type) -> Any:
    return get_container().resolve(service_type)


def try_resolve(service_type: Type, default: Any = None) -> Any:
    return get_container().try_resolve(service_type, default)
