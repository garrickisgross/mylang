class FasmEmitter:
    def __init__(self):
        self.lines: list[str] = []
        self.prefix: str = "_mylang"

    def emit(self, line: str):
        self.lines.append(line)

    def _fn_label(self, name: str) -> str:
        return f"{self.prefix}_fn_{name}"

    def _global_label(self, name: str) -> str:
        return f"{self.prefix}_global_{name}"
    
    def define_function(self, name: str):
        self.emit(f"{self._fn_label(name)}:")

    def call(self, name: str):
        self.emit(f"  call {self._fn_label(name)}")

    def define_global(self, name: str, value: int):
        self.emit(f"{self._global_label(name)} dq {value}")

    def global_address(self, name: str) -> str:
        return f"[{self._global_label(name)}]"

    def mov(self, destination: str, source: str):
        self.emit(f"  mov {destination}, {source}")