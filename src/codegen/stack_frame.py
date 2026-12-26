from lower.types import IRFunction, Variable, Temporary

class StackFrame:
    def __init__(self, fn: IRFunction):
        self.function = fn
        self.offsets: dict[Variable | Temporary, int] = {}
        self.current_offset = 0
        self.allocate_fn()

    def allocate_fn(self):
        for var in self.function.parameters:
            self.allocate(var)

        for instr in self.function.instructions:
            if instr.destination is not None:
                self.allocate(instr.destination)

    def allocate(self, variable: Variable | Temporary) -> int:
        if variable not in self.offsets:
            self.current_offset -= 8
            self.offsets[variable] = self.current_offset
            return self.current_offset
        else:
            return self.offsets[variable]

    def get_offset(self, variable: Variable | Temporary) -> int | None:
        return self.offsets.get(variable)

    def get_frame_size(self) -> int:
        return len(self.offsets) * 8

    def get_aligned_frame_size(self) -> int:
        size = self.get_frame_size()
        alignment = 16

        numerator = size + alignment - 1
        denominator = alignment

        return numerator // denominator * alignment

    


        