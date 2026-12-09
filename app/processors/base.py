"""处理器基类与注册表。

扩展方式（未来整合物流脚本时的标准做法）：
    1. 新建 app/processors/xxx.py，继承 BaseProcessor 并实现 process()；
    2. 在该类上标注 @registry.register；
    3. 在 app/processors/__init__.py 中 import 新模块；
    完成后处理器会自动出现在 GET /api/processors 中，无需改动其他代码。
"""
from abc import ABC, abstractmethod
from pathlib import Path
from typing import Any, Dict, List


class BaseProcessor(ABC):
    name: str = "base"

    @abstractmethod
    def process(
        self, input_file: Path, params: Dict[str, Any], output_dir: Path
    ) -> Dict[str, Any]:
        """处理输入文件，返回处理结果摘要（可包含输出文件名）。"""
        raise NotImplementedError


class ProcessorRegistry:
    def __init__(self) -> None:
        self._processors: Dict[str, BaseProcessor] = {}

    def register(self, processor_cls: type) -> type:
        inst = processor_cls()
        self._processors[inst.name] = inst
        return processor_cls

    def get(self, name: str) -> BaseProcessor:
        return self._processors[name]

    def has(self, name: str) -> bool:
        return name in self._processors

    def list_processors(self) -> List[str]:
        return sorted(self._processors.keys())


registry = ProcessorRegistry()
